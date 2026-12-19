"""Excel and PDF exports for persisted reconciliation runs.

The workbook is a complete evidence pack: executive summary, matched records,
unmatched records on both sides, exceptions, duplicates, partial matches,
manual decisions, audit history and source references.  Every figure is read
from the persisted run snapshot, never recalculated from a live dataset.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from textwrap import wrap
from typing import Any, Iterable, Mapping, Sequence
from uuid import uuid4

from openpyxl import Workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from apps.engine.private_workbook import save_workbook
from apps.engine.db import (
    Period,
    ReconAuditEvent,
    ReconException,
    ReconMatch,
    ReconRun,
    get_session,
)
from apps.engine.firm import get_firm
from apps.engine.pack.style import (
    BODY_FONT,
    COVER_TITLE_FONT,
    LABEL_FONT,
    META_FONT,
    MONEY_FORMAT,
    ROW_RULE,
    SECTION_FONT,
    mark_exception,
    print_setup,
    put,
    style_body,
    style_header,
)
from apps.engine.recon_engine import EXCEPTION_LABELS, public_reason_code
from apps.engine.row_approvals import APPROVED, decisions_for, is_inferred, row_key
from apps.engine.settings import isolated_period_output_dir
from apps.engine.timestamps import as_local


def _json_load(text: str | None, fallback):
    try:
        value = json.loads(text or "")
    except (TypeError, ValueError, json.JSONDecodeError):
        return fallback
    return value


# The palette, fonts and rules live in pack.style.  A row is ruled with one
# hairline; only a status cell that needs attention is set off.
BORDER = ROW_RULE

# Statuses that earn the exception mark on their status cell.
EXCEPTION_STATUSES = {
    "proposed",
    "unmatched",
    "duplicate",
    "reversal_candidate",
    "rejected",
    "open",
    "investigating",
    "assigned",
    "reopened",
}


def _money(value: Any):
    try:
        return round(float(value), 2)
    except (TypeError, ValueError):
        return None


def _direction_summary(totals: Mapping) -> list[tuple[str, Any]]:
    """Money lines that account for every record, exactly once.

    Debit and credit are shown only when they carry money.  Rows with a single
    unsigned amount and no debit/credit direction (GSTR-2B, purchase and sales
    registers) are reported as their own line, never as a zero that reads like
    "no money".  Older persisted runs have no undirected key: their remainder
    after debit and credit is shown instead, so the totals still add up.
    When currencies were not combined, no numeric total is invented (never a
    false zero): the line names why a total is unavailable instead.
    """

    mixed = bool(totals.get("mixed_currencies"))
    debit = _money(totals.get("debit_total"))
    credit = _money(totals.get("credit_total"))
    total = _money(totals.get("records_amount_total"))
    if total is None and not mixed:
        left = _money(totals.get("left_amount"))
        right = _money(totals.get("right_amount"))
        if left is not None or right is not None:
            total = round((left or 0.0) + (right or 0.0), 2)
    if mixed or total is None:
        reason = "Not combined (mixed currencies)" if mixed else "Not available"
        return [("Total value of all records", reason)]
    undirected = _money(totals.get("undirected_total"))
    if undirected is None:
        undirected = max(0.0, round(total - (debit or 0.0) - (credit or 0.0), 2))
    lines: list[tuple[str, Any]] = []
    if debit:
        lines.append(("Total debit value", debit))
    if credit:
        lines.append(("Total credit value", credit))
    if undirected:
        lines.append(("Total value with no debit/credit direction", undirected))
    lines.append(("Total value of all records", total))
    return lines


def _stamp(value: datetime | None, *, seconds: bool = False) -> str:
    """Present a stored UTC moment in the machine's local time, like Reports."""
    if value is None:
        return ""
    fmt = "%d-%b-%Y %H:%M:%S" if seconds else "%d-%b-%Y %H:%M"
    return as_local(value).strftime(fmt)


def _combined_money(totals: Mapping, key: str) -> Any:
    if totals.get("mixed_currencies"):
        return "Not combined (mixed currencies)"
    return _money(totals.get(key))


def _status_label(status: str) -> str:
    return str(status or "").replace("_", " ").title()


def _write_title(sheet, title: str, subtitle: str = "") -> int:
    sheet["A1"] = title
    sheet["A1"].font = COVER_TITLE_FONT
    if subtitle:
        sheet["A2"] = subtitle
        sheet["A2"].font = META_FONT
        return 4
    return 3


def _write_header(sheet, row: int, headers: Sequence[str]) -> int:
    for column, value in enumerate(headers, start=1):
        put(sheet, row, column, value)
    style_header(sheet, len(headers), row)
    return row + 1


