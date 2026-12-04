from __future__ import annotations

import base64
import hashlib
import inspect
import json
import stat
from threading import RLock
from pathlib import Path

from apps.engine import decisions
from apps.engine import safety
from apps.engine.currency import apply_override, currency_label
from apps.engine.db import (
    Client,
    DataPack,
    ExtractedRow,
    Period,
    StoredFile,
    get_session,
    utcnow,
)
from apps.engine.firm import get_firm
from apps.engine.kinds import KIND_LABELS
from apps.engine.periods import effective_tolerances
from apps.engine.library import init_library, resolve_storage_key
from apps.engine.outcomes import (
    FileOutcome, FileOutcomeResult,
    evaluate_file_outcome,
    has_incomplete_page_coverage,
    failed_file_outcome,
    image_review_outcome,
    persist_file_outcome,
)
from apps.engine.parse_budget import BudgetExceeded, ParseCancelled, parsing_budget
from apps.engine.pdf_passwords import get_file_password, redact_known_passwords
from apps.engine.preflight import PreflightReport, load_report, run_preflight, save_report
from apps.engine.settings import isolated_period_output_dir
from apps.engine.row_approvals import (
    apply_decisions, approval_version, bank_export_view, decisions_for, exportable_bank_row,
    is_inferred, row_key,
)
from apps.engine.pack.gstr_json import (
    build_gstr1_json,
    build_gstr3b_json,
    build_gstr_report,
)
from apps.engine.file_review import evaluate_file_review
from apps.engine.profiles import resolve_profile
from apps.engine.treatment import evaluate_treatment
from apps.engine.recon import reconcile
from apps.engine.parsers.bank.parser import attach_currency, parse_bank_statement
from apps.engine.parsers.gstr import GSTR_RETURN_KINDS, gst_return_identity_issue, parse_gstr_file
from apps.engine.parsers.sap import parse_sap_file
from apps.engine.parsers.tally import parse_tally_file
from apps.engine.parsers.vendor_statement import parse_vendor_statement_file
from apps.engine.parsers.zoho import parse_zoho_file
from apps.engine.validators.balance import check_balance

PURCHASE_COLS = [
    ("Supplier", "supplier_name"),
    ("Supplier GSTIN", "supplier_gstin"),
    ("Customer", "customer_name"),
    ("Invoice no", "invoice_number"),
    ("Date", "invoice_date"),
    ("Taxable", "taxable_value"),
    ("Discount", "discount"),
    ("CGST", "cgst"),
    ("SGST", "sgst"),
    ("IGST", "igst"),
    ("Tax", "tax"),
    ("Tax rate %", "tax_rate"),
    ("Invoice value", "invoice_value"),
    ("Currency", "currency"),
    ("HSN", "hsn"),
    ("Flags", "flags"),
    ("Source", "source"),
    ("Page", "source_page"),
]
SALES_COLS = [
    ("Party", "supplier_name"),
    ("Party GSTIN", "supplier_gstin"),
    ("Invoice no", "invoice_number"),
    ("Date", "invoice_date"),
    ("Taxable", "taxable_value"),
    ("Tax", "tax"),
    ("Invoice value", "invoice_value"),
    ("HSN", "hsn"),
    ("Flags", "flags"),
    ("Source", "source"),
    ("Page", "source_page"),
]
GSTR_INV_COLS = [
    ("GSTIN", "gstin"),
    ("Trade name", "trade_name"),
    ("Invoice no", "invoice_number"),
    ("Date", "invoice_date"),
    ("Value", "invoice_value"),
    ("Taxable", "taxable"),
    ("IGST", "igst"),
    ("CGST", "cgst"),
    ("SGST", "sgst"),
    ("Cess", "cess"),
    ("ITC", "itc_availability"),
    ("Type", "document_type"),
    ("Flags", "flags"),
    ("Source", "source"),
    ("Match", "match_status"),
    ("Books ref", "books_ref"),
]
GSTR_3B_COLS = [
    ("Section", "section"),
    ("Taxable", "taxable"),
    ("IGST", "igst"),
    ("CGST", "cgst"),
    ("SGST", "sgst"),
    ("Cess", "cess"),
    ("Source", "source"),
]
LINE_COLS = [
    ("Invoice no", "invoice_number"),
    ("Description", "description"),
    ("HSN", "hsn"),
    ("Qty", "qty"),
    ("Rate", "rate"),
    ("Gross", "gross"),
    ("Discount", "discount"),
    ("Taxable", "taxable"),
    ("CGST", "cgst"),
    ("SGST", "sgst"),
    ("IGST", "igst"),
    ("Tax", "tax"),
    ("Tax rate %", "tax_rate"),
    ("Amount", "amount"),
    ("Currency", "currency"),
    ("Flags", "flags"),
    ("Source", "source"),
    ("Page", "source_page"),
]
REVIEW_COLS = [
    ("File", "file"),
    ("Detected type", "kind_label"),
    ("Status", "status"),
    ("Reason", "reason"),
]
BOOKS_COLS = [
    ("Type", "voucher_type"),
    ("Number", "voucher_number"),
    ("Date", "date"),
    ("Party", "party_name"),
    ("GSTIN", "gstin"),
    ("Amount", "amount"),
    ("Invoice no", "invoice_number"),
    ("Invoice value", "invoice_value"),
    ("Flags", "flags"),
    ("Source", "source"),
    ("Page", "source_page"),
]
SAP_COLS = [
    ("Report", "report_type_label"),
    ("Company code", "company_code"),
    ("G/L account", "gl_account"),
    ("Account name", "account_name"),
    ("Document no", "document_number"),
    ("Document type", "document_type"),
    ("Posting date", "posting_date"),
    ("Document date", "document_date"),
    ("Entry date", "entry_date"),
    ("Baseline date", "baseline_date"),
    ("Due date", "due_date"),
    ("Clearing date", "clearing_date"),
    ("Clearing document", "clearing_document"),
    ("Posting key", "posting_key"),
    ("Party", "party_name"),
    ("Party code", "party_code"),
    ("Vendor no", "vendor_number"),
    ("Customer no", "customer_number"),
    ("GSTIN", "gstin"),
    ("Description", "description"),
    ("Reference", "reference"),
    ("Assignment", "assignment"),
    ("Invoice no", "invoice_number"),
    ("Invoice date", "invoice_date"),
    ("Debit", "debit"),
    ("Credit", "credit"),
    ("Balance", "balance"),
    ("Opening balance", "opening_balance"),
    ("Closing balance", "closing_balance"),
    ("Amount", "amount"),
    ("Current", "aging_current"),
    ("1-30", "aging_1_30"),
    ("31-60", "aging_31_60"),
    ("61-90", "aging_61_90"),
    ("91-120", "aging_91_120"),
    (">120", "aging_over_120"),
    ("Currency", "currency"),
    ("Fiscal year", "fiscal_year"),
    ("Period", "period"),
    ("Tax code", "tax_code"),
    ("Cost center", "cost_center"),
    ("Profit center", "profit_center"),
    ("Business area", "business_area"),
    ("Chart of accounts", "chart_of_accounts"),
    ("Controlling area", "controlling_area"),
    ("Special G/L indicator", "special_gl_indicator"),
    ("Debit/credit indicator", "debit_credit_indicator"),
    ("Flags", "flags"),
    ("Source", "source"),
    ("Page", "source_page"),
]


def file_kind(row: StoredFile) -> str:
    return row.override_kind or row.detected_kind


def write_bank_workbook(
    path: Path, files: list[dict], identity: dict | None = None
) -> Path:
    """Write ``Bank_Statement_Cleaned.xlsx``.

    The workbook writers live in ``apps.engine.pack`` and pull in openpyxl,
    which costs more than every other module the desktop shell needs. This
    forwards to the real writer on first use so importing ``pipeline`` stays
    cheap; the name still lives here because callers and tests patch it.
    """
    from apps.engine.pack.bank_xlsx import write_bank_workbook as write

    return write(path, files, identity=identity)


def _effective_currency(stored: StoredFile, detected: dict | None) -> dict:
    """Combine detected evidence with a stored manual override."""
    decision = dict(detected or {})
    if not decision:
        return {}
    override = (getattr(stored, "currency_override", None) or "").upper() or None
    if not override:
        return decision
    detected_code = (decision.get("currency_code") or "").upper() or None
    # A stale override must never relabel explicit, confirmed statement evidence.
    if (
        decision.get("currency_status") == "confirmed"
        and detected_code is not None
        and detected_code != override
    ):
        return decision
    if decision.get("currency_status") == "confirmed" and detected_code == override:
        return decision
    try:
        return apply_override(decision, override)
    except ValueError:
        return decision


