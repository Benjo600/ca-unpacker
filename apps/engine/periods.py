from __future__ import annotations

import re
from datetime import date

from apps.engine.clients import _remove_empty_dir, get_client
from apps.engine.db import Client, Period, get_session, next_workspace_id

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}
_MONTH_YEAR_RE = re.compile(
    r"^\s*(?P<month>[A-Za-z]{3,9})[\s\-/.,]*(?P<year>(?:19|20)\d{2})\s*$"
)
_NUMERIC_RE = re.compile(
    r"^\s*(?P<month>\d{1,2})[\s\-/.,]+(?P<year>(?:19|20)\d{2})\s*$"
)


def suggested_period_label(today: date | None = None) -> str:
    when = today or date.today()
    return when.strftime("%b %Y")


def normalize_period_label(label: str) -> str:
    """Return the canonical ``Mon YYYY`` form, or raise a plain-language error.

    A period name ends up in folder names, dashboard filters and the workbook
    cover, so a typo ("13 2026", "Oct-26") used to create a second, unusable
    month. Only a real month plus a four-digit year is accepted now.
    """
    cleaned = " ".join(str(label or "").split())
    if not cleaned:
        raise ValueError("Give the month a name, e.g. Aug 2026.")
    if len(cleaned) > 80:
        raise ValueError("That month name is too long.")

    match = _MONTH_YEAR_RE.match(cleaned)
    if match:
        month = _MONTHS.get(match.group("month").lower())
        year = int(match.group("year"))
    else:
        match = _NUMERIC_RE.match(cleaned)
        month = int(match.group("month")) if match else None
        year = int(match.group("year")) if match else None
        if month is not None and not 1 <= month <= 12:
            month = None
    if not month:
        raise ValueError(
            "Use a month and year, e.g. Oct 2026. "
            "Numbers must look like 10/2026."
        )
    return date(year, month, 1).strftime("%b %Y")



def _period_dict(row: Period) -> dict:
    return {
        "id": row.id,
        "client_id": row.client_id,
        "label": row.label,
        "tolerance_days_override": row.tolerance_days_override,
        "tolerance_amount_override": row.tolerance_amount_override,
    }


def list_periods(client_id: int) -> list[dict]:
    session = get_session()
    try:
        rows = (
            session.query(Period)
            .filter(Period.client_id == client_id)
            .order_by(Period.created_at.desc())
            .all()
        )
        return [_period_dict(row) for row in rows]
    finally:
        session.close()


def get_period(period_id: int) -> dict | None:
    try:
        key = int(period_id)
    except (TypeError, ValueError):
        return None
    if key <= 0:
        return None
    session = get_session()
    try:
        row = session.get(Period, key)
        if row is None:
            return None
        return _period_dict(row)
    finally:
        session.close()


def set_period_tolerances(period_id: int, days=None, amount=None) -> dict:
    """Set (or clear, with both None) this month's allowance override.

    A single side may be given on its own: the other side then keeps this
    month's existing override or, if none, the client's saved default, so the
    override actually takes effect instead of storing a half-empty pair.
    """
    from apps.engine.clients import _clean_amount, _clean_days

    days_blank = days is None or (isinstance(days, str) and not days.strip())
    amount_blank = amount is None or (isinstance(amount, str) and not amount.strip())
    session = get_session()
    try:
        row = session.get(Period, period_id)
        if row is None:
            raise ValueError("Period was not found.")
        if days_blank and amount_blank:
            days_value = None
            amount_value = None
        else:
            if not days_blank:
                days_value = _clean_days(days)
            elif row.tolerance_days_override is not None:
                days_value = int(row.tolerance_days_override)
            else:
                client = session.get(Client, row.client_id)
                days_value = int(getattr(client, "tolerance_days", 0) or 0)
            if not amount_blank:
                amount_value = _clean_amount(amount)
            elif row.tolerance_amount_override is not None:
                amount_value = float(row.tolerance_amount_override)
            else:
                client = session.get(Client, row.client_id)
                stored = getattr(client, "tolerance_amount", None)
                amount_value = float(stored if stored is not None else 1.0)
        row.tolerance_days_override = days_value
        row.tolerance_amount_override = amount_value
        session.commit()
        session.refresh(row)
        return _period_dict(row)
    finally:
        session.close()