def _finish_table(sheet, header_row: int, last_row: int, last_column: int) -> None:
    if last_row >= header_row:
        sheet.auto_filter.ref = (
            f"A{header_row}:{get_column_letter(last_column)}{last_row}"
        )
        sheet.freeze_panes = f"A{header_row + 1}"
        style_body(
            sheet,
            header_row + 1,
            last_row,
            last_column,
            row_height=None,
            auto_align_numbers=True,
        )
    for column in range(1, last_column + 1):
        width = 18
        for row in range(header_row, min(last_row, header_row + 80) + 1):
            value = sheet.cell(row, column).value
            if value is not None:
                width = max(width, min(52, len(str(value)) + 3))
        sheet.column_dimensions[get_column_letter(column)].width = width
    print_setup(
        sheet,
        last_column,
        header_row=header_row,
        footer_parts=[sheet.title],
    )


def _write_kv(sheet, row: int, key: str, value: Any) -> int:
    label = put(sheet, row, 1, key)
    label.font = LABEL_FONT
    label.border = BORDER
    cell = put(sheet, row, 2, value)
    cell.font = BODY_FONT
    cell.border = BORDER
    return row + 1


def _exception_label(category: str) -> str:
    return EXCEPTION_LABELS.get(category, str(category).replace("_", " ").title())


def _record_label(record: Mapping) -> str:
    reference = str(record.get("reference") or "")
    party = str(record.get("party") or "")
    if reference and party:
        return f"{reference} · {party}"
    return reference or party or str(record.get("source") or "record")


def _record_amount(record: Mapping) -> Any:
    return _money(record.get("amount"))


def _match_amount(match: ReconMatch) -> float | None:
    values = [value for value in (match.left_amount, match.right_amount) if value is not None]
    return _money(max(values)) if values else None


def _source_rows(records: Iterable[Mapping]) -> list[list[Any]]:
    rows = []
    for record in records:
        rows.append(
            [
                record.get("row_id"),
                record.get("file_id"),
                record.get("file_name") or record.get("source") or "",
                record.get("kind") or "",
                record.get("source_page") or "",
                record.get("source_bbox") or "",
                record.get("reference") or "",
                record.get("party") or "",
                record.get("gstin") or "",
                record.get("date") or "",
                _money(record.get("amount")),
                record.get("currency") or "",
            ]
        )
    return rows


def _require_current_bank_approvals(period_id: int, matches: Sequence[ReconMatch]) -> None:
    """Keep stale approvals out of reports, including summary and audit totals."""
    inferred_keys = set()
    for match in matches:
        for snapshot in (match.left_records_json, match.right_records_json):
            records = _json_load(snapshot, [])
            for record in records if isinstance(records, list) else []:
                if not isinstance(record, dict) or record.get("kind") != "bank":
                    continue
                raw = record.get("raw")
                if isinstance(raw, dict) and is_inferred(raw):
                    inferred_keys.add(row_key(record.get("file_id"), "bank", raw))
    if inferred_keys:
        decisions = decisions_for(period_id)
        if any(decisions.get(key) != APPROVED for key in inferred_keys):
            raise ValueError(
                "Bank row approvals changed after this run. Rerun reconciliation before exporting."
            )


