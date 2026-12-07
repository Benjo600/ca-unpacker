from __future__ import annotations

import json
import shutil

from apps.engine.db import (
    Client,
    ClientEmailReminder,
    DataPack,
    ExtractedRow,
    Job,
    Period,
    ReconDecision,
    RowApproval,
    StoredFile,
    get_session,
    next_workspace_id,
)
from apps.engine.firm import get_firm, save_firm
from apps.engine.library import get_library_path
from apps.engine.profiles import EXTRA_FIELDS, normalize_profile, resolve_profile
from apps.engine.settings import (
    forget_ui_location,
    get_output_root,
    isolated_period_output_dir,
    safe_folder_name,
)
from apps.engine.validators.gstin import GSTIN_RE, gstin_checksum_ok


def _normalize_gstin(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().upper()
    if not cleaned:
        return None
    if len(cleaned) != 15:
        raise ValueError("GSTIN must be 15 characters if you enter one.")
    if not GSTIN_RE.match(cleaned):
        raise ValueError("That does not look like a GSTIN.")
    if not gstin_checksum_ok(cleaned):
        # A single mistyped character still looks like a GSTIN, so only the
        # check digit catches it. Storing it would break every GSTR upload for
        # this client, and editing is the only way back.
        raise ValueError(
            "That GSTIN's last character does not match its check digit. Check for a typo."
        )
    return cleaned


def _clean_client_name(name: str | None) -> str:
    cleaned = (name or "").strip()
    if not cleaned:
        raise ValueError("Client name is required.")
    if len(cleaned) > 200:
        raise ValueError("Client name is too long.")
    return cleaned


def _stored_profile(row: Client) -> dict:
    extras: dict = {}
    try:
        parsed = json.loads(row.profile_json or "{}")
    except json.JSONDecodeError:
        parsed = {}
    if isinstance(parsed, dict):
        extras = parsed
    return {
        "profession_key": row.profession_key or "",
        "profession_label": row.profession_label or "",
        "entity_type": row.entity_type or "",
        "gst_registered": None if row.gst_registered is None else bool(row.gst_registered),
        "books": extras.get("books") or "",
        "banks": extras.get("banks") or [],
        "broker": extras.get("broker") or "",
        "notes": extras.get("notes") or "",
    }


def client_to_dict(row: Client) -> dict:
    profile = _stored_profile(row)
    resolved = resolve_profile({**profile, "gstin": row.gstin})
    return {
        "id": row.id,
        "name": row.name,
        "gstin": row.gstin,
        "profile": profile,
        "profile_summary": resolved["summary"],
        "profile_is_set": resolved["is_set"],
        "tolerance_days": int(row.tolerance_days or 0),
        "tolerance_amount": float(
            row.tolerance_amount if row.tolerance_amount is not None else 1.0
        ),
    }


def _apply_profile(row: Client, profile: dict | None) -> dict:
    normalized = normalize_profile(profile)
    row.profession_key = normalized["profession_key"] or None
    row.profession_label = normalized["profession_label"] or None
    row.entity_type = normalized["entity_type"] or None
    row.gst_registered = (
        None if normalized["gst_registered"] is None else int(normalized["gst_registered"])
    )
    # profile_json also carries settings this screen does not edit (folder-health
    # rule-pack answers).  Merge instead of replacing, or saving the profile
    # would silently wipe them.
    try:
        existing = json.loads(row.profile_json or "{}")
    except (TypeError, json.JSONDecodeError):
        existing = {}
    if not isinstance(existing, dict):
        existing = {}
    extras = dict(existing)
    for name in EXTRA_FIELDS:
        if normalized[name] in (None, "", []):
            extras.pop(name, None)
        else:
            extras[name] = normalized[name]
    row.profile_json = json.dumps(extras)
    return normalized


def get_client(client_id: int) -> dict | None:
    session = get_session()
    try:
        row = session.get(Client, client_id)
        if row is None:
            return None
        return client_to_dict(row)
    finally:
        session.close()


def list_clients() -> list[dict]:
    session = get_session()
    try:
        rows = session.query(Client).order_by(Client.name.asc()).all()
        return [client_to_dict(row) for row in rows]
    finally:
        session.close()


def create_client(name: str, gstin: str | None = None, profile: dict | None = None) -> dict:
    firm = get_firm()
    if firm is None:
        firm = save_firm("My firm")

    cleaned = _clean_client_name(name)

    gstin_value = _normalize_gstin(gstin)

    session = get_session()
    try:
        client_id = next_workspace_id(session, "client")
        existing = (
            session.query(Client)
            .filter(Client.firm_id == firm["id"], Client.name == cleaned)
            .first()
        )
        if existing is not None:
            raise ValueError("A client with that name already exists.")

        row = Client(id=client_id, firm_id=firm["id"], name=cleaned, gstin=gstin_value)
        _apply_profile(row, profile)
        session.add(row)
        session.commit()
        session.refresh(row)
        return client_to_dict(row)
    finally:
        session.close()


def update_client_identity(
    client_id: int, name: str | None, gstin: str | None = None
) -> dict:
    """Correct a client's legal name and GSTIN without deleting the client.

    The name is printed on every workbook cover and the GSTIN heads every GSTR
    upload file, so a typo used to mean deleting the client and starting the
    months again. The checks here are the create screen's own, run through the
    same helpers, so an edit cannot slip in an identity that create would have
    refused.
    """
    cleaned = _clean_client_name(name)
    gstin_value = _normalize_gstin(gstin)
    session = get_session()
    try:
        row = session.get(Client, client_id)
        if row is None:
            raise ValueError("Client was not found.")
        duplicate = (
            session.query(Client)
            .filter(
                Client.firm_id == row.firm_id,
                Client.name == cleaned,
                Client.id != row.id,
            )
            .first()
        )
        if duplicate is not None:
            raise ValueError("A client with that name already exists.")
        row.name = cleaned
        row.gstin = gstin_value
        session.commit()
        session.refresh(row)
        return client_to_dict(row)
    finally:
        session.close()


def update_client_profile(client_id: int, profile: dict | None) -> dict:
    session = get_session()
    try:
        row = session.get(Client, client_id)
        if row is None:
            raise ValueError("Client was not found.")
        _apply_profile(row, profile)
        session.commit()
        session.refresh(row)
        return client_to_dict(row)
    finally:
        session.close()


def set_client_tolerances(client_id: int, days, amount) -> dict:
    """Save this client's usual date and rupee allowance for reconciliation."""
    days_value = _clean_days(days)
    amount_value = _clean_amount(amount)
    session = get_session()
    try:
        row = session.get(Client, client_id)
        if row is None:
            raise ValueError("Client was not found.")
        row.tolerance_days = days_value
        row.tolerance_amount = amount_value
        session.commit()
        session.refresh(row)
        return client_to_dict(row)
    finally:
        session.close()


def _clean_days(value) -> int:
    try:
        days = int(value)
    except (TypeError, ValueError):
        raise ValueError("The date allowance must be a whole number of days.") from None
    if days < 0 or days > 30:
        raise ValueError("The date allowance must be between 0 and 30 days.")
    return days


def _clean_amount(value) -> float:
    try:
        amount = round(float(value), 2)
    except (TypeError, ValueError):
        raise ValueError("The rupee allowance must be a number.") from None
    if amount < 0 or amount > 1000:
        raise ValueError("The rupee allowance must be between 0 and 1000.")
    return amount


def delete_client(client_id: int) -> None:
    from apps.engine.legacy_preview_cache import purge_previews
    from apps.engine.recon_service import delete_workspace_reconciliation

    session = get_session()
    try:
        next_workspace_id(session, "client")  # Preserve the legacy high-water mark before deletion.
        next_workspace_id(session, "period")
        client = session.get(Client, client_id)
        if client is None:
            raise ValueError("Client was not found.")
        cid = client.id
        busy = (
            session.query(Job)
            .join(Period, Job.period_id == Period.id)
            .filter(
                Period.client_id == cid,
                Job.status.in_(("queued", "routing", "parsing", "cancel_requested")),
            )
            .count()
        )
        if busy:
            # Mirror delete_period: an import still running would recreate the
            # rows and write into the folder that was just removed.
            raise ValueError("This client is still being processed. Wait for it to finish.")
        delete_workspace_reconciliation(session, client_id=cid)
        folders = []
        preview_file_ids = []
        period_ids = []
        for period in session.query(Period).filter(Period.client_id == cid).all():
            period_id = period.id
            period_ids.append(period_id)
            try:
                folders.append(isolated_period_output_dir(period))
            except OSError:
                pass  # Never fall back to a possibly shared legacy folder.
            session.query(ExtractedRow).filter(ExtractedRow.period_id == period_id).delete()
            session.query(ClientEmailReminder).filter_by(period_id=period_id).delete()
            session.query(DataPack).filter(DataPack.period_id == period_id).delete()
            session.query(ReconDecision).filter(ReconDecision.period_id == period_id).delete()
            session.query(RowApproval).filter(RowApproval.period_id == period_id).delete()
            files = session.query(StoredFile.id).filter(StoredFile.period_id == period_id)
            preview_file_ids.extend(file_id for (file_id,) in files)
            session.query(StoredFile).filter(StoredFile.period_id == period_id).delete()
            session.query(Job).filter(Job.period_id == period_id).delete()
        session.query(Period).filter(Period.client_id == cid).delete()
        session.delete(client)
        session.commit()
    finally:
        session.close()

    purge_previews(preview_file_ids)
    # The desk remembers the client it was last showing. Left behind, that
    # pointer reopens a row that no longer exists and the Clients screen keeps
    # a red "Client was not found." that no reload can clear.
    forget_ui_location(client_id=cid, period_ids=period_ids)

    disk = get_library_path() / "files" / str(cid)
    if disk.exists():
        shutil.rmtree(disk, ignore_errors=True)
    for dest in folders:
        if dest.is_dir():
            shutil.rmtree(dest, ignore_errors=True)
