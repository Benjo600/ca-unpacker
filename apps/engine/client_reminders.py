"""CA-approved document requests; no documents or accounting data leave the PC."""
from __future__ import annotations

import json
import os
import re
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from functools import cache

from apps.engine.db import Client, ClientEmailReminder, DataPack, Period, StoredFile, get_session

FOLLOW_UP_SECONDS = 3 * 24 * 60 * 60
_LOCK = threading.RLock()
_ADDRESS = re.compile(
    r"[A-Za-z0-9_+%-]+(?:\.[A-Za-z0-9_+%-]+)*@"
    r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,63}"
)
_LABEL = re.compile(r"[\w .()&/,+’'\-]{1,120}", re.UNICODE)


@cache
def _allowed_labels() -> frozenset[str]:
    from apps.engine.file_review import _GST_NEEDS, _needs_for, _PROFESSION_EVIDENCE

    return frozenset(
        [need.label for need in _GST_NEEDS]
        + [need.label for key in ("", *_PROFESSION_EVIDENCE) for need in _needs_for(key)]
    )


def _address(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Enter one client email address.")
    address = value.strip(" ")
    if len(address) > 254 or not _ADDRESS.fullmatch(address) or len(address.split("@")[0]) > 64:
        raise ValueError("Enter one valid email address, without a name or other recipients.")
    return address


def _smtp_config() -> tuple[str, str, str, str] | None:
    host, user, secret, sender = (
        os.environ.get("CA_REMINDER_SMTP_" + key, "")
        for key in ("HOST", "USERNAME", "PASSWORD", "FROM")
    )
    if not all((host, user, secret, sender)):
        return None
    try:
        sender = _address(sender)
    except ValueError:
        return None
    if not re.fullmatch(r"[A-Za-z0-9.-]{1,253}", host):
        return None
    return host, user, secret, sender


def _message(recipient: str, items: list[str], sender: str, *, follow_up: bool) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"] = sender, recipient
    msg["Subject"] = "Reminder: documents requested by your accountant" if follow_up else "Documents requested by your accountant"
    # No names, filenames, financial values, findings, periods, tracking or attachments.
    opener = "A quick follow-up: we are still waiting for these items." if follow_up else "Could you please provide the following items?"
    msg.set_content("Hello,\n\n" + opener + "\n\n" + "\n".join(f"- {x}" for x in items)
                    + "\n\nPlease use the secure sharing method you normally use with your accountant. "
                    "Please do not attach confidential documents to an email reply.\n\nThank you.")
    return msg


def _send(message: EmailMessage, config: tuple[str, str, str, str]) -> None:
    host, user, secret, _sender = config
    # Require implicit TLS and normal certificate/hostname validation.
    smtp = smtplib.SMTP_SSL(host, 465, timeout=8, context=ssl.create_default_context())
    try:
        smtp.login(user, secret)
        smtp.send_message(message, from_addr=str(message["From"]), to_addrs=[str(message["To"])])
    finally:
        # SMTP DATA being accepted is sufficient. A close failure is not a reason to resend.
        try:
            smtp.close()
        except OSError:
            pass


def _current_missing(period_id: int) -> list[str] | None:
    from apps.engine.evidence_review import read_review

    with get_session() as db:
        period = db.get(Period, period_id)
        if period is None:
            return None
        client = db.get(Client, period.client_id)
        pack = db.query(DataPack).filter_by(period_id=period_id).order_by(DataPack.id.desc()).first()
        files = db.query(StoredFile).filter_by(period_id=period_id).all()
        if client is None or pack is None or not files:
            return None
        review = read_review(pack.review_evidence_json, files, client=client, period=period)
    if not isinstance(review, dict):
        return None  # stale or unverified; do not guess
    raw = review.get("expected_missing") or []
    if not isinstance(raw, list):
        return None
    return list(dict.fromkeys(x for x in raw if isinstance(x, str) and _LABEL.fullmatch(x) and x in _allowed_labels()))[:20]


def _pending(row: ClientEmailReminder) -> list[str]:
    try:
        items = json.loads(row.pending_json)
    except (ValueError, TypeError):
        return []
    if not isinstance(items, list):
        return []
    return [x for x in items if isinstance(x, str) and _LABEL.fullmatch(x) and x in _allowed_labels()][:20]


def _selected(items: object, available: list[str]) -> list[str]:
    if not isinstance(items, list) or not 1 <= len(items) <= 20 \
            or any(not isinstance(x, str) or x not in available for x in items):
        raise ValueError("Confirm which missing items still need to be requested.")
    return list(dict.fromkeys(items))


def _public(row: ClientEmailReminder | None) -> dict | None:
    if not row:
        return None
    status = "delivery_unknown" if row.status == "sending" else row.status
    return {"recipient": row.recipient, "items": _pending(row), "status": status, "next_at": row.next_at}


def view(period_id: int) -> dict:
    with _LOCK, get_session() as db:
        if db.get(Period, period_id) is None:
            raise ValueError("Period was not found.")
        return {"task": _public(db.get(ClientEmailReminder, period_id)), "configured": _smtp_config() is not None}


def preview(period_id: int, recipient: object, items: object) -> dict:
    address = _address(recipient)
    selected = _selected(items, _current_missing(period_id) or [])
    config = _smtp_config()
    if config is None:
        raise ValueError("The firm's reminder email is not configured.")
    message = _message(address, selected, config[3], follow_up=False)
    return {"to": address, "from": config[3], "items": selected,
            "subject": str(message["Subject"]), "text": message.get_content()}


def _deliver(db, row: ClientEmailReminder, message: EmailMessage, config, *, next_status: str) -> None:
    row.status, row.next_at = "sending", None
    db.commit()  # claim before SMTP; interrupted/ambiguous sends are never auto-retried
    try:
        _send(message, config)
    except (OSError, smtplib.SMTPException, ValueError):
        row.status = "delivery_unknown"
    else:
        row.status = next_status
        if next_status == "waiting":
            row.next_at = int(time.time()) + FOLLOW_UP_SECONDS
    db.commit()


def start(period_id: int, recipient: object, items: object, confirmed: object, *, expected_sender: str) -> dict:
    if confirmed is not True:
        raise ValueError("Review and approve the email before sending.")
    with _LOCK, get_session() as db:
        config = _smtp_config()
        if config is None:
            raise ValueError("The firm's reminder email is not configured.")
        draft = preview(period_id, recipient, items)
        if config[3] != expected_sender or draft["from"] != expected_sender:
            raise ValueError("The sender changed. Preview the email again.")
        if db.get(Period, period_id) is None:
            raise ValueError("Period was not found.")
        row = db.get(ClientEmailReminder, period_id)
        if row is not None and row.status not in ("closed", "received"):
            raise ValueError("Close the current reminder before starting another.")
        if row is None:
            row = ClientEmailReminder(period_id=period_id)
            db.add(row)
        row.recipient, row.sender, row.pending_json = draft["to"], config[3], json.dumps(draft["items"])
        _deliver(db, row, _message(row.recipient, draft["items"], config[3], follow_up=False),
                 config, next_status="waiting")
        return {"task": _public(row), "configured": True}


def resolve(period_id: int, items: object = None, *, close: bool = False) -> dict:
    with _LOCK, get_session() as db:
        row = db.get(ClientEmailReminder, period_id)
        if row is None:
            raise ValueError("No reminder was found.")
        pending = _pending(row)
        if close:
            row.status, row.next_at, pending = "closed", None, []
        else:
            done = _selected(items, pending)
            pending = [item for item in pending if item not in done]
            if not pending:
                row.status, row.next_at = "received", None
        row.pending_json = json.dumps(pending)
        db.commit()
        return {"task": _public(row), "configured": _smtp_config() is not None}


def tick() -> bool:
    """Send at most one follow-up per poll, only for still-current missing items."""
    config = _smtp_config()
    if config is None:
        return False
    with _LOCK, get_session() as db:
        now = int(time.time())
        due = db.query(ClientEmailReminder).filter_by(status="waiting").filter(
            ClientEmailReminder.next_at <= now
        ).order_by(ClientEmailReminder.next_at).limit(10).all()
        for row in due:
            if row.sender != config[3]:
                row.status, row.next_at = "sender_changed", None
                db.commit()
                continue
            if db.get(Period, row.period_id) is None:
                db.delete(row)
                db.commit()
                continue
            current = _current_missing(row.period_id)
            if current is None:
                # Wait for a rebuilt pack after new/reclassified files, without blocking other clients.
                row.next_at = now + 300
                db.commit()
                continue
            pending = [item for item in _pending(row) if item in current]
            row.pending_json = json.dumps(pending)
            if not pending:
                row.status, row.next_at = "received", None
                db.commit()
                continue
            try:
                recipient = _address(row.recipient)
            except ValueError:
                row.status, row.next_at = "delivery_unknown", None
                db.commit()
                continue
            _deliver(db, row, _message(recipient, pending, config[3], follow_up=True),
                     config, next_status="followed_up")
            return True
        return False