def export_reconciliation(run_id: int) -> dict:
    session = get_session()
    try:
        run = session.get(ReconRun, int(run_id))
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        all_matches = (
            session.query(ReconMatch)
            .filter(ReconMatch.run_id == run.id)
            .order_by(ReconMatch.ordinal.asc(), ReconMatch.id.asc())
            .all()
        )
        # History and exceptions may still reference previous match versions.
        # Check them too, before allocating either export file.
        _require_current_bank_approvals(run.period_id, all_matches)
        matches = [match for match in all_matches if not match.is_superseded]
        exceptions = (
            session.query(ReconException)
            .filter(ReconException.run_id == run.id)
            .order_by(ReconException.id.asc())
            .all()
        )
        audit = (
            session.query(ReconAuditEvent)
            .filter(ReconAuditEvent.run_id == run.id)
            .order_by(ReconAuditEvent.id.asc())
            .all()
        )
        counts = _json_load(run.counts_json, {})
        totals = _json_load(run.totals_json, {})
        checks = _json_load(run.checks_json, [])
        rules = _json_load(run.rules_snapshot_json, {})
        source_files = _json_load(run.source_files_json, [])
        period = session.get(Period, run.period_id)
        if period is None or period.client_id != run.client_id:
            raise ValueError("The source period for this reconciliation no longer exists.")
        folder = isolated_period_output_dir(period, create=True) / "Reconciliation"
        if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
            raise ValueError("The reconciliation export folder cannot be linked.")
        folder.mkdir(parents=True, exist_ok=True)
        generated = datetime.now(timezone.utc).astimezone()
        stamp = generated.strftime("%Y%m%d_%H%M%S")
        bundle_id = uuid4().hex
        xlsx_export_id = uuid4().hex
        pdf_export_id = uuid4().hex
        xlsx_path = folder / f"Reconciliation_{stamp}_{xlsx_export_id}.xlsx"
        pdf_path = folder / f"Reconciliation_{stamp}_{pdf_export_id}_summary.pdf"
        # The firm name is the one masthead line the run record does not hold.
        try:
            firm_name = str((get_firm() or {}).get("name") or "").strip()
        except Exception:  # a missing firm only leaves the line out
            firm_name = ""
        workbook = Workbook()
        summary = workbook.active
        summary.title = "Executive Summary"
        _write_summary(
            summary, run, counts, totals, checks, rules, source_files, generated,
            firm=firm_name, export_id=xlsx_export_id, bundle_id=bundle_id,
        )
        _write_match_sheet(
            workbook,
            "Matched",
            [match for match in matches if match.status in {"matched", "accepted", "manual", "timing_difference", "approved_adjustment"}],
            run,
        )
        _write_match_sheet(
            workbook,
            "Unmatched Source",
            [match for match in matches if match.status in {"unmatched", "rejected"} and _json_load(match.left_records_json, [])],
            run,
        )
        _write_match_sheet(
            workbook,
            "Unmatched Destination",
            [match for match in matches if match.status in {"unmatched", "rejected"} and _json_load(match.right_records_json, [])],
            run,
        )
        _write_exceptions_sheet(
            workbook,
            "Exceptions & Variances",
            exceptions,
            matches,
            run,
        )
        _write_match_sheet(
            workbook,
            "Duplicates",
            [match for match in matches if match.status == "duplicate"],
            run,
        )
        _write_match_sheet(
            workbook,
            "Partial Matches",
            [match for match in matches if match.classification == "partial" or match.match_type in {"partial", "one_to_many", "many_to_one", "manual_allocation"}],
            run,
        )
        _write_adjustments_sheet(workbook, matches, audit, run)
        _write_audit_sheet(workbook, audit, run)
        _write_sources_sheet(workbook, matches, run)
        save_workbook(workbook, xlsx_path)
        _write_pdf_summary(
            pdf_path, run, counts, totals, checks, exceptions, generated,
            export_id=pdf_export_id, bundle_id=bundle_id, matches=matches,
        )
        try:
            from apps.engine import export_notice

            export_notice.note_export_written(folder)
        except Exception:  # notice bookkeeping must never fail an export
            pass
        return {
            "run_id": run.id,
            "run_uuid": run.run_uuid,
            # Kept as the legacy bundle identifier for the pair of files.
            "export_id": bundle_id,
            "bundle_id": bundle_id,
            "xlsx_export_id": xlsx_export_id,
            "pdf_export_id": pdf_export_id,
            "folder": str(folder),
            "xlsx": str(xlsx_path),
            "pdf": str(pdf_path),
            "generated_at": generated.isoformat(),
        }
    finally:
        session.close()


