"""Explicit approval for rows a parser had to infer.

An inferred bank row is not printed in the statement: it exists because the
running balance jumped by an amount nothing else explains. A CA has to look at
it and say yes or no. The decision is stored against a fingerprint of the row
(file, date, amounts, narration) so it survives the pack being rebuilt, which
deletes and re-inserts every extracted row.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from apps.engine.db import ExtractedRow, RowApproval, get_session

APPROVED = "approved"
REJECTED = "rejected"
PENDING = "pending"


def _money_text(value) -> str:
    if value in (None, ""):
        return ""
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return str(value)


def row_key(file_id: int | None, kind: str, row: dict) -> str:
    """A fingerprint stable across rebuilds, but specific enough to be one row."""
    parts = [
        str(file_id if file_id is not None else ""),
        str(kind or ""),
        str(row.get("date") or "")[:20],
        _money_text(row.get("debit")),
        _money_text(row.get("credit")),
        _money_text(row.get("balance")),
        " ".join(str(row.get("description") or "").split())[:120],
    ]
    return "|".join(parts)[:320]


def decisions_for(period_id: int) -> dict[str, str]:
    session = get_session()
    try:
        rows = session.query(RowApproval).filter(RowApproval.period_id == period_id).all()
        return {row.row_key: row.decision for row in rows}
    finally:
        session.close()


def set_decision(
    period_id: int,
    key: str,
    decision: str,
    note: str | None = None,
) -> str:
    """Record (or replace) the decision for one row fingerprint."""
    if not isinstance(decision, str) or not decision.strip():
        raise ValueError("Choose approved or rejected.")
    decision = decision.strip().lower()
    if decision not in {APPROVED, REJECTED, PENDING}:
        raise ValueError(f"Unknown approval decision: {decision!r}")
    session = get_session()
    try:
        record = (
            session.query(RowApproval)
            .filter(RowApproval.period_id == period_id, RowApproval.row_key == key)
            .one_or_none()
        )
        now = datetime.now(timezone.utc)
        if record is None:
            record = RowApproval(period_id=period_id, row_key=key)
            session.add(record)
        record.decision = decision
        record.note = (note or "")[:1000] or None
        record.decided_at = now
        record.updated_at = now
        session.commit()
        return decision
    finally:
        session.close()


def apply_decisions(period_id: int, files: list[dict], *, decisions: dict | None = None) -> int:
    """Stamp each row in ``files`` with the decision already made for it.

    Mutates the row dicts in place and returns how many approved rows were
    found, so the pack writer knows what may leave the in-app review queue.
    """
    if decisions is None:
        decisions = decisions_for(period_id)
    if not decisions:
        return 0
    approved = 0
    for item in files or []:
        file_id = item.get("file_id")
        for row in item.get("rows") or []:
            key = row_key(file_id, item.get("kind") or "bank", row)
            decision = decisions.get(key)
            if not decision:
                continue
            row["approval"] = decision
            if decision == APPROVED:
                approved += 1
    return approved


def decide_row(row_id: int, decision: str = APPROVED, note: str | None = None) -> dict:
    """Approve or reject one stored extracted row by its database id."""
    session = get_session()
    try:
        extracted = session.get(ExtractedRow, int(row_id))
        if extracted is None:
            return {"ok": False, "error": "That row is no longer in the library."}
        try:
            payload = json.loads(extracted.payload_json)
        except (TypeError, ValueError):
            payload = {}
        if not isinstance(payload, dict):
            payload = {}
        if extracted.kind != "bank" or not is_inferred(payload):
            return {"ok": False, "error": "Only an inferred bank row can be reviewed here."}
        key = row_key(extracted.file_id, extracted.kind, payload)
        period_id = extracted.period_id
    finally:
        session.close()
    recorded = set_decision(period_id, key, decision, note)
    return {"ok": True, "decision": recorded, "row_id": int(row_id), "row_key": key}


def pending_rows(period_id: int, files: list[dict]) -> list[dict]:
    """Rows that are inferred and still waiting for a decision."""
    decisions = decisions_for(period_id)
    waiting: list[dict] = []
    for item in files or []:
        file_id = item.get("file_id")
        for row in item.get("rows") or []:
            if not is_inferred(row):
                continue
            decision = decisions.get(row_key(file_id, item.get("kind") or "bank", row))
            if decision in {APPROVED, REJECTED}:
                continue
            waiting.append(row)
    return waiting


def is_inferred(row: dict) -> bool:
    if row.get("needs_approval"):
        return True
    flags = row.get("flags") if row.get("flags") is not None else row.get("validation_flags")
    if isinstance(flags, str):
        return "inferred_from_balance" in flags
    return "inferred_from_balance" in (flags or [])



def approval_version(decisions: dict) -> str:
    blob = json.dumps(decisions, sort_keys=True, ensure_ascii=True).encode("ascii")
    return hashlib.sha256(blob).hexdigest()


def exportable_bank_row(row: dict) -> bool:
    return not is_inferred(row) or row.get("approval") == APPROVED


def bank_export_view(files: list[dict]) -> list[dict]:
    """Use the same accepted rows for the workbook, totals, and reconciliation."""
    from apps.engine.validators.balance import check_balance

    result = []
    for item in files:
        if "approval_review_rows" in item:
            result.append(item)
            continue
        rows = item.get("rows") or []
        kept_indexed, withheld_indexed = [], []
        for ordinal, row in enumerate(rows, start=1):
            target = kept_indexed if exportable_bank_row(row) else withheld_indexed
            target.append((ordinal, row))
        pending_indexed = [
            (ordinal, row) for ordinal, row in withheld_indexed if row.get("approval") != REJECTED
        ]
        kept = [row for _ordinal, row in kept_indexed]
        pending = [row for _ordinal, row in pending_indexed]
        check = dict(item.get("check") or {})
        if withheld_indexed:
            kept = [dict(row) for row in kept]
            opening = None if check.get("opening_inferred") else check.get("opening_balance")
            closing = check.get("stated_closing")
            recalculated = check_balance(kept, opening, closing)
            if opening is not None:
                # The normal validator follows printed balances at each line.
                # The export total must instead accumulate only accepted amounts.
                computed = Decimal(str(opening))
                for row in kept:
                    computed += Decimal(str(row.get("credit") or 0))
                    computed -= Decimal(str(row.get("debit") or 0))
                recalculated["computed_closing"] = float(
                    computed.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                )
                if closing is not None and abs(computed - Decimal(str(closing))) > Decimal("1.00"):
                    recalculated.update(match=False, status="mismatch")
                elif recalculated["status"] == "match":
                    recalculated.update(match=False, status="unverified")
            else:
                recalculated["computed_closing"] = None
            recalculated["flags"] = list(dict.fromkeys([
                *(check.get("flags") or []), *recalculated["flags"], "inferred_rows_excluded",
            ]))
            check.update(recalculated)
        check["row_count"] = len(kept)
        result.append({
            **item,
            "rows": kept,
            "check": check,
            "approval_review_rows": pending,
            "withheld_row_count": len(withheld_indexed),
            **({
                "source_row_ordinals": [ordinal for ordinal, _row in kept_indexed],
                "source_pending_ordinals": [ordinal for ordinal, _row in pending_indexed],
            } if item.get("source_catalog") else {}),
        })
    return result