def delete_period(period_id: int) -> dict:
    """Delete one month: its files, rows, pack and decisions, plus its folder.

    A mistyped period used to be permanent - the only way out was deleting the
    whole client. The client and the other months are left alone.
    """
    from apps.engine.db import ClientEmailReminder, DataPack, ExtractedRow, Job, ReconDecision, RowApproval, StoredFile
    from apps.engine.library import get_library_path, secure_delete_tree
    from apps.engine.legacy_preview_cache import purge_previews
    from apps.engine.recon_service import delete_workspace_reconciliation
    from apps.engine.settings import forget_ui_location, isolated_period_output_dir

    session = get_session()
    try:
        next_workspace_id(session, "period")  # Preserve the legacy high-water mark before deletion.
        row = session.get(Period, period_id)
        if row is None:
            raise ValueError("Period was not found.")
        label = row.label
        client_id = row.client_id
        busy = (
            session.query(Job)
            .filter(
                Job.period_id == period_id,
                Job.status.in_(("queued", "routing", "parsing", "cancel_requested")),
            )
            .count()
        )
        if busy:
            raise ValueError("This period is still being processed. Wait for it to finish.")
        try:
            dest = isolated_period_output_dir(row)
        except OSError:
            dest = None
        delete_workspace_reconciliation(session, period_id=period_id)
        session.query(ExtractedRow).filter(ExtractedRow.period_id == period_id).delete()
        session.query(ClientEmailReminder).filter_by(period_id=period_id).delete()
        session.query(DataPack).filter(DataPack.period_id == period_id).delete()
        session.query(ReconDecision).filter(ReconDecision.period_id == period_id).delete()
        session.query(RowApproval).filter(RowApproval.period_id == period_id).delete()
        files = session.query(StoredFile.id).filter(StoredFile.period_id == period_id)
        preview_file_ids = [file_id for (file_id,) in files]
        session.query(StoredFile).filter(StoredFile.period_id == period_id).delete()
        session.query(Job).filter(Job.period_id == period_id).delete()
        session.delete(row)
        session.commit()
    finally:
        session.close()

    purge_previews(preview_file_ids)
    disk = get_library_path() / "files" / str(client_id) / str(period_id)
    if disk.exists():
        secure_delete_tree(disk)
    # Same reason as delete_client: a pointer at this month would reopen a row
    # that no longer exists on the next launch.
    forget_ui_location(period_ids=[period_id])
    if dest is not None and dest.is_dir():
        secure_delete_tree(dest)
    if dest is not None:
        _remove_empty_dir(dest.parent)
    try:
        from apps.engine.preflight import report_path

        report_path(int(period_id)).unlink(missing_ok=True)
    except Exception:  # noqa: BLE001 - stale report cleanup must not fail deletion
        pass
    # A deleted month must not leave encrypted pack versions behind for a
    # later period that reuses the same friendly folder name. Ownership
    # metadata also refuses them if this cleanup cannot remove a locked copy.
    try:
        from apps.engine import safety

        safety.purge_owned_snapshots(
            period_ids=[int(period_id)],
            targets=[dest] if dest is not None else [],
        )
    except (OSError, ValueError):
        pass
    return {"period_id": period_id, "client_id": client_id, "label": label}


def effective_tolerances(period_id: int) -> tuple[int, float]:
    """The allowance actually used: this month's override, else the client's."""
    period = get_period(period_id)
    if period is None:
        return (0, 1.0)
    if (
        period.get("tolerance_days_override") is not None
        and period.get("tolerance_amount_override") is not None
    ):
        return (
            int(period["tolerance_days_override"]),
            float(period["tolerance_amount_override"]),
        )
    client = get_client(period["client_id"]) or {}
    return (
        int(client.get("tolerance_days") or 0),
        float(client.get("tolerance_amount") if client.get("tolerance_amount") is not None else 1.0),
    )


def create_period(client_id: int, label: str) -> dict:
    cleaned = normalize_period_label(label)

    session = get_session()
    try:
        period_id = next_workspace_id(session, "period")
        if session.get(Client, client_id) is None:
            raise ValueError("Client was not found.")
        existing = (
            session.query(Period)
            .filter(Period.client_id == client_id, Period.label == cleaned)
            .first()
        )
        if existing is not None:
            raise ValueError(f"{cleaned} already exists for this client.")
        row = Period(id=period_id, client_id=client_id, label=cleaned)
        session.add(row)
        session.commit()
        session.refresh(row)
        return _period_dict(row)
    finally:
        session.close()