def _write_summary(
    sheet,
    run: ReconRun,
    counts: Mapping,
    totals: Mapping,
    checks: Sequence[Mapping],
    rules: Mapping,
    source_files: Sequence[Mapping],
    generated: datetime,
    firm: str = "",
    *,
    export_id: str,
    bundle_id: str,
) -> None:
    row = _write_title(
        sheet,
        "Reconciliation Executive Summary",
        f"{run.client_name} · {run.period_label} · {run.workflow_label}",
    )
    details = [("Firm", firm)] if firm else []
    details.extend([
        ("Client", run.client_name),
        ("Financial year", run.financial_year),
        ("Period", run.period_label),
        ("Reconciliation type", run.workflow_label),
        ("Run ID", run.run_uuid),
        ("Export ID", export_id),
        ("Bundle ID", bundle_id),
        ("Run timestamp", _stamp(run.created_at)),
        ("Generated", _stamp(generated)),
        ("Rules version", f"{rules.get('ruleset', {}).get('name', 'Default')} v{rules.get('ruleset', {}).get('version', 1)}"),
        ("Engine", rules.get("engine_version") or ""),
        ("Completion status", _status_label(run.completion_status)),
        ("Actor", run.actor or "local user"),
    ])
    for key, value in details:
        row = _write_kv(sheet, row, key, value)
    row += 1
    put(sheet, row, 1, "Run metrics").font = SECTION_FONT
    row += 1
    row = _write_header(
        sheet,
        row,
        ["Metric", "Value"],
    )
    metrics = [
        ("Total records processed", int(totals.get("records_processed") or 0)),
        ("Matched records", int(totals.get("matched_records") or 0)),
        ("Unmatched records", int(totals.get("unmatched_records") or 0)),
        ("Requiring investigation", int(totals.get("proposed_records") or 0) + int(totals.get("reversal_records") or 0) + int(totals.get("duplicate_records") or 0)),
        ("Duplicate records", int(totals.get("duplicate_records") or 0)),
        ("Amount discrepancies", int(totals.get("amount_discrepancies") or 0)),
        ("Open exceptions", int(totals.get("open_exceptions") or 0)),
        ("Total exceptions", int(totals.get("total_exceptions") or 0)),
        ("Match rate %", float(totals.get("match_rate") or 0)),
        *_direction_summary(totals),
        ("Unresolved exception value", _combined_money(totals, "unresolved_amount")),
    ]
    for label, value in metrics:
        put(sheet, row, 1, label).border = BORDER
        cell = put(sheet, row, 2, value)
        cell.border = BORDER
        if "value" in label.lower() or "amount" in label.lower():
            cell.number_format = MONEY_FORMAT
        row += 1
    row += 1
    put(sheet, row, 1, "Source totals").font = SECTION_FONT
    row += 1
    row = _write_header(sheet, row, ["Side", "Rows", "Value"])
    for side_key, label in (("left", "Source A"), ("right", "Source B")):
        amount = _combined_money(totals, f"{side_key}_amount")
        values = [
            label,
            int(totals.get(f"{side_key}_rows") or 0),
            amount,
        ]
        for column, value in enumerate(values, start=1):
            cell = put(sheet, row, column, value)
            cell.border = BORDER
            if column == 3:
                cell.number_format = MONEY_FORMAT
        row += 1
    row += 1
    if totals.get("mixed_currencies"):
        put(sheet, row, 1, "No combined total: currencies were not converted.").font = META_FONT
        row += 1
        row = _write_header(sheet, row, ["Currency", "Source A amount", "Source B amount", "Difference"])
        for code, amounts in sorted((totals.get("by_currency") or {}).items()):
            for column, value in enumerate(
                (code, amounts.get("left_amount"), amounts.get("right_amount"), amounts.get("difference")), start=1
            ):
                put(sheet, row, column, value).border = BORDER
            row += 1
        row += 1
    put(sheet, row, 1, "Balance and source checks").font = SECTION_FONT
    row += 1
    if checks:
        row = _write_header(sheet, row, ["Check", "Status", "Difference", "Explanation"])
        for check in checks:
            put(sheet, row, 1, check.get("name") or "").border = BORDER
            put(sheet, row, 2, _status_label(str(check.get("status") or ""))).border = BORDER
            cell = put(sheet, row, 3, _money(check.get("difference")))
            cell.border = BORDER
            cell.number_format = MONEY_FORMAT
            put(sheet, row, 4, check.get("explanation") or "").border = BORDER
            row += 1
    else:
        put(sheet, row, 1, "No balance check was applicable to this workflow.")
        row += 1
    row += 1
    put(sheet, row, 1, "Rules snapshot").font = SECTION_FONT
    row += 1
    for note in rules.get("summary") or []:
        put(sheet, row, 1, note)
        row += 1
    row += 1
    put(sheet, row, 1, "Source documents").font = SECTION_FONT
    row += 1
    if source_files:
        row = _write_header(sheet, row, ["File ID", "File name", "Type", "Rows"])
        for source in source_files:
            put(sheet, row, 1, source.get("file_id")).border = BORDER
            put(sheet, row, 2, source.get("file_name")).border = BORDER
            put(sheet, row, 3, source.get("kind")).border = BORDER
            put(sheet, row, 4, source.get("rows")).border = BORDER
            row += 1
    else:
        put(sheet, row, 1, "No source file metadata was recorded.")
    sheet.column_dimensions["A"].width = 38
    sheet.column_dimensions["B"].width = 34
    sheet.column_dimensions["C"].width = 22
    sheet.column_dimensions["D"].width = 70
    sheet.freeze_panes = "A4"
    style_body(
        sheet,
        4,
        max(sheet.max_row, 4),
        4,
        row_height=None,
        auto_align_numbers=True,
    )
    print_setup(
        sheet,
        4,
        header_row=None,
        landscape=False,
        footer_parts=[run.client_name or "", run.period_label or "", "Reconciliation summary"],
    )


MATCH_HEADERS = [
    "Status",
    "Classification",
    "Confidence",
    "Match type",
    "Reference (Source A)",
    "Reference (Source B)",
    "Party / counterparty",
    "Date A",
    "Date B",
    "Amount A",
    "Amount B",
    "Difference",
    "Currency",
    "Reason",
    "Explanation",
    "Source A file",
    "Page A",
    "Source B file",
    "Page B",
    "Allocation",
    "Decided by",
    "Decision reason",
]