def _persist_currency(stored: StoredFile, detected: dict | None) -> None:
    decision = detected or {}
    stored.currency_code = decision.get("currency_code")
    stored.currency_source = decision.get("currency_source")
    stored.currency_confidence = decision.get("currency_confidence")
    stored.currency_status = decision.get("currency_status")
    stored.currency_candidates_json = json.dumps(
        decision.get("currency_candidates") or []
    )


def _currency_summary(decision: dict | None) -> dict:
    data = decision or {}
    return {
        "currency_code": data.get("currency_code"),
        "currency_label": data.get("currency_label") or currency_label(data),
        "currency_status": data.get("currency_status"),
        "currency_source": data.get("currency_source"),
        "currency_confidence": data.get("currency_confidence"),
        "currency_symbol": data.get("currency_symbol"),
        "currency_minor_units": data.get("currency_minor_units"),
        "currency_ambiguous": bool(data.get("currency_ambiguous")),
    }


def _stored_currency(stored: StoredFile) -> dict:
    override = (getattr(stored, "currency_override", None) or "").upper() or None
    code = override or getattr(stored, "currency_code", None)
    status = "confirmed" if override else getattr(stored, "currency_status", None)
    source = "manual_override" if override else getattr(stored, "currency_source", None)
    confidence = 1.0 if override else getattr(stored, "currency_confidence", None)
    data = {
        "currency_code": code,
        "currency_status": status,
        "currency_source": source,
        "currency_confidence": confidence,
        "currency_ambiguous": status == "ambiguous",
    }
    data["currency_label"] = currency_label(data)
    return data


def _recon_bank_rows(bank_files: list[dict]) -> list[dict]:
    """Explicitly non-INR bank rows are excluded from GST bank hints.

    Rows with unknown currency stay in the reconciliation because older
    statements carry no currency metadata at all.
    """
    rows: list[dict] = []
    for item in bank_files:
        for row in item.get("rows") or []:
            if not exportable_bank_row(row):
                continue
            code = (row.get("currency_code") or "").upper()
            if code and code != "INR":
                continue
            rows.append(row)
    return rows


def pack_cover_identity(client, period) -> dict:
    """The firm, client and period every pack cover shows.

    The firm name is the only thing a writer cannot know from the data it is
    handed, so it is read here, once, and passed in with the workbook call.  A
    missing firm, client or period leaves that cover line out rather than
    breaking the pack.
    """
    firm = ""
    try:
        record = get_firm()
        firm = str((record or {}).get("name") or "").strip()
    except Exception:
        firm = ""
    return {
        "firm": firm,
        "client": str(getattr(client, "name", "") or "").strip(),
        "period": str(getattr(period, "label", "") or "").strip(),
    }


def parse_period_banks(period_id: int, job_id: int | None = None) -> dict | None:
    return parse_period(period_id, job_id)


# Process-local write coordination. Bounded striped locks avoid a permanent
# entry per opened period; independent periods usually proceed in parallel.
_PACK_LOCKS = tuple(RLock() for _ in range(64))


def _pack_lock(period_id: int):
    return _PACK_LOCKS[period_id % len(_PACK_LOCKS)]


def parse_period(period_id: int, job_id: int | None = None) -> dict | None:
    with _pack_lock(period_id):
        return _parse_period_locked(period_id, job_id)


