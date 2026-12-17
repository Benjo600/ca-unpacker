from __future__ import annotations

from datetime import datetime, timezone

from apps.engine.db import Client, DataPack, Period, get_session


def list_reports() -> dict:
    from apps.engine.pipeline import get_period_pack

    session = get_session()
    try:
        records = (
            session.query(DataPack, Period, Client)
            .join(Period, DataPack.period_id == Period.id)
            .join(Client, Period.client_id == Client.id)
            .order_by(DataPack.created_at.desc(), DataPack.id.desc())
            .all()
        )
        seen_periods: set[int] = set()
        packs = []
        for pack, period, client in records:
            if period.id in seen_periods:
                continue
            seen_periods.add(period.id)
            view = get_period_pack(period.id) or {}
            outputs = view.get("outputs") or []
            if not outputs and not view.get("retained_unread"):
                continue
            packs.append(
                {
                    "pack_id": view.get("id") or pack.id,
                    "historical": bool(view.get("historical")),
                    "retained_unread": bool(view.get("retained_unread")),
                    "period_id": period.id,
                    "period_label": period.label,
                    "client_name": client.name,
                    "folder": view.get("path") or "",
                    "row_count": int(view.get("row_count") or 0),
                    "created_at": view.get("pack_generation"),
                    "outputs": [
                        {
                            "key": item.get("key") or "",
                            "label": item.get("label") or "",
                            "path": item.get("path") or "",
                            "rows": int(item.get("rows") or 0),
                            # What ``rows`` counts, when the workbook counts
                            # something more specific than rows: the purchase
                            # register counts invoices and carries its line
                            # items separately, and its cover says so.
                            "row_label": str(item.get("row_label") or ""),
                            "line_item_rows": int(item.get("line_item_rows") or 0),
                            "status": item.get("status") or "",
                        }
                        for item in outputs
                    ],
                }
            )
    finally:
        session.close()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "packs": packs,
    }