def _write_match_sheet(workbook: Workbook, title: str, matches: Sequence[ReconMatch], run: ReconRun) -> None:
    sheet = workbook.create_sheet(title[:31])
    row = _write_title(
        sheet,
        title,
        f"{run.client_name} · {run.period_label} · run {run.run_uuid[:8]}",
    )
    row = _write_header(sheet, row, MATCH_HEADERS)
    header_row = row - 1
    for match in matches:
        left = _json_load(match.left_records_json, [])
        right = _json_load(match.right_records_json, [])
        left_first = left[0] if left else {}
        right_first = right[0] if right else {}
        allocations = _json_load(match.allocations_json, [])
        values = [
            _status_label(match.status),
            match.classification.replace("_", " ").title(),
            match.confidence,
            match.match_type.replace("_", " ").title(),
            str(left_first.get("reference") or ""),
            str(right_first.get("reference") or ""),
            str(left_first.get("party") or right_first.get("party") or ""),
            str(left_first.get("date") or ""),
            str(right_first.get("date") or ""),
            _money(match.left_amount),
            _money(match.right_amount),
            _money(match.difference_amount),
            match.currency or "",
            public_reason_code(match.reason_code),
            match.explanation,
            str(left_first.get("file_name") or left_first.get("source") or ""),
            left_first.get("source_page") or "",
            str(right_first.get("file_name") or right_first.get("source") or ""),
            right_first.get("source_page") or "",
            "; ".join(
                f"{item.get('left_id')}→{item.get('right_id')}: {item.get('amount')}"
                for item in allocations
            ),
            match.decided_by or "",
            match.decision_reason or "",
        ]
        for column, value in enumerate(values, start=1):
            cell = put(sheet, row, column, value)
            cell.border = BORDER
            if column in {15, 21, 22}:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
            if column in {10, 11, 12}:
                cell.number_format = MONEY_FORMAT
        if str(match.status or "") in EXCEPTION_STATUSES:
            mark_exception(sheet, row, 1)
        row += 1
    currencies = {
        str(record.get("currency") or "unknown")
        for match in matches
        for side in (match.left_records_json, match.right_records_json)
        for record in _json_load(side, [])
        if record.get("amount") is not None
    }
    if len(currencies) > 1:
        put(sheet, row, 1, "No total: mixed currencies").font = LABEL_FONT
        row += 1
    elif matches:
        put(sheet, row, 1, "TOTAL").font = LABEL_FONT
        for column, total in (
            (10, sum(float(match.left_amount or 0) for match in matches)),
            (11, sum(float(match.right_amount or 0) for match in matches)),
            (12, sum(float(match.difference_amount or 0) for match in matches)),
        ):
            cell = put(sheet, row, column, _money(total))
            cell.number_format = MONEY_FORMAT
            cell.font = LABEL_FONT
        for column in range(1, len(MATCH_HEADERS) + 1):
            sheet.cell(row, column).border = BORDER
        row += 1
    else:
        put(sheet, row, 1, "No rows in this section.")
    _finish_table(sheet, header_row, max(header_row, row - 1), len(MATCH_HEADERS))


def _write_exceptions_sheet(
    workbook: Workbook,
    title: str,
    exceptions: Sequence[ReconException],
    matches: Sequence[ReconMatch],
    run: ReconRun,
) -> None:
    sheet = workbook.create_sheet(title[:31])
    row = _write_title(
        sheet,
        title,
        f"{run.client_name} · {run.period_label} · run {run.run_uuid[:8]}",
    )
    headers = [
        "Exception ID",
        "Category",
        "Status",
        "Severity",
        "Title",
        "Amount",
        "Currency",
        "Assigned to",
        "Resolution reason",
        "Source references",
        "Created",
        "Resolved",
    ]
    row = _write_header(sheet, row, headers)
    header_row = row - 1
    for exception in exceptions:
        source_refs = _json_load(exception.source_refs_json, [])
        values = [
            exception.id,
            _exception_label(exception.category),
            _status_label(exception.status),
            exception.severity.title(),
            exception.title,
            _money(exception.amount),
            exception.currency or "",
            exception.assigned_to or "",
            exception.resolution_reason or "",
            "; ".join(
                f"{item.get('file_name') or 'source'}"
                + (f" p.{item.get('page')}" if item.get("page") else "")
                for item in source_refs
            ),
            _stamp(exception.created_at),
            _stamp(exception.resolved_at),
        ]
        for column, value in enumerate(values, start=1):
            cell = put(sheet, row, column, value)
            cell.border = BORDER
            if column == 6:
                cell.number_format = MONEY_FORMAT
        if str(exception.status or "") in EXCEPTION_STATUSES:
            mark_exception(sheet, row, 3)
        row += 1
    currencies = {exception.currency or "unknown" for exception in exceptions if exception.amount is not None}
    if len(currencies) > 1:
        put(sheet, row, 1, "No total: mixed currencies").font = LABEL_FONT
        row += 1
    elif exceptions:
        put(sheet, row, 1, "TOTAL").font = LABEL_FONT
        total_cell = sheet.cell(
            row, 6, _money(sum(float(exception.amount or 0) for exception in exceptions))
        )
        total_cell.number_format = MONEY_FORMAT
        total_cell.font = LABEL_FONT
        for column in range(1, len(headers) + 1):
            sheet.cell(row, column).border = BORDER
        row += 1
    else:
        put(sheet, row, 1, "No exceptions in this run.")
    _finish_table(sheet, header_row, max(header_row, row - 1), len(headers))