def _parse_period_locked(period_id: int, job_id: int | None = None) -> dict | None:
    from apps.engine.classifier import is_raster_path
    from apps.engine.dump import JobCancelled, job_cancel_requested

    def cancelled():
        return job_cancel_requested(job_id)

    session = get_session()
    try:
        files = (
            session.query(StoredFile)
            .filter(StoredFile.period_id == period_id)
            .order_by(StoredFile.id.asc())
            .all()
        )
        _recover_password_unknowns(session, files, cancelled)
        period = session.get(Period, period_id)
        client = session.get(Client, period.client_id) if period else None
        pending_extracted: list[dict] = []
        if job_id is not None:
            from apps.engine.dump import job_cancel_requested

            if job_cancel_requested(job_id):
                raise JobCancelled()

        bank_files: list[dict] = []
        purchase_rows: list[dict] = []
        line_item_rows: list[dict] = []
        sales_rows: list[dict] = []
        books_rows: list[dict] = []
        sap_rows: list[dict] = []
        gstr_1: list[dict] = []
        gstr_2a: list[dict] = []
        gstr_2b: list[dict] = []
        gstr_3b: list[dict] = []

        for stored in files:
            if job_id is not None:
                from apps.engine.dump import job_cancel_requested

                if job_cancel_requested(job_id):
                    raise JobCancelled()
            kind = file_kind(stored)
            if not stored.storage_key:
                if stored.parse_reason_code == "source_missing":
                    continue  # Keep the original moved-file diagnosis from intake.
                persist_file_outcome(
                    stored,
                    failed_file_outcome(
                        "copy_failed",
                        stored.classify_reason or "The file could not be copied into the library.",
                    ),
                )
                session.commit()
                continue
            path = resolve_storage_key(stored.storage_key)
            if not path.exists():
                persist_file_outcome(
                    stored,
                    failed_file_outcome(
                        "source_missing", "The stored source file is missing."
                    ),
                )
                session.commit()
                continue
            if is_raster_path(path):
                from apps.engine.ocr import extract_image

                # Assess before dispatch, even if OCR could identify the kind.
                # No suspect values may reach row storage, reports or exports.
                try:
                    with parsing_budget(cancelled):
                        image_issue = image_review_outcome(extract_image(path).image_review_code)
                except ParseCancelled:
                    raise JobCancelled() from None
                except BudgetExceeded:
                    image_issue = FileOutcomeResult(FileOutcome.NEEDS_REVIEW, "parser_budget", "Document exceeded parsing limits.")
                except Exception as exc:
                    _log_parse_failure(stored, kind, exc)
                    image_issue = image_review_outcome("image_ocr_failed")
                if image_issue is not None:
                    persist_file_outcome(stored, image_issue)
                    session.commit()
                    continue
            if kind == "unknown":
                if stored.parse_reason_code in {"classification_failed", "parser_budget"}:
                    continue  # Keep the file and the actionable diagnosis until its type is set.
                persist_file_outcome(
                    stored,
                    evaluate_file_outcome(
                        kind=kind,
                        rows=[],
                        parser_metadata={},
                        classification_reason=stored.classify_reason,
                    ),
                )
                session.commit()
                continue
            try:
                with parsing_budget(cancelled):
                    rows, extra = _dispatch_stored(stored, path, kind)
            except ParseCancelled:
                raise JobCancelled() from None
            except BudgetExceeded:
                message = "Document exceeded parsing limits and was excluded. Try a smaller document."
                stored.classify_reason = message
                persist_file_outcome(stored, FileOutcomeResult(FileOutcome.NEEDS_REVIEW, "parser_budget", message))
                session.commit()
                continue
            except Exception as exc:
                _log_parse_failure(stored, kind, exc)
                message = _redact_secret(str(exc), stored.id)
                stored.classify_reason = f"could not parse: {_friendly_parse_error(message)[:180]}"
                persist_file_outcome(
                    stored,
                    failed_file_outcome("parser_error", _friendly_parse_error(message), kind=kind),
                )
                session.commit()
                continue
            if kind in GSTR_RETURN_KINDS and not extra.get("error"):
                issue = gst_return_identity_issue(
                    extra, client.gstin if client else None, period.label if period else ""
                )
                if issue is not None:
                    code, message = issue
                    stored.classify_reason = message
                    persist_file_outcome(
                        stored, FileOutcomeResult(FileOutcome.NEEDS_REVIEW, code, message)
                    )
                    # Do not leave rows accepted by an older parser available
                    # to the reconciliation screen if this pack cannot rebuild.
                    session.query(ExtractedRow).filter_by(
                        period_id=period_id, file_id=stored.id,
                    ).delete()
                    session.commit()
                    continue
                if str(stored.parse_reason_code or "").startswith("gstr_"):
                    stored.classify_reason = ""
            if has_incomplete_page_coverage(extra):
                persist_file_outcome(
                    stored,
                    evaluate_file_outcome(kind=kind, rows=[], parser_metadata=extra),
                )
                session.commit()
                continue
            if kind == "bank":
                detected = extra.get("currency") or {}
                _persist_currency(stored, detected)
                detected_code = (detected.get("currency_code") or "").upper() or None
                override = (getattr(stored, "currency_override", None) or "").upper() or None
                stale_override = bool(
                    override
                    and detected.get("currency_status") == "confirmed"
                    and detected_code
                    and detected_code != override
                )
                if stale_override:
                    # The statement itself now proves a different currency.
                    stored.currency_override = None
                    extra["currency_override_rejected"] = override
                effective = _effective_currency(stored, detected)
                if effective:
                    attach_currency(rows, effective)
                    extra["currency"] = effective
                    meta = extra.setdefault("meta", {})
                    meta["currency"] = effective
                    if stale_override:
                        flags = list((extra.get("check") or {}).get("flags") or [])
                        flags.append(f"currency_override_rejected:{override}")
                        if extra.get("check") is not None:
                            extra["check"]["flags"] = flags
            if rows or (kind == "invoice" and (extra.get("line_items") or [])):
                # A successful re-parse replaces a stale failure message so the
                # file list stops flagging files the engine now reads fine.
                reason = str(stored.classify_reason or "").lower()
                if reason.startswith("could not parse"):
                    stored.classify_reason = ""
            if kind == "invoice":
                items = extra.get("line_items") or []
                if extra.get("unreadable") or not rows or not items:
                    reason = stored.classify_reason or ""
                    if "password" not in reason.lower():
                        if extra.get("unreadable") or not items:
                            stored.classify_reason = (
                                "This looks like a bill but no line items could be read"
                            )
                        else:
                            stored.classify_reason = (
                                "This looks like a bill but no rows could be read"
                            )
                    rows = []
                    items = []
                else:
                    line_item_rows.extend(items)
                    for item in items:
                        pending_extracted.append(
                            {
                                "file_id": stored.id,
                                "period_id": period_id,
                                "kind": "invoice",
                                "payload_json": json.dumps(item),
                                "source_page": int(item.get("source_page") or 1),
                                "source_bbox": item.get("source_bbox"),
                                "validation_flags": json.dumps(item.get("flags") or []),
                                "extraction_confidence": _row_confidence(item),
                                "extraction_method": _row_method(item),
                            }
                        )
            if (
                not rows
                and kind
                in {
                    "bank",
                    "gstr_1",
                    "gstr_2a",
                    "gstr_2b",
                    "gstr_3b",
                    "tally",
                    "zoho",
                    "sap",
                    "vendor_statement",
                }
                and "password" not in (stored.classify_reason or "").lower()
            ):
                # A parser that explains itself is believed: "the statement says
                # no transactions were posted", "a deposit advice, not a
                # transaction statement". The generic sentence is only the
                # fallback, and it used to replace the real reason for every
                # kind except SAP.
                explained = str(extra.get("reason") or "").strip()
                stored.classify_reason = (
                    explained[:300]
                    if explained
                    else (
                        f"This looks like a {KIND_LABELS.get(kind, kind)} "
                        "but no rows could be read"
                    )
                )
            persist_file_outcome(
                stored,
                evaluate_file_outcome(
                    kind=kind,
                    rows=rows,
                    parser_metadata=extra,
                    classification_reason=stored.classify_reason,
                ),
            )
            for row in rows:
                pending_extracted.append(
                    {
                        "file_id": stored.id,
                        "period_id": period_id,
                        "kind": kind,
                        "payload_json": json.dumps(row),
                        "source_page": int(row.get("source_page") or 1),
                        "source_bbox": row.get("source_bbox"),
                        "validation_flags": json.dumps(row.get("flags") or row.get("validation_flags") or []),
                        "extraction_confidence": _row_confidence(row),
                        "extraction_method": _row_method(row),
                    }
                )
            if kind == "bank" and extra.get("check") is not None:
                bank_files.append(
                    {
                        "file_id": stored.id,
                        "rows": rows,
                        "check": extra["check"],
                        "meta": extra.get("meta") or {"filename": stored.original_name},
                        "currency": extra.get("currency") or {},
                    }
                )
            elif kind == "invoice":
                if rows:
                    purchase_rows.extend(rows)
            elif kind == "gstr_1":
                gstr_1.extend(rows)
            elif kind == "gstr_2a":
                gstr_2a.extend(rows)
            elif kind == "gstr_2b":
                gstr_2b.extend(rows)
            elif kind == "gstr_3b":
                gstr_3b.extend(rows)
            elif kind in {"tally", "zoho"}:
                books_rows.extend(rows)
                for row in rows:
                    register = _books_register(row, kind)
                    if register == "purchase":
                        purchase_rows.append(_as_register_row(row))
                    elif register == "sales":
                        sales_rows.append(_as_register_row(row))
            elif kind in {"sap", "vendor_statement"}:
                # A vendor statement is a ledger extract: its rows are real
                # financial rows, so they must count as usable material. They
                # were parsed and then dropped, which blocked the whole pack
                # with "no usable rows" and left nothing for reconciliation.
                sap_rows.extend(rows)
            session.commit()

        approvals = decisions_for(period_id)
        apply_decisions(period_id, bank_files, decisions=approvals)
        bank_files = bank_export_view(bank_files)

        period = session.get(Period, period_id)
        client = session.get(Client, period.client_id) if period else None
        pack_identity = pack_cover_identity(client, period)
        dest_dir: Path | None = None
        destination_error: str | None = None
        try:
            dest_dir = isolated_period_output_dir(period)
            safety.recover_interrupted_restore(dest_dir)
            dest_dir = isolated_period_output_dir(period, create=True)
        except (OSError, ValueError) as exc:
            destination_error = str(exc)

        # The gate runs before a single workbook is written. A blocking finding
        # stops the pack here: no workbook, no summary, and any pack already on
        # disk is left exactly as it was.
        report = run_preflight(
            files=files,
            bank_files=bank_files,
            purchase_rows=purchase_rows,
            sales_rows=sales_rows,
            gstr_1=gstr_1,
            gstr_2a=gstr_2a,
            gstr_2b=gstr_2b,
            gstr_3b=gstr_3b,
            books_rows=books_rows,
            line_item_rows=line_item_rows,
            sap_rows=sap_rows,
            review_rows=_review_rows(files),
            dest_dir=dest_dir,
            destination_error=destination_error,
        )
        save_report(period_id, report)
        if report.blocking:
            session.commit()
            if destination_error is not None:
                return _blocked_payload(period_id, dest_dir, report)
            return get_period_pack(period_id) or _blocked_payload(period_id, dest_dir, report)
        if dest_dir is None:  # pragma: no cover - the gate blocks this case
            raise OSError(destination_error or "The output folder is not available.")

        # A re-run overwrites this folder in place, so keep the version the CA
        # already had before a single Excel is touched.
        try:
            previous = safety.snapshot(dest_dir, reason="before-rewrite")
        except OSError as exc:
            raise RuntimeError(
                "Packing stopped before it started: this PC could not keep a copy of the "
                "current pack, so nothing in the folder was touched."
            ) from exc

        try:
            outputs: list[dict] = []
            # openpyxl lives behind these writers and costs about a second of
            # import time. They are imported the first time a month is packed,
            # never on the path to the first paint.
            from apps.engine.pack.file_review_xlsx import write_file_review_workbook
            from apps.engine.pack.gstr_xlsx import (
                write_gstr_1,
                write_gstr_2b,
                write_gstr_3b,
            )
            from apps.engine.pack.preflight_xlsx import write_preflight_report
            from apps.engine.pack.recon_xlsx import write_master_grid
            from apps.engine.pack.table_xlsx import (
                write_purchase_workbook,
                write_table,
            )
            from apps.engine.pack.treatment_xlsx import write_treatment_workbook

            recon_result = None
            if gstr_2b and purchase_rows:
                bank_txns = _recon_bank_rows(bank_files)
                tolerance_days, tolerance_amount = effective_tolerances(period_id)
                recon_result = reconcile(
                    purchase_rows,
                    gstr_2b,
                    bank_txns,
                    date_tolerance_days=tolerance_days,
                    amount_tolerance=tolerance_amount,
                )
                _apply_gstr_2b_matches(gstr_2b, recon_result)
                # Decisions are remembered per row so a re-run of the month keeps
                # them. Only remember new keys; never delete the saved rows below.
                fresh = decisions.remember(
                    session, period_id, decisions.row_keys(recon_result["rows"])
                )
                session.flush()
                saved = decisions.load(session, period_id)
                recon_result["decisions"] = decisions.apply(
                    recon_result["rows"], saved, fresh
                )

            if bank_files:
                dest = dest_dir / "Bank_Statement_Cleaned.xlsx"
                write_bank_workbook(dest, bank_files, identity=pack_identity)
                all_match = all(item["check"].get("status") == "match" for item in bank_files)
                if any(item["check"].get("status") == "mismatch" for item in bank_files):
                    bank_pack_status = "mismatch"
                elif any(item["check"].get("status") == "unverified" for item in bank_files):
                    bank_pack_status = "unverified"
                else:
                    bank_pack_status = "match" if all_match else "mismatch"
                outputs.append(
                    {
                        "key": "bank",
                        "label": "Bank_Statement_Cleaned.xlsx",
                        "path": str(dest),
                        "rows": sum(item["check"]["row_count"] for item in bank_files),
                        "status": bank_pack_status,
                        "files": [
                            {
                                "filename": item["meta"]["filename"],
                                "row_count": item["check"]["row_count"],
                                "status": item["check"]["status"],
                                "opening_balance": item["check"].get("opening_balance"),
                                "stated_closing": item["check"].get("stated_closing"),
                                "computed_closing": item["check"].get("computed_closing"),
                                "input_type": item["meta"].get("input_type"),
                                "parse_strategy": item["meta"].get("parse_strategy"),
                                "duplicate_count": item["meta"].get("duplicate_count") or 0,
                                "inferred_count": item["meta"].get("inferred_count") or 0,
                                "withheld_row_count": item["withheld_row_count"],
                                **_currency_summary(item.get("currency")),
                            }
                            for item in bank_files
                        ],
                    }
                )

            if purchase_rows and line_item_rows:
                dest = dest_dir / "Purchase_Register_Extracted.xlsx"
                write_purchase_workbook(
                    dest, purchase_rows, line_item_rows, PURCHASE_COLS, LINE_COLS,
                    identity=pack_identity,
                )
                outputs.append(_simple_out("purchase", dest.name, dest, len(purchase_rows)))
            elif purchase_rows:
                dest = dest_dir / "Purchase_Register_Extracted.xlsx"
                write_table(
                    dest, "Purchase register", purchase_rows, PURCHASE_COLS,
                    identity=pack_identity,
                )
                outputs.append(_simple_out("purchase", dest.name, dest, len(purchase_rows)))

            review_rows = _review_rows(files)
            if review_rows:
                dest = dest_dir / "Needs_Review.xlsx"
                write_table(
                    dest, "Needs review", review_rows, REVIEW_COLS,
                    identity=pack_identity,
                )
                outputs.append(_simple_out("needs_review", dest.name, dest, len(review_rows)))

            if sales_rows:
                dest = dest_dir / "Sales_Register_Extracted.xlsx"
                write_table(
                    dest, "Sales register", sales_rows, SALES_COLS,
                    identity=pack_identity,
                )
                outputs.append(_simple_out("sales", dest.name, dest, len(sales_rows)))

            gstr_meta = {
                "gstin": client.gstin if client else None,
                "period": period.label if period else None,
                "firm": pack_identity.get("firm") or "",
                "client": pack_identity.get("client") or "",
            }
            if gstr_2b:
                dest = dest_dir / "GSTR_2B_Formatted.xlsx"
                write_gstr_2b(dest, gstr_2b, gstr_meta, identity=pack_identity)
                outputs.append(_simple_out("gstr_2b", dest.name, dest, len(gstr_2b)))

            if gstr_2a:
                # 2A is the portal's provisional list: it changes until the
                # supplier files. It gets its own workbook, named 2A, so a CA
                # never reads a provisional figure as a settled 2B one.
                dest = dest_dir / "GSTR_2A_Provisional.xlsx"
                write_gstr_2b(
                    dest,
                    gstr_2a,
                    gstr_meta,
                    identity=pack_identity,
                    title="GSTR-2A pack (provisional)",
                    note=(
                        "GSTR-2A is provisional: a supplier can still change or "
                        "withdraw these lines. Reconcile against GSTR-2B once it "
                        "is available."
                    ),
                )
                outputs.append(_simple_out("gstr_2a", dest.name, dest, len(gstr_2a)))

            if gstr_1:
                dest = dest_dir / "GSTR_1_Formatted.xlsx"
                write_gstr_1(dest, gstr_1, gstr_meta, identity=pack_identity)
                outputs.append(_simple_out("gstr_1", dest.name, dest, len(gstr_1)))

            if gstr_3b:
                dest = dest_dir / "GSTR_3B_Formatted.xlsx"
                write_gstr_3b(dest, gstr_3b, gstr_meta, identity=pack_identity)
                outputs.append(_simple_out("gstr_3b", dest.name, dest, len(gstr_3b)))

            try:
                gstr_json_summary = _write_gstr_upload_files(dest_dir, outputs, sales_rows, gstr_meta)
            except Exception:
                # The Excels are the primary product; never lose the pack over the upload files.
                gstr_json_summary = {
                    "status": "skipped",
                    "reason": "The GSTR upload files could not be prepared for this pack.",
                }

            if books_rows:
                dest = dest_dir / "Books_Register_Extracted.xlsx"
                write_table(
                    dest, "Books", books_rows, BOOKS_COLS,
                    identity=pack_identity,
                )
                outputs.append(_simple_out("books", dest.name, dest, len(books_rows)))

            if sap_rows:
                dest = dest_dir / "SAP_Reports_Extracted.xlsx"
                write_table(
                    dest, "SAP reports", sap_rows, SAP_COLS,
                    identity=pack_identity,
                )
                outputs.append(_simple_out("sap", dest.name, dest, len(sap_rows)))

            if recon_result is not None:
                dest = dest_dir / "Master_Reconciliation_Grid.xlsx"
                write_master_grid(dest, recon_result, identity=pack_identity)
                outputs.append(
                    _simple_out("master", dest.name, dest, len(recon_result.get("rows") or []))
                )

            dest = dest_dir / "Preflight_Report.xlsx"
            write_preflight_report(dest, report, identity=pack_identity)
            outputs.append(_simple_out("preflight", dest.name, dest, len(report.issues)))

            # The preflight report is a finding list, so its rows never inflate the
            # data row count the pack reports.
            total_rows = sum(item["rows"] for item in outputs if item["key"] != "preflight")
            bank_status = next((item["status"] for item in outputs if item["key"] == "bank"), None)

            treatment = None
            file_review = None
            if client is not None and outputs:
                resolved = resolve_profile(client)
                if resolved.get("is_set"):
                    bank_rows_all: list[dict] = []
                    for item in bank_files:
                        bank_rows_all.extend(item.get("rows") or [])
                    treatment = evaluate_treatment(
                        profile=resolved,
                        bank_rows=bank_rows_all,
                        purchase_rows=purchase_rows,
                        sales_rows=sales_rows,
                        books_rows=books_rows,
                        line_item_rows=line_item_rows,
                        gstr_1_rows=gstr_1,
                    )
                    dest = dest_dir / "Treatment_Review.xlsx"
                    write_treatment_workbook(dest, treatment, identity=pack_identity)
                    outputs.append(
                        _simple_out("treatment", dest.name, dest, len(treatment["flags"]))
                    )

                    file_review = evaluate_file_review(
                        profile=resolved,
                        files=files,
                        bank_rows=bank_rows_all,
                        purchase_rows=purchase_rows,
                        sales_rows=sales_rows,
                        books_rows=books_rows,
                        gstr_1_rows=gstr_1,
                        gstr_2b_rows=gstr_2b,
                        gstr_3b_rows=gstr_3b,
                        recon_rows=(recon_result or {}).get("rows") if recon_result else None,
                        treatment_flags=treatment["flags"],
                    )
                    dest = dest_dir / "File_Review.xlsx"
                    write_file_review_workbook(dest, file_review, identity=pack_identity)
                    outputs.append(
                        _simple_out("file_review", dest.name, dest, len(file_review["checks"]))
                    )

            generated = utcnow()
            summary = {
                "period_id": period_id,
                "client_id": period.client_id,
                "generation": _generation(generated),
                "bank_approval_version": approval_version(approvals),
                "outputs": outputs,
                "total_rows": total_rows,
                "folder": str(dest_dir),
                "preflight": report.to_dict(),
            }
            summary["gstr_json"] = gstr_json_summary
            if recon_result is not None:
                summary["recon"] = {
                    "counts": recon_result.get("counts") or {},
                    "totals": recon_result.get("totals") or {},
                    "tolerances": {
                        "days": tolerance_days,
                        "amount": tolerance_amount,
                    },
                    "rows": recon_result.get("rows") or [],
                    "decisions": recon_result.get("decisions") or {},
                }
            elif gstr_2b or purchase_rows:
                summary["recon_missing"] = "no_purchase_rows" if gstr_2b else "no_gstr_2b"
            if gstr_2a and not gstr_2b:
                # Say out loud why the portal side is missing even though a
                # portal file was imported.
                summary["portal_provisional_only"] = len(gstr_2a)
            if treatment is not None:
                summary["treatment"] = treatment
            if file_review is not None:
                summary["file_review"] = file_review
            (dest_dir / "pack_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

            session.query(ExtractedRow).filter(ExtractedRow.period_id == period_id).delete()
            for spec in pending_extracted:
                session.add(ExtractedRow(**spec))

            session.query(DataPack).filter(DataPack.period_id == period_id).delete()
            if not outputs:
                session.commit()
                return None

            pack = DataPack(
                period_id=period_id,
                job_id=job_id,
                bank_xlsx_key=str(dest_dir / "pack_summary.json"),
                balance_status=bank_status,
                row_count=total_rows,
                created_at=generated,
            )
            session.add(pack)
            session.commit()
            session.refresh(pack)
            return _attach_preflight(
                pack_dict(pack, dest_dir / "pack_summary.json", summary), summary, report
            )
        except Exception as exc:
            session.rollback()
            raise RuntimeError(_recover_pack_folder(previous, dest_dir)) from exc

    finally:
        session.close()


def _row_confidence(row: dict) -> float | None:
    """Row-level extraction confidence, if the parser recorded one."""
    value = row.get("extraction_confidence")
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _row_method(row: dict) -> str | None:
    """Which extraction path produced this row (text layer vs OCR)."""
    value = row.get("extraction_method")
    if value is None:
        return None
    return str(value)[:40]


def _books_register(row: dict, kind: str) -> str | None:
    register = str(row.get("register") or "").strip().lower()
    if register in {"purchase", "purchases", "bill", "bills"}:
        return "purchase"
    if register in {"sales", "sale", "invoice", "invoices"}:
        return "sales"
    voucher = str(row.get("voucher_type") or "").strip().lower()
    if "purchase" in voucher or voucher in {"bill", "bills"}:
        return "purchase"
    if "sale" in voucher:
        return "sales"
    # Zoho Books invoice exports have no Tally voucher_type; treat as sales.
    if kind == "zoho":
        return "sales"
    return None


def _as_register_row(row: dict) -> dict:
    mapped = dict(row)
    if not mapped.get("supplier_name"):
        mapped["supplier_name"] = mapped.get("party_name")
    if not mapped.get("supplier_gstin"):
        mapped["supplier_gstin"] = mapped.get("gstin") or mapped.get("party_gstin")
    if not mapped.get("invoice_number"):
        mapped["invoice_number"] = mapped.get("voucher_number")
    if not mapped.get("invoice_date"):
        mapped["invoice_date"] = mapped.get("date")
    if mapped.get("invoice_value") is None:
        mapped["invoice_value"] = mapped.get("amount")
    if mapped.get("taxable_value") is None and mapped.get("taxable") is not None:
        mapped["taxable_value"] = mapped.get("taxable")
    return mapped


def _review_status(stored: StoredFile) -> str | None:
    image_issue = image_review_outcome(getattr(stored, "parse_reason_code", None))
    if image_issue is not None:
        return "low-quality image" if image_issue.reason_code == "low_quality_image" else "image needs review"
    if str(stored.parse_reason_code or "").startswith("gstr_"):
        return "GST return excluded"
    if stored.parse_reason_code == "parser_budget":
        return "document limit exceeded"
    kind = file_kind(stored)
    reason = (stored.classify_reason or "").lower()
    if "password" in reason:
        return "password"
    if kind == "unknown" and not stored.override_kind:
        return "unknown"
    if "unreadable" in reason or "no line items" in reason:
        return "unreadable"
    # "no rows extracted" is the wording stored by older builds; keep matching it
    # so an existing library still shows its review rows.
    if (
        reason.startswith("could not parse")
        or "no rows extracted" in reason
        or "no rows could be read" in reason
    ):
        return "no rows"
    if kind == "sap" and getattr(stored, "parse_reason_code", None) == "no_rows":
        return "no rows"
    return None


def _review_rows(files: list[StoredFile]) -> list[dict]:
    rows: list[dict] = []
    for stored in files:
        status = _review_status(stored)
        if not status:
            continue
        kind = file_kind(stored)
        rows.append(
            {
                "file": stored.original_name,
                "kind_label": KIND_LABELS.get(kind, kind),
                "status": status,
                "reason": (
                    stored.parse_reason_message
                    if image_review_outcome(getattr(stored, "parse_reason_code", None)) is not None
                    else stored.classify_reason
                ) or "",
            }
        )
    return rows


def _simple_out(key: str, label: str, dest: Path, rows: int) -> dict:
    return {
        "key": key,
        "label": label,
        "path": str(dest),
        "rows": rows,
        "status": "ready",
        "files": [],
    }


def _write_gstr_upload_files(
    dest_dir: Path,
    outputs: list[dict],
    sales_rows: list[dict],
    meta: dict,
) -> dict:
    """Write GSTR-1 / GSTR-3B upload JSON when the data supports it.

    A file is only written when its root fields can be filled and at least one row
    can be filed without guessing. Anything left out is listed, with a reason, in
    ``GSTR_Upload_Cannot_Include.xlsx`` and in the pack summary.
    """
    from apps.engine.pack.gstr_xlsx import write_cannot_include

    if not sales_rows:
        return {
            "status": "skipped",
            "reason": "No outward supply rows (sales register) in this pack, so no GSTR upload file was written.",
        }

    report = build_gstr_report(sales_rows, meta)
    counts = report.get("counts") or {}
    block: dict = {
        "gstin": report.get("gstin"),
        "fp": report.get("fp"),
        "counts": counts,
        "notes": report.get("notes") or [],
        "files": {},
        "derived": report.get("derived") or [],
        "excluded": report.get("excluded") or [],
    }
    rows_in_file = int(counts.get("included") or 0)
    for key, filename, builder in (
        ("gstr_1_json", "GSTR_1_Upload.json", build_gstr1_json),
        ("gstr_3b_json", "GSTR_3B_Upload.json", build_gstr3b_json),
    ):
        try:
            payload = builder(sales_rows, meta)
        except ValueError as exc:
            block["files"][key] = {"status": "skipped", "reason": str(exc)}
            continue
        dest = Path(dest_dir) / filename
        dest.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        outputs.append(_simple_out(key, dest.name, dest, rows_in_file))
        block["files"][key] = {
            "status": "written",
            "file": dest.name,
            "rows": rows_in_file,
        }

    excluded = report.get("excluded") or []
    if excluded:
        dest = Path(dest_dir) / "GSTR_Upload_Cannot_Include.xlsx"
        write_cannot_include(dest, excluded, meta)
        outputs.append(_simple_out("gstr_cannot_include", dest.name, dest, len(excluded)))
        block["files"]["cannot_include"] = {
            "status": "written",
            "file": dest.name,
            "rows": len(excluded),
        }
    return block


def _redact_secret(text: str, file_id: int) -> str:
    password = get_file_password(file_id)
    cleaned = redact_known_passwords((text or "").strip())
    if password and password in cleaned:
        cleaned = cleaned.replace(password, "********")
    if "traceback (most recent call last)" in cleaned.lower():
        return "Could not parse this file."
    return cleaned.splitlines()[0] if cleaned else "Could not parse this file."


def _log_parse_failure(stored, kind: str, exc: BaseException) -> None:
    """Log code location and error type, never document-derived exception text."""
    try:
        from apps.engine.library import get_library_path

        log_path = get_library_path() / "parse-diagnostics.log"
        try:
            if log_path.exists() and log_path.stat().st_size > 400_000:
                with log_path.open("rb") as handle:
                    handle.seek(-100_000, 2)
                    tail = handle.read(100_000)
                # Drop the first partial line from the truncated tail.
                log_path.write_bytes(tail.partition(b"\n")[2])
        except OSError:
            pass

        frames = []
        frame = exc.__traceback__
        while frame is not None:
            code = frame.tb_frame.f_code
            # No source lines, absolute paths, exception arguments or locals.
            frames.append(f"{Path(code.co_filename).name}:{frame.tb_lineno}:{code.co_name}")
            frame = frame.tb_next
        entry = (
            f"[{utcnow().isoformat()}] parse diagnostic: file={int(stored.id)} "
            f"kind={kind if kind in _DIAGNOSTIC_KINDS else 'unknown'} "
            f"error={type(exc).__name__} frames={' > '.join(frames[-12:])}\n"
        )
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(entry)
    except Exception:
        pass  # never let logging break processing


_DIAGNOSTIC_KINDS = frozenset({
    "bank", "invoice", "gstr_1", "gstr_2a", "gstr_2b", "gstr_3b", "tally", "zoho",
    "sap", "vendor_statement", "unknown",
})


_INTERNAL_ERROR_MARKERS = (
    "has no attribute",
    "object is not",
    "object at 0x",
    "traceback (most recent call last)",
)


def _friendly_parse_error(message: str) -> str:
    cleaned = (message or "").strip()
    lowered = cleaned.lower()
    if any(marker in lowered for marker in _INTERNAL_ERROR_MARKERS):
        return "an internal error happened while reading this file"
    return cleaned.splitlines()[0] if cleaned else "Could not parse this file."


def _dispatch_stored(stored: StoredFile, path: Path, kind: str) -> tuple[list[dict], dict]:
    client_id = None
    if stored.period_id:
        session = get_session()
        try:
            period = session.get(Period, int(stored.period_id))
            client_id = period.client_id if period else None
        finally:
            session.close()
    password = get_file_password(stored.id)
    if password:
        try:
            from apps.engine.pdf_extract import using_password
        except Exception:
            using_password = None
        if using_password is not None:
            with using_password(password):
                return _dispatch(path, kind, stored.original_name, client_id)
    return _dispatch(path, kind, stored.original_name, client_id)


def _recover_password_unknowns(session, files: list[StoredFile], cancelled=None) -> None:
    """Re-classify password-protected files once a password has been set.

    An encrypted PDF used to classify as ``unknown`` and then be skipped
    forever: setting a password did not change the detected kind, so Retry
    never parsed the file even with the correct password.  When a password
    exists and the stored reason still says the content was
    password-protected, classify the stored copy again under the password.
    """
    from apps.engine.classifier import classify_path
    from apps.engine.pdf_extract import using_password

    for stored in files:
        if file_kind(stored) != "unknown" or not get_file_password(stored.id):
            continue
        reason = (stored.classify_reason or "").lower()
        if "password" not in reason and "encrypted" not in reason:
            continue
        if not stored.storage_key:
            continue
        path = resolve_storage_key(stored.storage_key)
        if not path.exists():
            continue
        try:
            with using_password(get_file_password(stored.id)), parsing_budget(cancelled):
                result = classify_path(path)
        except ParseCancelled:
            from apps.engine.dump import JobCancelled
            raise JobCancelled() from None
        except BudgetExceeded:
            message = "The document exceeded parsing limits after unlocking."
            persist_file_outcome(stored, FileOutcomeResult(FileOutcome.NEEDS_REVIEW, "parser_budget", message))
            session.commit()
            continue
        if result.kind != "unknown":
            stored.detected_kind = result.kind
            stored.confidence = result.confidence
            stored.classify_reason = result.reason
            session.commit()


def get_source_crop(file_id: int, page: int, bbox: str | None) -> dict:
    """Resolve StoredFile storage_key and crop a PNG via pdf_render."""
    try:
        from apps.engine import pdf_render
        from apps.engine.classifier import is_raster_path
    except Exception:
        return {"ok": False, "error": "Crop is not ready."}

    session = get_session()
    try:
        stored = session.get(StoredFile, int(file_id))
        if stored is None:
            return {"ok": False, "error": "File was not found."}
        if not stored.storage_key:
            return {"ok": False, "error": "The source file is missing."}
        path = resolve_storage_key(stored.storage_key)
        if not path.exists():
            return {"ok": False, "error": "The source file is missing."}
    finally:
        session.close()

    password = get_file_password(int(file_id))
    region = bbox.strip() if isinstance(bbox, str) else (bbox or "")
    dest = _crop_cache_path(int(file_id), int(page), region or None)
    try:
        if is_raster_path(path):
            raw = _call_image_render(pdf_render, path, dest, region)
        else:
            raw = _call_pdf_render(pdf_render, path, dest, int(page), region, password)
    except Exception as exc:
        message = str(exc).strip()
        if message == "Crop is not ready.":
            return {"ok": False, "error": "Crop is not ready."}
        return {"ok": False, "error": _redact_secret(message, int(file_id))[:300] or "Could not crop this page."}
    return _normalize_crop_result(raw, dest, int(file_id))


def _crop_cache_path(file_id: int, page: int, bbox: str | None) -> Path:
    digest = hashlib.sha1(f"{file_id}:{page}:{bbox or ''}".encode("utf-8")).hexdigest()[:16]
    folder = init_library() / "cache" / "crops"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{file_id}_p{page}_{digest}.png"


def _data_url(png: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


def _normalize_crop_result(raw, dest: Path, file_id: int) -> dict:
    if isinstance(raw, dict) and ("ok" in raw or "path" in raw or "data_url" in raw):
        if raw.get("ok") is False:
            error = _redact_secret(str(raw.get("error") or "Could not crop this page."), file_id)
            return {"ok": False, "error": error[:300]}
        result = {"ok": True}
        if raw.get("path"):
            result["path"] = str(raw["path"])
        if raw.get("data_url"):
            result["data_url"] = raw["data_url"]
        if "path" not in result and dest.is_file():
            result["path"] = str(dest)
        if "data_url" not in result:
            source = Path(result["path"]) if result.get("path") else dest
            if source.is_file():
                result["data_url"] = _data_url(source.read_bytes())
        return result if result.get("path") or result.get("data_url") else {
            "ok": False,
            "error": "Could not crop this page.",
        }
    if isinstance(raw, (bytes, bytearray)):
        dest.write_bytes(raw)
        return {"ok": True, "path": str(dest), "data_url": _data_url(bytes(raw))}
    if isinstance(raw, Path) or (isinstance(raw, str) and raw):
        source = Path(raw)
        if source.is_file():
            return {"ok": True, "path": str(source), "data_url": _data_url(source.read_bytes())}
    if dest.is_file():
        return {"ok": True, "path": str(dest), "data_url": _data_url(dest.read_bytes())}
    return {"ok": False, "error": "Could not crop this page."}


def _call_image_render(pdf_render, path: Path, dest: Path, bbox: str | None):
    bytes_fn = getattr(pdf_render, "crop_image_png_bytes", None)
    path_fn = getattr(pdf_render, "crop_image_png", None)
    if bytes_fn is None and path_fn is None:
        raise RuntimeError("Crop is not ready.")
    region = bbox or ""
    last_type_error: TypeError | None = None
    if bytes_fn is not None:
        try:
            return bytes_fn(path, region)
        except TypeError as exc:
            last_type_error = exc
            try:
                return _invoke_render(bytes_fn, path=path, bbox=region)
            except TypeError as inner:
                last_type_error = inner
    if path_fn is not None:
        try:
            return path_fn(path, region, dest)
        except TypeError as exc:
            last_type_error = exc
            try:
                return _invoke_render(path_fn, path=path, dest=dest, bbox=region)
            except TypeError as inner:
                last_type_error = inner
    if last_type_error is not None:
        raise last_type_error
    raise RuntimeError("Crop is not ready.")


def _call_pdf_render(pdf_render, path: Path, dest: Path, page: int, bbox: str | None, password: str | None):
    bytes_fn = getattr(pdf_render, "crop_png_bytes", None)
    path_fn = getattr(pdf_render, "crop_png", None)
    if bytes_fn is None and path_fn is None:
        raise RuntimeError("Crop is not ready.")
    region = bbox or ""
    last_type_error: TypeError | None = None
    if bytes_fn is not None:
        try:
            return bytes_fn(path, page, region, password=password)
        except TypeError as exc:
            last_type_error = exc
            try:
                return _invoke_render(bytes_fn, path=path, page=page, bbox=region, password=password)
            except TypeError as inner:
                last_type_error = inner
    if path_fn is not None:
        try:
            return path_fn(path, page, region, dest, password=password)
        except TypeError as exc:
            last_type_error = exc
            try:
                return _invoke_render(
                    path_fn, path=path, dest=dest, page=page, bbox=region, password=password
                )
            except TypeError as inner:
                last_type_error = inner
    if last_type_error is not None:
        raise last_type_error
    raise RuntimeError("Crop is not ready.")


def _invoke_render(fn, **values):
    aliases = {
        "path": ("path", "pdf", "pdf_path", "source", "file_path"),
        "dest": ("dest", "out", "output", "dest_path", "output_path"),
        "page": ("page", "page_number", "pageno"),
        "bbox": ("bbox", "box", "rect", "region"),
        "password": ("password", "pwd", "user_password"),
    }
    try:
        sig = inspect.signature(fn)
    except (TypeError, ValueError):
        sig = None
    if sig is not None:
        names = [name for name in sig.parameters if name not in {"self", "cls"}]
        accepts_kwargs = any(
            param.kind == inspect.Parameter.VAR_KEYWORD for param in sig.parameters.values()
        )
        kwargs = {}
        for key, value in values.items():
            for alias in aliases.get(key, (key,)):
                if alias in sig.parameters:
                    kwargs[alias] = value
                    break
            else:
                if accepts_kwargs and key in values:
                    kwargs[key] = value
        if kwargs:
            return fn(**kwargs)
        args = []
        leftover = dict(values)
        for name in names:
            matched = None
            for key, options in aliases.items():
                if name in options and key in leftover:
                    matched = leftover.pop(key)
                    break
            if matched is None and leftover:
                matched = leftover.pop(next(iter(leftover)))
            if matched is not None:
                args.append(matched)
        return fn(*args)
    if "dest" in values:
        return fn(values["path"], values["dest"], values["page"], values.get("bbox"), values.get("password"))
    return fn(values["path"], values["page"], values.get("bbox"), values.get("password"))


def _dispatch(path: Path, kind: str, filename: str, client_id: int | None = None) -> tuple[list[dict], dict]:
    # The invoice parser reaches the OCR stack, which imports numpy and Pillow.
    # It is imported here so neither is loaded until an invoice is actually read.
    from apps.engine.parsers.invoice import parse_invoice_file

    if kind == "bank":
        parsed = parse_bank_statement(path, filename)
        check = check_balance(
            parsed["rows"], parsed.get("opening_balance"), parsed.get("stated_closing")
        )
        dropped = int(parsed.get("dropped_count") or 0)
        duplicates = int(parsed.get("duplicate_count") or 0)
        inferred = int(parsed.get("inferred_count") or 0)
        if dropped:
            flags = list(check.get("flags") or [])
            flags.append(f"dropped_lines:{dropped}")
            check["flags"] = flags
        if duplicates:
            flags = list(check.get("flags") or [])
            flags.append(f"duplicate_source_rows:{duplicates}")
            check["flags"] = flags
        check["candidate_count"] = parsed.get("candidate_count")
        check["dropped_count"] = dropped
        check["duplicate_count"] = duplicates
        check["inferred_count"] = inferred
        check["input_type"] = parsed.get("input_type")
        meta = {
            "filename": filename,
            "profile_label": parsed.get("profile_label"),
            "engine": parsed.get("engine"),
            "pdf_type": parsed.get("pdf_type"),
            "input_type": parsed.get("input_type"),
            "parse_strategy": parsed.get("parse_strategy"),
            "page_count": parsed.get("page_count"),
            "account_number": parsed.get("account_number"),
            "ifsc": parsed.get("ifsc"),
            "candidate_count": parsed.get("candidate_count"),
            "dropped_count": dropped,
            "duplicate_count": duplicates,
            "inferred_count": inferred,
        }
        return parsed["rows"], {
            "check": check,
            "meta": meta,
            "currency": parsed.get("currency") or {},
            "error": parsed.get("error"),
            # A statement can be valid and hold no transactions; the outcome
            # evaluator needs that positive evidence to say "processed" with a
            # plain warning instead of sending it to review.
            "valid_empty": parsed.get("valid_empty"),
            "reason": parsed.get("reason"),
            "warnings": parsed.get("warnings") or [],
        }
    if kind == "invoice":
        parsed = parse_invoice_file(path, filename)
        return parsed["rows"], parsed
    if kind in {"gstr_1", "gstr_2a", "gstr_2b", "gstr_3b"}:
        parsed = parse_gstr_file(path, kind, filename)
        return parsed["rows"], parsed
    if kind == "tally":
        parsed = parse_tally_file(path, filename)
        return parsed["rows"], parsed
    if kind == "zoho":
        parsed = parse_zoho_file(path, filename)
        return parsed["rows"], parsed
    if kind == "sap":
        parsed = parse_sap_file(path, filename)
        return parsed["rows"], parsed
    if kind == "vendor_statement":
        parsed = parse_vendor_statement_file(path, filename)
        return parsed["rows"], parsed
    return [], {}


def _generation(value) -> str:
    return value.replace(tzinfo=None).isoformat(timespec="microseconds")


def _same_generation(pack: DataPack | None, summary: dict) -> bool:
    return bool(pack and pack.created_at and summary.get("generation") == _generation(pack.created_at))


def _owned_summary(period, path: Path | None) -> dict | None:
    if period is None or path is None:
        return None
    summary = _read_summary(path)
    if (
        not isinstance(summary, dict)
        or summary.get("period_id") != period.id
        or summary.get("client_id") != period.client_id
        or not isinstance(summary.get("generation"), str)
    ):
        return None
    return summary


def get_period_pack(period_id: int) -> dict | None:
    lock = _pack_lock(period_id)
    if not lock.acquire(blocking=False):
        return {"period_id": period_id, "outputs": [], "exists": False, "pack_busy": True}
    try:
        return _get_period_pack_locked(period_id)
    finally:
        lock.release()


def _get_period_pack_locked(period_id: int) -> dict | None:
    session = get_session()
    try:
        period = session.get(Period, period_id)
        if period is None or session.query(StoredFile.id).filter_by(period_id=period_id).first() is None:
            # Even when Windows locks a file against deletion, an empty period
            # cannot present a surviving workbook as historical/current output.
            return None
        try:
            dest_dir = isolated_period_output_dir(period)
            safety.recover_interrupted_restore(dest_dir)
        except (OSError, ValueError):
            return {"period_id": period_id, "outputs": [], "exists": False, "rebuild_required": True}
        summary_path = dest_dir / "pack_summary.json" if dest_dir is not None else None
        pack = (
            session.query(DataPack)
            .filter(DataPack.period_id == period_id)
            .order_by(DataPack.id.desc())
            .first()
        )
        summary = _owned_summary(period, summary_path)
        report = load_report(period_id)
        outputs = _pack_outputs(summary, dest_dir)
        historical = bool(summary and not _same_generation(pack, summary))
        if summary is None and pack is None and not (
            report and report.blocked and session.query(StoredFile.id).filter_by(period_id=period_id).first()
        ):
            return None
        if summary is None and not (report and report.blocked):
            if pack is None:
                return None
            return {
                "period_id": period_id, "outputs": [], "exists": False,
                "rebuild_required": True,
            }
        if summary and not historical and summary.get("bank_approval_version") != approval_version(decisions_for(period_id)):
            return {
                "period_id": period_id, "outputs": [], "exists": False,
                "rebuild_required": True,
            }
        if pack is None or historical or summary is None:
            payload = {
                "id": None,
                "period_id": period_id,
                "path": str(dest_dir) if dest_dir is not None and summary else "",
                "exists": bool(outputs),
                "outputs": outputs,
                "row_count": (summary or {}).get("total_rows") or 0,
                "files": [],
                "balance_status": None,
                "historical": historical,
                "pack_generation": (summary or {}).get("generation"),
            }
            if historical:
                # Never pair a historical workbook with current DB summaries,
                # reconciliation drill-down, checks, or extracted-row IDs.
                bank = next((item for item in outputs if item["key"] == "bank"), None)
                payload["balance_status"] = bank.get("status") if bank else None
                payload["files"] = bank.get("files", []) if bank else []
                return _attach_preflight(payload, summary, None)
            return _attach_preflight(payload, summary, report)
        return _attach_preflight(pack_dict(pack, summary_path, summary), summary, report)
    finally:
        session.close()


def _recover_pack_folder(previous: dict | None, dest_dir: Path) -> str:
    """Undo a half-finished pack run and return the sentence the UI should show."""
    if previous is not None:
        try:
            safety.restore_snapshot(previous["id"], dest_dir, protect_current=False)
        except (OSError, ValueError):
            return (
                "Packing stopped before it finished, and the earlier pack could not be put "
                "back automatically. It is still saved under previous versions."
            )
        return (
            "Packing stopped before it finished. The earlier pack in this folder was put "
            "back unchanged."
        )
    try:
        safety.trash(dest_dir, reason="failed-run")
    except (OSError, ValueError):
        pass
    return (
        "Packing stopped before it finished. The half-written files were moved aside, so no "
        "partial pack is left in the output folder."
    )


def _period_output_folder(period_id: int) -> Path:
    session = get_session()
    try:
        period = session.get(Period, period_id)
        return isolated_period_output_dir(period)
    finally:
        session.close()


def list_pack_versions(period_id: int) -> list[dict]:
    """Previous versions of this period's pack folder, newest first."""
    return safety.list_snapshots(target=_period_output_folder(period_id))


def restore_pack_version(period_id: int, snapshot_id: str) -> dict:
    """Roll this period's pack folder back to a previous version, safely."""
    lock = _pack_lock(period_id)
    if not lock.acquire(blocking=False):
        raise ValueError("This pack is still being rebuilt. Wait for it to finish before restoring.")
    try:
        dest_dir = _period_output_folder(period_id)
        safety.recover_interrupted_restore(dest_dir)
        if not any(version.get("id") == snapshot_id for version in safety.list_snapshots(target=dest_dir)):
            raise ValueError("That version does not belong to this period.")
        result = safety.restore_snapshot(snapshot_id, dest_dir)
        result["versions"] = safety.list_snapshots(target=dest_dir)
        return result
    finally:
        lock.release()


def _sample_review_rows(rows: list[dict], limit: int) -> tuple[list[dict], int, int]:
    """Spend the preview budget on unresolved/flagged rows before ordinary ones."""
    size = max(1, int(limit))
    budget = 2 * size
    pending = []
    flagged = []
    ordinary = []
    for index, row in enumerate(rows):
        if row.get("approval") == "pending":
            pending.append(index)
        elif row.get("flags") or row.get("validation_flags"):
            flagged.append(index)
        else:
            ordinary.append(index)
    priority = (pending + flagged)[:budget]
    remaining = budget - len(priority)
    if remaining >= len(ordinary):
        priority.extend(ordinary)
    elif remaining:
        first = (remaining + 1) // 2
        last = remaining // 2
        priority.extend(ordinary[:first])
        if last:
            priority.extend(ordinary[-last:])
    return (
        [rows[i] for i in sorted(priority)],
        len(pending) + len(flagged),
        max(0, len(pending) + len(flagged) - budget),
    )


def get_period_preview(period_id: int, limit: int = 8) -> dict:
    lock = _pack_lock(period_id)
    if not lock.acquire(blocking=False):
        return {"files": [], "pack_busy": True}
    try:
        return _get_period_preview_locked(period_id, limit)
    finally:
        lock.release()


def _get_period_preview_locked(period_id: int, limit: int = 8) -> dict:
    session = get_session()
    try:
        period = session.get(Period, period_id)
        pack = session.query(DataPack).filter_by(period_id=period_id).order_by(DataPack.id.desc()).first()
        try:
            folder = isolated_period_output_dir(period)
            safety.recover_interrupted_restore(folder)
        except (OSError, ValueError):
            return {"files": []}
        summary = _owned_summary(period, folder / "pack_summary.json")
        if summary is None or not _same_generation(pack, summary):
            return {"files": [], "historical": bool(summary)}
        rows = (
            session.query(ExtractedRow, StoredFile)
            .join(StoredFile, ExtractedRow.file_id == StoredFile.id)
            .filter(ExtractedRow.period_id == period_id)
            .order_by(ExtractedRow.id.asc())
            .all()
        )
        approvals = decisions_for(period_id)
        grouped: dict[tuple[int, str], dict] = {}
        for extracted, stored in rows:
            key = (stored.id, extracted.kind)
            bucket = grouped.setdefault(
                key,
                {
                    "file_id": stored.id,
                    "filename": stored.original_name,
                    "kind": extracted.kind,
                    "currency": _stored_currency(stored)
                    if extracted.kind == "bank"
                    else None,
                    "rows": [],
                },
            )
            try:
                payload = json.loads(extracted.payload_json)
            except json.JSONDecodeError:
                payload = {"raw_text": extracted.payload_json}
            if not isinstance(payload, dict):
                payload = {"value": payload}
            else:
                payload = dict(payload)
            payload["row_id"] = extracted.id
            payload["source_page"] = extracted.source_page
            payload["source_bbox"] = extracted.source_bbox
            if extracted.kind == "bank":
                decision = approvals.get(row_key(stored.id, "bank", payload))
                if decision:
                    payload["approval"] = decision
                elif is_inferred(payload):
                    payload["approval"] = "pending"
            bucket["rows"].append(payload)
        files = []
        for bucket in grouped.values():
            all_rows = bucket["rows"]
            preview, flagged_rows, more_flagged_rows = _sample_review_rows(all_rows, limit)
            files.append(
                {
                    "file_id": bucket["file_id"],
                    "filename": bucket["filename"],
                    "kind": bucket["kind"],
                    "currency": bucket.get("currency"),
                    "row_count": len(all_rows),
                    "flagged_rows": flagged_rows,
                    "more_flagged_rows": more_flagged_rows,
                    "preview": preview,
                }
            )
        return {"files": files, "pack_generation": summary["generation"]}
    finally:
        session.close()


def pack_dict(pack: DataPack, path: Path, summary: dict | None = None) -> dict:
    outputs = _pack_outputs(summary, path.parent if path.suffix == ".json" else path)
    bank = next((item for item in outputs if item["key"] == "bank"), None)
    payload = {
        "id": pack.id,
        "period_id": pack.period_id,
        "bank_xlsx_key": pack.bank_xlsx_key,
        "balance_status": pack.balance_status,
        "pack_generation": (summary or {}).get("generation"),
        "row_count": pack.row_count,
        "path": str(path.parent if path.suffix == ".json" else path),
        "exists": bool(outputs) or path.exists(),
        "files": (bank or {}).get("files") or [],
        "outputs": outputs,
        "all_match": bank["status"] == "match" if bank else None,
    }
    if summary and summary.get("recon") is not None:
        payload["recon"] = summary["recon"]
    if summary and summary.get("recon_missing"):
        payload["recon_missing"] = summary["recon_missing"]
    if summary and summary.get("treatment") is not None:
        payload["treatment"] = summary["treatment"]
    if summary and summary.get("file_review") is not None:
        payload["file_review"] = summary["file_review"]
    return payload


def _attach_preflight(
    payload: dict, summary: dict | None, report: PreflightReport | None
) -> dict:
    """Put the pre-flight node on a pack payload; the report file wins."""
    node = (summary or {}).get("preflight")
    if isinstance(node, dict):
        payload["preflight"] = node
        payload["blocked"] = bool(node.get("blocked"))
    if report is not None:
        payload["preflight"] = report.to_dict()
        payload["blocked"] = report.blocked
    return payload


def _blocked_payload(period_id: int, dest_dir: Path | None, report: PreflightReport) -> dict:
    """Returned when a blocking finding stops the pack before anything is written."""
    return {
        "id": None,
        "period_id": period_id,
        "bank_xlsx_key": None,
        "balance_status": None,
        "row_count": 0,
        "path": str(dest_dir) if dest_dir is not None else "",
        "exists": False,
        "files": [],
        "outputs": [],
        "all_match": None,
        "blocked": True,
        "preflight": report.to_dict(),
    }


def _apply_gstr_2b_matches(gstr_2b: list[dict], result: dict) -> None:
    by_source: dict[str, dict] = {}
    for row in result.get("rows") or []:
        for source in row.get("source_2b_all") or [row.get("source_2b")]:
            if source:
                by_source[str(source)] = row
    for item in gstr_2b:
        rec = by_source.get(str(item.get("source") or ""))
        if rec is None:
            continue
        item["match_status"] = rec.get("status") or ""
        item["books_ref"] = rec.get("invoice_books") or ""


_PACK_OUTPUT_NAMES = {
    "bank": "Bank_Statement_Cleaned.xlsx",
    "purchase": "Purchase_Register_Extracted.xlsx",
    "needs_review": "Needs_Review.xlsx",
    "sales": "Sales_Register_Extracted.xlsx",
    "gstr_2b": "GSTR_2B_Formatted.xlsx",
    "gstr_2a": "GSTR_2A_Provisional.xlsx",
    "gstr_1": "GSTR_1_Formatted.xlsx",
    "gstr_3b": "GSTR_3B_Formatted.xlsx",
    "books": "Books_Register_Extracted.xlsx",
    "sap": "SAP_Reports_Extracted.xlsx",
    "master": "Master_Reconciliation_Grid.xlsx",
    "preflight": "Preflight_Report.xlsx",
    "treatment": "Treatment_Review.xlsx",
    "file_review": "File_Review.xlsx",
    "gstr_1_json": "GSTR_1_Upload.json",
    "gstr_3b_json": "GSTR_3B_Upload.json",
    "gstr_cannot_include": "GSTR_Upload_Cannot_Include.xlsx",
}


def _pack_outputs(summary: dict | None, folder: Path | None) -> list[dict]:
    if folder is None or not isinstance(summary, dict):
        return []
    items = summary.get("outputs")
    if not isinstance(items, list):
        return []
    result = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("key"), str):
            continue
        filename = _PACK_OUTPUT_NAMES.get(item["key"])
        raw = item.get("path")
        if not filename or not isinstance(raw, str):
            continue
        expected = folder / filename
        # Compare before hitting the filesystem: do not probe metadata paths.
        if Path(raw) != expected:
            continue
        try:
            meta = expected.lstat()
            if (not stat.S_ISREG(meta.st_mode)
                    or getattr(meta, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                    or expected.resolve().parent != folder.resolve()):
                continue
        except (OSError, RuntimeError, ValueError):
            continue
        result.append({**item, "path": str(expected), "label": filename})
    return result


def open_pack_path(period_id: int, key: str | None = None) -> str:
    pack = get_period_pack(period_id)
    if pack is None:
        raise ValueError("No pack for this period yet.")
    if pack.get("rebuild_required"):
        raise ValueError("Rebuild this pack before opening the current export.")
    outputs = _pack_outputs({"outputs": pack.get("outputs")}, _period_output_folder(period_id))
    for item in outputs:
        if key is None or item["key"] == key:
            return item["path"]
    raise ValueError("That export is not available in this pack.")


def open_pack_folder(period_id: int) -> str:
    pack = get_period_pack(period_id)
    if pack and pack.get("rebuild_required"):
        raise ValueError("Rebuild this pack before opening the current export.")
    if pack and pack.get("path"):
        folder = Path(pack["path"])
        if folder.is_file():
            folder = folder.parent
        if folder.exists():
            return str(folder)
    raise ValueError("No pack folder for this period yet.")


def _read_summary(path: Path) -> dict | None:
    try:
        info = path.lstat()
        if (
            not stat.S_ISREG(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            return None
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError):
        return None