def _write_adjustments_sheet(
    workbook: Workbook,
    matches: Sequence[ReconMatch],
    audit: Sequence[ReconAuditEvent],
    run: ReconRun,
) -> None:
    sheet = workbook.create_sheet("Manual Adjustments")
    row = _write_title(
        sheet,
        "Manual Adjustments and Decisions",
        f"{run.client_name} · {run.period_label} · run {run.run_uuid[:8]}",
    )
    headers = [
        "Match ID",
        "Status",
        "Classification",
        "Amount A",
        "Amount B",
        "Difference",
        "Decided by",
        "Decided at",
        "Reason",
    ]
    row = _write_header(sheet, row, headers)
    header_row = row - 1
    decisions = [
        match
        for match in matches
        if match.status in {"manual", "accepted", "timing_difference", "approved_adjustment"}
        or match.decided_by
    ]
    for match in decisions:
        values = [
            match.id,
            _status_label(match.status),
            match.classification.replace("_", " ").title(),
            _money(match.left_amount),
            _money(match.right_amount),
            _money(match.difference_amount),
            match.decided_by or "",
            _stamp(match.decided_at),
            match.decision_reason or "",
        ]
        for column, value in enumerate(values, start=1):
            cell = put(sheet, row, column, value)
            cell.border = BORDER
            if column in {4, 5, 6}:
                cell.number_format = MONEY_FORMAT
        row += 1
    if not decisions:
        put(sheet, row, 1, "No manual decisions were recorded.")
    _finish_table(sheet, header_row, max(header_row, row - 1), len(headers))
    row += 2
    put(sheet, row, 1, "Decision audit events").font = SECTION_FONT
    row += 1
    headers = ["Timestamp", "Actor", "Action", "Previous", "New", "Reason", "Record refs"]
    row = _write_header(sheet, row, headers)
    header_row = row - 1
    for event in audit:
        if event.action not in {
            "match_accepted",
            "match_rejected",
            "match_unmatched",
            "manual_match",
            "manual_match_superseded",
            "exception_updated",
            "note_added",
        }:
            continue
        values = [
            _stamp(event.created_at),
            event.actor,
            event.action.replace("_", " ").title(),
            _status_label(event.previous_status or ""),
            _status_label(event.new_status or ""),
            event.reason or "",
            ", ".join(str(item) for item in _json_load(event.record_refs_json, [])),
        ]
        for column, value in enumerate(values, start=1):
            put(sheet, row, column, value).border = BORDER
        row += 1
    _finish_table(sheet, header_row, max(header_row, row - 1), len(headers))


def _write_audit_sheet(workbook: Workbook, audit: Sequence[ReconAuditEvent], run: ReconRun) -> None:
    sheet = workbook.create_sheet("Audit History")
    row = _write_title(
        sheet,
        "Audit History",
        f"{run.client_name} · {run.period_label} · run {run.run_uuid}",
    )
    headers = [
        "Event ID",
        "Timestamp",
        "Actor",
        "Action",
        "Match ID",
        "Exception ID",
        "Previous status",
        "New status",
        "Reason",
        "Record references",
        "Evidence references",
    ]
    row = _write_header(sheet, row, headers)
    header_row = row - 1
    for event in audit:
        values = [
            event.id,
            _stamp(event.created_at, seconds=True),
            event.actor,
            event.action.replace("_", " ").title(),
            event.match_id or "",
            event.exception_id or "",
            _status_label(event.previous_status or ""),
            _status_label(event.new_status or ""),
            event.reason or "",
            ", ".join(str(item) for item in _json_load(event.record_refs_json, [])),
            ", ".join(str(item) for item in _json_load(event.evidence_refs_json, [])),
        ]
        for column, value in enumerate(values, start=1):
            put(sheet, row, column, value).border = BORDER
        row += 1
    if not audit:
        put(sheet, row, 1, "The audit trail is empty.")
    _finish_table(sheet, header_row, max(header_row, row - 1), len(headers))


def _write_sources_sheet(workbook: Workbook, matches: Sequence[ReconMatch], run: ReconRun) -> None:
    sheet = workbook.create_sheet("Source References")
    row = _write_title(
        sheet,
        "Source References",
        f"Every row below points back to the stored source document. Run {run.run_uuid[:8]}.",
    )
    headers = [
        "Match ID",
        "Side",
        "Row ID",
        "File ID",
        "File name",
        "Kind",
        "Page",
        "BBox",
        "Reference",
        "Party",
        "GSTIN",
        "Date",
        "Amount",
        "Currency",
    ]
    row = _write_header(sheet, row, headers)
    header_row = row - 1
    for match in matches:
        for side, key in (("A", "left_records_json"), ("B", "right_records_json")):
            for record in _json_load(getattr(match, key), []):
                values = [
                    match.id,
                    side,
                    *(
                        _source_rows([record])[0]
                        if _source_rows([record])
                        else [None] * 12
                    ),
                ]
                for column, value in enumerate(values, start=1):
                    cell = put(sheet, row, column, value)
                    cell.border = BORDER
                    if column == 13:
                        cell.number_format = MONEY_FORMAT
                row += 1
    if row == header_row + 1:
        put(sheet, row, 1, "No source records were stored for this run.")
    _finish_table(sheet, header_row, max(header_row, row - 1), len(headers))


def _pdf_safe(text: Any) -> str:
    value = str(text or "")
    replacements = {
        "₹": "Rs. ",
        "\u2013": "-",
        "\u2014": "-",
        "–": "-",
        "—": "-",
        "·": "|",
        "÷": "/",
        "→": "->",
    }
    for source, target in replacements.items():
        value = value.replace(source, target)
    value = value.encode("ascii", "replace").decode("ascii")
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _write_simple_pdf(path: Path, lines: Sequence[tuple[str, float, bool, bool]]) -> None:
    """Write a dependency-free, valid text PDF summary.

    Each line is ``(text, size, bold, rule)``.  This keeps the desktop build
    free of an extra PDF package while still producing a real, printable PDF.
    """

    pages: list[list[tuple[str, float, bool, bool, float]]] = []
    page: list[tuple[str, float, bool, bool, float]] = []
    y = 800.0
    margin = 46.0
    for text, size, bold, rule in lines:
        height = 10.0 if rule else max(12.0, float(size) + 4.0)
        if y - height < 48:
            pages.append(page)
            page = []
            y = 800.0
        page.append((text, float(size), bool(bold), bool(rule), y))
        y -= height
    if page:
        pages.append(page)
    if not pages:
        pages = [[("No content", 10.0, False, False, 800.0)]]

    objects: list[bytes] = []

    def add(payload: bytes) -> int:
        objects.append(payload)
        return len(objects)

    # 1 catalog, 2 pages, 3/4 fonts.  Page and content objects follow.
    catalog_id = add(b"")
    pages_id = add(b"")
    font_regular = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    page_ids: list[int] = []
    for page_lines in pages:
        commands: list[str] = []
        for text, size, bold, rule, line_y in page_lines:
            if rule:
                commands.append(
                    f"0.80 0.84 0.88 RG 46 {line_y:.2f} m 549 {line_y:.2f} l S"
                )
                continue
            font = "F2" if bold else "F1"
            commands.append(
                f"BT /{font} {size:.2f} Tf 46 {line_y:.2f} Td ({_pdf_safe(text)}) Tj ET"
            )
        stream = ("\n".join(commands)).encode("ascii", "replace")
        content_id = add(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
        page_id = add(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 {font_regular} 0 R /F2 {font_bold} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode()
        )
        page_ids.append(page_id)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"
    ).encode()

    buffer = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for number, payload in enumerate(objects, start=1):
        offsets.append(len(buffer))
        buffer.extend(f"{number} 0 obj\n".encode())
        buffer.extend(payload)
        buffer.extend(b"\nendobj\n")
    xref_offset = len(buffer)
    count = len(objects) + 1
    buffer.extend(f"xref\n0 {count}\n".encode())
    buffer.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        buffer.extend(f"{offset:010d} 00000 n \n".encode())
    buffer.extend(
        (
            f"trailer\n<< /Size {count} /Root {catalog_id} 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode()
    )
    path.write_bytes(bytes(buffer))


def _positive_source_id(value: Any) -> str:
    # These locators are persisted integer database IDs/page numbers, never
    # strings copied from an invoice or an original path.
    return str(value) if type(value) is int and value > 0 else ""


def _pdf_source_appendix(matches: Sequence[ReconMatch]) -> Iterable[str]:
    for match in matches:
        for side, field in (("A", "left_records_json"), ("B", "right_records_json")):
            records = _json_load(getattr(match, field), [])
            if not isinstance(records, list):
                continue
            for record in records:
                if not isinstance(record, Mapping):
                    continue
                file_id = _positive_source_id(record.get("file_id"))
                row_id = _positive_source_id(record.get("row_id"))
                page = _positive_source_id(record.get("source_page"))
                # Do not infer a path/reference from the parser's free-form
                # source, raw payload, invoice reference, or match summary.
                locations = [
                    f"{label} {value}"
                    for label, value in (("file ID", file_id), ("row ID", row_id), ("page", page))
                    if value
                ]
                # Include a bare, printable source filename when present.
                # A path-like or non-representable label is omitted, not
                # normalised into a different name. IDs still locate it.
                name = record.get("file_name")
                if not (
                    isinstance(name, str) and name not in {"", ".", ".."}
                    and name.isascii() and name.isprintable()
                    and not any(ch in name for ch in "/\\:")
                ):
                    name = ""
                position = f"Match {match.id} / Source {side}"
                if not (locations or name):
                    yield f"{position}  |  No portable source locator stored"
                    continue
                yield from wrap("  |  ".join([position, *locations]), width=64)
                if name:
                    for part in wrap(f"File: {name}", width=64, replace_whitespace=False):
                        yield f"  {part}"


def _write_pdf_summary(
    path: Path,
    run: ReconRun,
    counts: Mapping,
    totals: Mapping,
    checks: Sequence[Mapping],
    exceptions: Sequence[ReconException],
    generated: datetime,
    *,
    export_id: str,
    bundle_id: str,
    matches: Sequence[ReconMatch],
) -> None:
    lines: list[tuple[str, float, bool, bool]] = []

    def line(text: str, size: float = 10, bold: bool = False, rule: bool = False):
        lines.append((text, size, bold, rule))

    line("Reconciliation Executive Summary", 18, bold=True)
    line(f"{run.client_name}  |  {run.period_label}  |  {run.workflow_label}", 10)
    line(f"Run ID {run.run_uuid}   Generated {_stamp(generated)}", 8.5)
    line(f"Run timestamp {_stamp(run.created_at)}", 8.5)
    line(f"Export ID: {export_id}", 8.5)
    line(f"Bundle ID: {bundle_id}", 8.5)
    line("", 4, rule=True)
    def total_text(key: str) -> str:
        if totals.get("mixed_currencies"):
            return "Not combined (mixed currencies)"
        value = totals.get(key)
        if value is None:
            return "Not available"
        currency = next(iter(totals.get("by_currency") or {}), "")
        prefix = "" if currency in ("", "unknown") else currency + " "
        return f"{prefix}{float(value):,.2f}"

    line("Run position", 11, bold=True)
    metrics = [
        ("Records processed", int(totals.get("records_processed") or 0)),
        ("Matched records", int(totals.get("matched_records") or 0)),
        ("Unmatched records", int(totals.get("unmatched_records") or 0)),
        ("Requiring investigation", int(totals.get("proposed_records") or 0) + int(totals.get("reversal_records") or 0) + int(totals.get("duplicate_records") or 0)),
        ("Duplicate records", int(totals.get("duplicate_records") or 0)),
        ("Amount discrepancies", int(totals.get("amount_discrepancies") or 0)),
        ("Open exceptions", int(totals.get("open_exceptions") or 0)),
        ("Match rate", f"{float(totals.get('match_rate') or 0):.2f}%"),
        ("Unresolved exception value", total_text("unresolved_amount")),
        ("Debit total", total_text("debit_total")),
        ("Credit total", total_text("credit_total")),
        ("Completion", _status_label(run.completion_status)),
    ]
    metrics.extend(
        (
            label,
            f"Rs. {value:,.2f}" if isinstance(value, (int, float)) else str(value),
        )
        for label, value in _direction_summary(totals)
    )
    metrics.append(("Completion", _status_label(run.completion_status)))
    for label, value in metrics:
        line(f"{label:<30} {value}", 9.5)
    line("", 4, rule=True)
    line("Exceptions by category", 11, bold=True)
    category_counts: dict[str, int] = {}
    for exception in exceptions:
        category_counts[exception.category] = category_counts.get(exception.category, 0) + 1
    if category_counts:
        for category, count in sorted(category_counts.items(), key=lambda item: (-item[1], item[0])):
            line(f"{_exception_label(category):<38} {count}", 9.5)
    else:
        line("No exceptions recorded.", 9.5)
    line("", 4, rule=True)
    line("Checks and tolerances", 11, bold=True)
    for check in checks:
        line(
            f"{check.get('name', 'Check')}: {_status_label(str(check.get('status') or ''))} "
            f"(difference Rs. {float(check.get('difference') or 0):,.2f})",
            9.5,
        )
        explanation = str(check.get("explanation") or "")
        if explanation:
            line(f"  {explanation[:110]}", 8.5)
    if not checks:
        line("No balance check was applicable to this workflow.", 9.5)
    line("", 4, rule=True)
    line(
        "This summary reports persisted reconciliation evidence only. It does not conclude on ITC eligibility or alter source accounting records.",
        8,
    )
    line("", 4, rule=True)
    line("Source evidence appendix", 11, bold=True)
    line("Match, file and row IDs refer to stored workspace records, not spreadsheet row numbers.", 8)
    has_source_lines = False
    for entry in _pdf_source_appendix(matches):
        has_source_lines = True
        line(entry, 8)
    if not has_source_lines:
        line("No source records were stored for this run.", 8.5)
    _write_simple_pdf(path, lines)
