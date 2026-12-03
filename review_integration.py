"""Independent regression review of CA Unpacker through the REAL DesktopApi surface.

Drives ``apps.desktop.app.DesktopApi`` exactly as pywebview exposes it to the
UI, against a throwaway library: ``LOCALAPPDATA`` is pointed at a fresh temp
directory BEFORE any ``apps.*`` import, so the real ``%LOCALAPPDATA%\\CAUnpacker``
library is never touched.

This is a REVIEW step: it must not modify source code and must not commit.  If
a workflow crashes or answers ``ok=False`` unexpectedly, the exact payload is
captured and reported with a severity instead of being fixed.

Run with:  & '.\\.venv\\Scripts\\python.exe' -X utf8 review_integration.py
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

# --- SANDBOX: must happen before importing apps.engine / apps.desktop ---------
SANDBOX = Path(tempfile.mkdtemp(prefix="caunpacker_review_"))
os.environ["LOCALAPPDATA"] = str(SANDBOX / "LocalAppData")

ACTIVE_JOB_STATUSES = {"queued", "routing", "parsing", "cancel_requested"}
TERMINAL_JOB_STATUSES = {"done", "done_with_warnings", "failed", "cancelled"}
TERMINAL_FILE_OUTCOMES = {"processed", "needs_review", "failed", "unclassified"}

MIXED_FOLDER = ROOT / "test-dump" / "07-mixed-client-month"
SAP_FIXTURES = ROOT / "apps" / "engine" / "tests" / "fixtures" / "sap"
SAP_CSVS = ["synthetic_ap_aging.csv", "synthetic_trial_balance.csv"]
EXPECTED_MIXED_FILES = {
    "GSTR-2B_broken.json",
    "GSTR-2B_July.json",
    "HDFC_Statement_Jul2026.pdf",
    "meeting_notes.docx",
    "Tally_Daybook.xml",
    "Tax_Invoice_Acme.pdf",
    "Tax_Invoice_header_only.pdf",
}

BANK_NAME = "HDFC_Statement_Jul2026.pdf"
HEADER_ONLY_INVOICE_NAME = "Tax_Invoice_header_only.pdf"


class Review:
    """Collects named checks, findings and the final verdict."""

    def __init__(self) -> None:
        self.results: list[tuple[str, bool, str]] = []
        self.findings: list[tuple[str, str, str]] = []  # (severity, id, detail)

    def check(
        self,
        check_id: str,
        ok: bool,
        detail: str = "",
        severity: str = "High",
    ) -> bool:
        self.results.append((check_id, bool(ok), detail))
        status = "PASS" if ok else "FAIL"
        print(f"    [{status}] {check_id}" + (f" — {detail}" if detail else ""))
        if not ok:
            self.findings.append((severity, check_id, detail))
        return bool(ok)

    def observation(self, severity: str, check_id: str, detail: str) -> None:
        """A noteworthy non-failure (nuance, coverage gap, race seen once)."""
        self.findings.append((severity, f"{check_id} (observation)", detail))
        print(f"    [note] {check_id}: {detail}")

    def note(self, text: str) -> None:
        print(f"    [info] {text}")

    def summary(self) -> bool:
        passed = sum(1 for _, ok, _ in self.results if ok)
        total = len(self.results)
        print()
        print("=" * 74)
        print("CHECK SUMMARY (every check)")
        print("=" * 74)
        for check_id, ok, _detail in self.results:
            print(f"  [{'PASS' if ok else 'FAIL'}] {check_id}")
        print()
        print("FINDINGS (severity-ranked)")
        if not self.findings:
            print("  none")
        else:
            order = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
            for severity, check_id, detail in sorted(
                self.findings, key=lambda item: order.get(item[0], 9)
            ):
                print(f"  [{severity}] {check_id}: {detail}")
        print()
        verdict = "PASS" if not self.findings else "FAIL"
        print(f"OVERALL: {verdict} — {passed}/{total} checks passed")
        return not self.findings


REVIEW = Review()
CTX: dict = {}


def short(payload, limit: int = 700) -> str:
    try:
        return json.dumps(payload, default=str)[:limit]
    except Exception:
        return str(payload)[:limit]


def poll_job(api, job_id: int, timeout: float = 600.0, label: str = ""):
    """Poll get_job until a terminal status; returns (job, error_payload)."""
    deadline = time.time() + timeout
    last_job = None
    while time.time() < deadline:
        payload = api.get_job(job_id)
        if not payload.get("ok"):
            return last_job, payload
        job = payload["job"]
        last_job = job
        status = job.get("status")
        if status not in ACTIVE_JOB_STATUSES:
            return job, None
        time.sleep(0.4)
    return last_job, {"error": "poll timeout", "last_status": (last_job or {}).get("status")}


def dump_and_wait(api, period_id: int, paths: list[str], label: str, timeout: float = 600.0):
    started = api.start_dump(period_id, paths)
    if not started.get("ok"):
        REVIEW.check(f"{label}.start", False, f"start_dump refused: {short(started)}", "High")
        return None, None
    REVIEW.check(f"{label}.start", True, f"job_id={started['job_id']}")
    job, error = poll_job(api, started["job_id"], timeout=timeout, label=label)
    if error is not None:
        REVIEW.check(
            f"{label}.terminal",
            False,
            f"job never became terminal: {short(error)}",
            "High",
        )
        return started["job_id"], job
    REVIEW.check(
        f"{label}.terminal",
        job.get("status") in TERMINAL_JOB_STATUSES,
        f"status={job.get('status')}",
        "High",
    )
    return started["job_id"], job


def desk_files(api, period_id: int) -> dict[str, dict]:
    desk = api.get_period_desk(period_id)
    if not desk.get("ok"):
        return {}
    return {f["original_name"]: f for f in desk.get("files") or []}


# ---------------------------------------------------------------- steps


def step1_setup(api) -> None:
    print("== STEP 1: setup — firm + client + period ==")
    state = api.get_state()
    library = str((state or {}).get("library_path") or "")
    sandbox_prefix = os.environ["LOCALAPPDATA"].lower()
    REVIEW.check(
        "setup.get_state",
        isinstance(state, dict) and state.get("ok") is not False and library.lower().startswith(sandbox_prefix),
        f"library={library}",
        "Critical",
    )

    firm = api.save_firm("Review & Associates")
    REVIEW.check(
        "setup.save_firm",
        bool(firm.get("ok")),
        short(firm, 240) if not firm.get("ok") else "firm saved",
        "High",
    )

    client = api.create_client("Review Trading Co", gstin="29ABCDE1234F1Z5")
    ok_client = bool(client.get("ok")) and (client.get("client") or {}).get("id") is not None
    REVIEW.check("setup.create_client", ok_client, short(client, 240) if not ok_client else "client created", "High")
    if not ok_client:
        return
    period = api.create_period(client["client"]["id"], "Jul 2026")
    ok_period = bool(period.get("ok")) and (period.get("period") or {}).get("id") is not None
    REVIEW.check("setup.create_period", ok_period, short(period, 240) if not ok_period else "period created", "High")
    if ok_period:
        CTX["mixed_client_id"] = client["client"]["id"]
        CTX["mixed_period_id"] = period["period"]["id"]
        REVIEW.note(f"mixed period_id={CTX['mixed_period_id']}")


def step2_mixed_dump(api) -> None:
    print("== STEP 2: upload mixed month folder, poll to terminal ==")
    period_id = CTX.get("mixed_period_id")
    if period_id is None:
        REVIEW.check("dump.start", False, "skipped: no period from step 1", "Critical")
        return
    paths = [str(MIXED_FOLDER)]
    job_id, job = dump_and_wait(api, period_id, paths, "dump")
    if job is None:
        return
    CTX["mixed_job_id"] = job_id

    counts = job.get("outcome_counts") or {}
    REVIEW.note(f"job status={job['status']} outcome_counts={counts}")
    for warning in job.get("warnings") or []:
        REVIEW.note(f"warning: {warning}")

    files = {f["original_name"]: f for f in job.get("files") or []}
    REVIEW.check(
        "dump.accepted_files",
        set(files) == EXPECTED_MIXED_FILES,
        f"files={sorted(files)} (README.md is expected to be skipped)",
        "Medium",
    )
    REVIEW.check(
        "dump.accepted_count",
        job.get("intake_accepted_count") == len(EXPECTED_MIXED_FILES),
        f"intake_accepted_count={job.get('intake_accepted_count')}",
        "Medium",
    )

    bad = {
        name: f.get("parse_outcome")
        for name, f in files.items()
        if f.get("parse_outcome") not in TERMINAL_FILE_OUTCOMES
    }
    REVIEW.check(
        "dump.all_files_terminal",
        not bad,
        "every file has a terminal outcome" if not bad else f"non-terminal outcomes: {bad}",
        "High",
    )
    for name in sorted(files):
        f = files[name]
        REVIEW.note(
            f"{name}: kind={f.get('kind')} outcome={f.get('parse_outcome')} "
            f"rows={f.get('parse_row_count')} reason={f.get('parse_reason_code')}"
        )

    # Bank rows preview must carry source evidence (the scanning-upgrade core).
    desk = api.get_period_desk(period_id)
    REVIEW.check(
        "dump.desk_ok",
        bool(desk.get("ok")),
        short(desk, 240) if not desk.get("ok") else "get_period_desk ok",
        "High",
    )
    preview_files = (desk.get("preview") or {}).get("files") or []
    bank_entry = next((f for f in preview_files if f.get("kind") == "bank"), None)
    if bank_entry is None:
        REVIEW.check("dump.bank_preview_evidence", False, "no bank entry in period preview", "High")
    else:
        rows = bank_entry.get("preview") or []
        REVIEW.check("dump.bank_preview_rows", len(rows) > 0, f"bank preview rows={len(rows)}", "High")
        missing = [
            key
            for row in rows
            for key in ("source_page", "source_bbox", "extraction_method")
            if key not in row
        ]
        REVIEW.check(
            "dump.bank_preview_evidence",
            not missing and all(row.get("source_bbox") for row in rows),
            (
                "every bank row carries source_page + source_bbox + extraction_method "
                f"(sample bbox={rows[0].get('source_bbox')!r}, "
                f"method={rows[0].get('extraction_method')!r})"
            )
            if not missing
            else f"missing keys: {sorted(set(missing))}",
            "High",
        )
    CTX["mixed_files"] = files


def step3_dashboard(api) -> None:
    print("== STEP 3: dashboard reflects files/rows ==")
    job = api.get_job(CTX.get("mixed_job_id", 0))
    files = ((job or {}).get("job") or {}).get("files") or []
    expected_docs = len(files)
    expected_rows = sum(int(f.get("parse_row_count") or 0) for f in files)
    expected_counts = {}
    for f in files:
        outcome = f.get("parse_outcome") or "unclassified"
        expected_counts[outcome] = expected_counts.get(outcome, 0) + 1

    dash = api.get_dashboard()
    REVIEW.check(
        "dashboard.ok",
        bool(dash.get("ok")),
        short(dash, 240) if not dash.get("ok") else "get_dashboard ok",
        "High",
    )
    if not dash.get("ok"):
        return
    totals = dash.get("totals") or {}
    REVIEW.check(
        "dashboard.documents",
        totals.get("documents") == expected_docs,
        f"documents={totals.get('documents')} expected={expected_docs}",
        "Medium",
    )
    REVIEW.check(
        "dashboard.rows_extracted",
        totals.get("rows_extracted") == expected_rows,
        f"rows_extracted={totals.get('rows_extracted')} expected={expected_rows}",
        "Medium",
    )
    REVIEW.check(
        "dashboard.status_counts",
        (dash.get("status_counts") or {}) == expected_counts,
        f"status_counts={dash.get('status_counts')} expected={expected_counts}",
        "Medium",
    )
    REVIEW.note(f"dashboard totals={short(totals, 400)}")


def step4_reports(api) -> None:
    print("== STEP 4: reports listing ==")
    reports = api.get_reports()
    REVIEW.check(
        "reports.ok",
        bool(reports.get("ok")),
        short(reports, 240) if not reports.get("ok") else "get_reports ok",
        "High",
    )
    if not reports.get("ok"):
        return
    packs = reports.get("packs") or []
    REVIEW.note(f"packs={[(p.get('client_name'), p.get('period_label')) for p in packs]}")
    mine = next(
        (p for p in packs if p.get("period_id") == CTX.get("mixed_period_id")),
        None,
    )
    REVIEW.check(
        "reports.pack_listed",
        mine is not None,
        f"mixed period pack listed with {len((mine or {}).get('outputs') or [])} outputs"
        if mine
        else f"mixed period missing from {len(packs)} pack(s)",
        "High",
    )
    if mine is None:
        return
    REVIEW.note("pack outputs: " + ", ".join(o.get("label") or "" for o in mine.get("outputs") or []))
    missing_on_disk = [
        o.get("label") for o in mine.get("outputs") or [] if not Path(o.get("path") or "").is_file()
    ]
    REVIEW.check(
        "reports.outputs_on_disk",
        not missing_on_disk,
        "every listed output exists on disk" if not missing_on_disk else f"missing files: {missing_on_disk}",
        "Medium",
    )
    # _open_path is patched to a no-op in this review, so nothing opens on screen.
    opened = api.open_pack_folder(CTX["mixed_period_id"])
    REVIEW.check(
        "reports.pack_folder_resolves",
        bool(opened.get("ok")) and Path(opened.get("path") or "").is_dir(),
        short(opened, 240) if not opened.get("ok") else f"pack folder resolves: {opened.get('path')}",
        "Low",
    )


def step5_sap(api) -> None:
    print("== STEP 5: SAP CSV ingestion into a second client/period ==")
    client = api.create_client("Review SAP Industries", gstin="")
    if not REVIEW.check(
        "sap.create_client",
        bool(client.get("ok")),
        short(client, 240) if not client.get("ok") else "client created",
        "High",
    ):
        return
    period = api.create_period(client["client"]["id"], "Sep 2026")
    if not REVIEW.check(
        "sap.create_period",
        bool(period.get("ok")),
        short(period, 240) if not period.get("ok") else "period created",
        "High",
    ):
        return
    period_id = period["period"]["id"]
    CTX["sap_period_id"] = period_id

    paths = [str(SAP_FIXTURES / name) for name in SAP_CSVS]
    job_id, job = dump_and_wait(api, period_id, paths, "sap.dump")
    if job is None:
        return
    CTX["sap_job_id"] = job_id
    files = {f["original_name"]: f for f in job.get("files") or []}

    detected = {name: files.get(name, {}).get("detected_kind") for name in SAP_CSVS if name in files}
    REVIEW.check(
        "sap.detected_kind",
        set(files) == set(SAP_CSVS) and all(kind == "sap" for kind in detected.values()),
        f"detected={detected}" if detected else f"files missing: {sorted(files)}",
        "High",
    )
    zero_rows = [
        name for name, f in files.items() if int(f.get("parse_row_count") or 0) <= 0
    ]
    row_counts = ", ".join(
        f"{name}: {f.get('parse_row_count')}" for name, f in sorted(files.items())
    )
    REVIEW.check(
        "sap.rows_parsed",
        bool(files) and not zero_rows,
        f"row counts: {row_counts}" if not zero_rows else f"no rows parsed for: {zero_rows}",
        "High",
    )
    for name, f in sorted(files.items()):
        REVIEW.note(
            f"{name}: kind={f.get('kind')} outcome={f.get('parse_outcome')} rows={f.get('parse_row_count')}"
        )

    desk = api.get_period_desk(period_id)
    outputs = ((desk.get("pack") or {}).get("outputs")) or []
    sap_out = next((o for o in outputs if o.get("key") == "sap"), None)
    REVIEW.check(
        "sap.pack_output",
        sap_out is not None
        and sap_out.get("label") == "SAP_Reports_Extracted.xlsx"
        and int(sap_out.get("rows") or 0) > 0,
        f"SAP pack output={short(sap_out, 200)}" if sap_out else f"pack outputs={[o.get('label') for o in outputs]}",
        "High",
    )
    if sap_out and not Path(sap_out.get("path") or "").is_file():
        REVIEW.check("sap.pack_on_disk", False, f"SAP xlsx missing at {sap_out.get('path')}", "Medium")
    elif sap_out:
        REVIEW.check("sap.pack_on_disk", True, str(sap_out.get("path")))


def step6_currency(api) -> None:
    print("== STEP 6: currency handling on the bank file ==")
    period_id = CTX.get("mixed_period_id")
    files = desk_files(api, period_id)
    bank = files.get(BANK_NAME)
    if not REVIEW.check(
        "currency.bank_file_present",
        bank is not None,
        f"bank file in period desk files: {bank is not None}",
        "High",
    ):
        return
    bank_id = bank["id"]
    CTX["bank_file_id"] = bank_id
    detected_code = bank.get("currency_detected_code") or bank.get("currency_code")
    status = bank.get("currency_detected_status") or bank.get("currency_status")
    REVIEW.note(
        f"detected currency_code={detected_code} status={status} "
        f"source={bank.get('currency_source')} confidence={bank.get('currency_confidence')} "
        f"override={bank.get('currency_override')} label={bank.get('currency_label')}"
    )

    # An invalid code must always be refused.
    invalid = api.set_file_currency(bank_id, "XYZ")
    REVIEW.check(
        "currency.invalid_code_rejected",
        invalid.get("ok") is False and "not a known ISO currency code" in str(invalid.get("error") or ""),
        short(invalid, 240),
        "Medium",
    )

    if status == "confirmed" and detected_code:
        wrong = api.set_file_currency(bank_id, "USD" if detected_code != "USD" else "EUR")
        expected_error = f"clearly shows {detected_code}"
        REVIEW.check(
            "currency.confirmed_rejection",
            wrong.get("ok") is False and expected_error in str(wrong.get("error") or ""),
            short(wrong, 300),
            "High",
        )
        after = desk_files(api, period_id).get(BANK_NAME) or {}
        REVIEW.check(
            "currency.no_silent_override",
            not after.get("currency_override"),
            f"override still empty after refused attempt: {after.get('currency_override')}",
            "High",
        )
        REVIEW.note("branch taken: detected currency was CONFIRMED — override must be refused")
        return

    # Ambiguous / inferred / unknown: a manual override is allowed and must persist.
    chosen = "USD" if (detected_code or "").upper() != "USD" else "EUR"
    REVIEW.note(f"branch taken: detected currency status={status!r} — override to {chosen} should succeed")
    applied = api.set_file_currency(bank_id, chosen)
    REVIEW.check(
        "currency.override_accepted",
        bool(applied.get("ok")) and ((applied.get("file") or {}).get("currency_override") == chosen),
        short(applied, 300) if not applied.get("ok") else f"override {chosen} accepted",
        "High",
    )
    if not applied.get("ok"):
        return
    reparse = api.reparse_period(period_id)
    if not REVIEW.check(
        "currency.reparse_started",
        bool(reparse.get("ok")),
        short(reparse, 240),
        "High",
    ):
        return
    job, error = poll_job(api, reparse["job_id"], timeout=300.0)
    REVIEW.check(
        "currency.reparse_terminal",
        error is None and job is not None and job.get("status") in TERMINAL_JOB_STATUSES,
        f"status={(job or {}).get('status')} err={short(error, 160)}",
        "High",
    )
    after = desk_files(api, period_id).get(BANK_NAME) or {}
    persists = (
        after.get("currency_override") == chosen
        and (after.get("currency_code") or "").upper() == chosen
        and after.get("currency_source") == "manual_override"
        and after.get("currency_status") == "confirmed"
    )
    REVIEW.check(
        "currency.override_persists",
        persists,
        (
            f"after reparse: override={after.get('currency_override')} "
            f"code={after.get('currency_code')} source={after.get('currency_source')} "
            f"status={after.get('currency_status')} label={after.get('currency_label')}"
        ),
        "High",
    )
    # The file is now user-confirmed.  Documented nuance: the "clearly shows"
    # guard keys off the *detected* status, so a manual override may be replaced
    # by another manual choice.  That is consistent with the function's contract
    # ("ambiguous / unknown / weakly inferred statements can be corrected by the
    # user"), but the desk shows "confirmed" either way.
    replaced = api.set_file_currency(bank_id, "EUR" if chosen == "USD" else "USD")
    REVIEW.check(
        "currency.manual_override_replaceable",
        bool(replaced.get("ok")),
        (
            "a second manual override replaces the first (user's own choice; the guard "
            "only protects statement-confirmed detections)"
            if replaced.get("ok")
            else f"refused instead: {short(replaced, 300)}"
        ),
        "Low",
    )
    REVIEW.observation(
        "Low",
        "currency.confirmed_branch_coverage",
        "The 'clearly shows' refusal branch (detected status == confirmed) could not be "
        "exercised through the API: every bank fixture in test-dump/01..07 detects INR as "
        "inferred (bank_metadata/IFSC, confidence 0.6) because none carries an explicit ISO "
        "code or labelled currency field. The branch exists in apps/engine/dump.py "
        "set_file_currency but remains runtime-unverified by this review.",
    )


def step7_reconciliation(api) -> None:
    print("== STEP 7: reconciliation workflows ==")
    period_id = CTX.get("mixed_period_id")

    recon = api.run_reconciliation(period_id, "gst_2b_invoices")
    ok = bool(recon.get("ok"))
    available = bool(recon.get("available"))
    if ok and available:
        counts = recon.get("counts") or {}
        totals = recon.get("totals") or {}
        rows = recon.get("rows") or []
        REVIEW.check(
            "recon.gst_2b_invoices",
            True,
            f"counts={counts} · rows={len(rows)} · totals={short(totals, 200)}",
        )
        REVIEW.note("first recon row: " + short((rows or [{}])[0], 300))
    else:
        REVIEW.check(
            "recon.gst_2b_invoices",
            False,
            f"unexpected payload: {short(recon, 700)}",
            "High" if ok else "Critical",
        )

    centre = api.get_recon_control_centre()
    REVIEW.check(
        "recon.control_centre",
        bool(centre.get("ok")),
        short(centre, 240) if not centre.get("ok") else "get_recon_control_centre ok",
        "Medium",
    )

    workspace = api.get_recon_workspace()
    REVIEW.check(
        "recon.workspace",
        bool(workspace.get("ok")),
        short(workspace, 240) if not workspace.get("ok") else "get_recon_workspace ok",
        "Medium",
    )
    if workspace.get("ok"):
        periods = workspace.get("periods") or []
        mine = next((p for p in periods if p.get("id") == period_id), None)
        REVIEW.check(
            "recon.workspace_period",
            mine is not None and bool(mine.get("has_comparison")),
            f"mixed period in workspace: {short(mine, 200)}" if mine else "mixed period not listed",
            "Low",
        )

    # bank_accounting may legitimately be unavailable; it must degrade gracefully.
    bank_recon = api.run_reconciliation(period_id, "bank_accounting")
    if bank_recon.get("ok") is False:
        REVIEW.check(
            "recon.bank_accounting_graceful",
            False,
            f"CRASHED to generic error: {short(bank_recon, 400)}",
            "Medium",
        )
    elif bank_recon.get("available"):
        REVIEW.check(
            "recon.bank_accounting_graceful",
            True,
            f"ran: counts={bank_recon.get('counts')} rows={len(bank_recon.get('rows') or [])}",
        )
    else:
        message = str(bank_recon.get("message") or "")
        REVIEW.check(
            "recon.bank_accounting_graceful",
            bool(message) and "needs" in message.lower(),
            f"graceful unavailable message: {message!r}",
            "Medium",
        )

    for workflow_id in ("invoices_purchase_register", "gst_2b_purchase_register"):
        result = api.run_reconciliation(period_id, workflow_id)
        if result.get("ok") is False:
            REVIEW.check(
                f"recon.{workflow_id}",
                False,
                f"CRASHED to generic error: {short(result, 400)}",
                "Medium",
            )
        else:
            REVIEW.check(
                f"recon.{workflow_id}",
                True,
                (
                    f"available={result.get('available')} "
                    f"counts={result.get('counts') or {}} "
                    f"message={result.get('message') or ''!r}"
                ),
            )


def step8_review_loop(api) -> None:
    print("== STEP 8: review loop — wrong-type override then honest re-outcome ==")
    period_id = CTX.get("mixed_period_id")
    files = desk_files(api, period_id)
    thin = files.get(HEADER_ONLY_INVOICE_NAME)
    if not REVIEW.check(
        "review.file_present",
        thin is not None,
        "header-only invoice present in period desk",
        "High",
    ):
        return
    file_id = thin["id"]
    REVIEW.note(
        f"before: outcome={thin.get('parse_outcome')} rows={thin.get('parse_row_count')} "
        f"reason={thin.get('parse_reason_message')!r} classify={thin.get('classify_reason')!r}"
    )
    REVIEW.check(
        "review.initial_state",
        thin.get("parse_outcome") == "needs_review",
        f"header-only invoice starts as needs_review (got {thin.get('parse_outcome')!r})",
        "High",
    )

    overridden = api.override_kind(file_id, "bank")
    REVIEW.check(
        "review.override_to_bank",
        bool(overridden.get("ok")) and (overridden.get("file") or {}).get("kind") == "bank",
        short(overridden, 240) if not overridden.get("ok") else "wrong-type override accepted (intentional)",
        "High",
    )

    reparse = api.reparse_period(period_id)
    if not REVIEW.check(
        "review.reparse_started",
        bool(reparse.get("ok")),
        short(reparse, 240),
        "High",
    ):
        return
    job, error = poll_job(api, reparse["job_id"], timeout=300.0)
    REVIEW.check(
        "review.reparse_terminal",
        error is None and job is not None and job.get("status") in TERMINAL_JOB_STATUSES,
        f"status={(job or {}).get('status')} err={short(error, 160)}",
        "High",
    )

    as_bank = (desk_files(api, period_id).get(HEADER_ONLY_INVOICE_NAME)) or {}
    outcome = as_bank.get("parse_outcome")
    rows = int(as_bank.get("parse_row_count") or 0)
    REVIEW.note(
        f"as bank: outcome={outcome} rows={rows} reason_code={as_bank.get('parse_reason_code')!r} "
        f"message={as_bank.get('parse_reason_message')!r} classify={as_bank.get('classify_reason')!r}"
    )
    honest = (
        rows == 0
        and outcome in {"failed", "needs_review"}
        and bool(as_bank.get("parse_reason_message") or as_bank.get("classify_reason"))
    )
    detail = (
        f"honest outcome: {outcome} with 0 rows and an explanation"
        if honest
        else f"NOT honest: outcome={outcome} rows={rows} payload={short(as_bank, 400)}"
    )
    if not honest:
        # Capture exactly what was fabricated so the report can quote it.
        from apps.engine.db import ExtractedRow, get_session

        session = get_session()
        try:
            invented = session.query(ExtractedRow).filter(ExtractedRow.file_id == file_id).all()
            for r in invented:
                payload = json.loads(r.payload_json)
                detail += (
                    f" · invented row: page={r.source_page} bbox={r.source_bbox!r} "
                    f"date={payload.get('date')!r} debit={payload.get('debit')} "
                    f"credit={payload.get('credit')} balance={payload.get('balance')} "
                    f"description={str(payload.get('description'))[:90]!r} "
                    f"raw_text={str(payload.get('raw_text'))[:110]!r}"
                )
        finally:
            session.close()
    REVIEW.check(
        "review.reparse_honest",
        honest,
        detail,
        "High",
    )
    # And the database must not hold invented rows for this file either.
    from apps.engine.db import ExtractedRow, get_session

    session = get_session()
    try:
        db_rows = (
            session.query(ExtractedRow).filter(ExtractedRow.file_id == file_id).count()
        )
    finally:
        session.close()
    REVIEW.check(
        "review.no_invented_db_rows",
        db_rows == 0,
        f"extracted_rows in DB for this file: {db_rows}",
        "High",
    )

    restored = api.override_kind(file_id, "invoice")
    REVIEW.check(
        "review.override_back",
        bool(restored.get("ok")) and (restored.get("file") or {}).get("kind") == "invoice",
        short(restored, 240) if not restored.get("ok") else "overridden back to invoice",
        "High",
    )
    reparse2 = api.reparse_period(period_id)
    if not REVIEW.check(
        "review.reparse2_started",
        bool(reparse2.get("ok")),
        short(reparse2, 240),
        "High",
    ):
        return
    job2, error2 = poll_job(api, reparse2["job_id"], timeout=300.0)
    REVIEW.check(
        "review.reparse2_terminal",
        error2 is None and job2 is not None and job2.get("status") in TERMINAL_JOB_STATUSES,
        f"status={(job2 or {}).get('status')} err={short(error2, 160)}",
        "High",
    )
    final = desk_files(api, period_id).get(HEADER_ONLY_INVOICE_NAME) or {}
    reason = (final.get("classify_reason") or "").lower()
    restored_ok = (
        final.get("parse_outcome") == "needs_review"
        and int(final.get("parse_row_count") or 0) == 0
        and ("no line items" in reason or final.get("parse_reason_code") == "no_rows")
    )
    REVIEW.check(
        "review.outcome_restored",
        restored_ok,
        (
            f"final: outcome={final.get('parse_outcome')} rows={final.get('parse_row_count')} "
            f"reason={final.get('parse_reason_message')!r}"
            if restored_ok
            else f"unexpected final state: {short(final, 400)}"
        ),
        "High",
    )


def step9_source_crop(api) -> None:
    print("== STEP 9: source evidence crop for the bank file ==")
    period_id = CTX.get("mixed_period_id")
    desk = api.get_period_desk(period_id)
    preview_files = ((desk.get("preview") or {}).get("files")) or []
    bank_entry = next((f for f in preview_files if f.get("kind") == "bank"), None)
    if bank_entry is None:
        REVIEW.check("crop.row_available", False, "no bank preview rows to crop from", "High")
        return
    file_id = bank_entry["file_id"]
    row = next((r for r in bank_entry.get("preview") or [] if r.get("source_bbox")), None)
    if row is None:
        REVIEW.check("crop.row_available", False, "no bank row with a non-empty source_bbox", "High")
        return
    REVIEW.check(
        "crop.row_available",
        True,
        f"file_id={file_id} page={row.get('source_page')} bbox={row.get('source_bbox')}",
    )
    crop = api.get_source_crop(file_id, int(row.get("source_page") or 1), row.get("source_bbox"))
    has_image = bool(crop.get("ok")) and (crop.get("data_url") or crop.get("path"))
    REVIEW.check(
        "crop.ok",
        bool(has_image),
        (
            f"ok=True data_url_len={len(crop.get('data_url') or '')} path={crop.get('path')}"
            if has_image
            else f"crop refused: {short(crop, 400)}"
        ),
        "High",
    )


def step10_cancellation(api) -> None:
    print("== STEP 10: cancel a running dump ==")
    # --- Scenario A: cancel immediately, as the UI does when the user panics.
    client = api.create_client("Review Cancel Test", gstin="")
    if not REVIEW.check("cancel.create_client", bool(client.get("ok")), short(client, 240), "High"):
        return
    period = api.create_period(client["client"]["id"], "Aug 2026")
    if not REVIEW.check("cancel.create_period", bool(period.get("ok")), short(period, 240), "High"):
        return
    period_id = period["period"]["id"]
    CTX["cancel_period_id"] = period_id

    started = api.start_dump(period_id, [str(MIXED_FOLDER)])
    if not REVIEW.check(
        "cancel.start",
        bool(started.get("ok")),
        short(started, 240) if not started.get("ok") else f"job_id={started['job_id']}",
        "High",
    ):
        return
    job_id = started["job_id"]
    CTX["cancel_job_id"] = job_id
    cancel = api.cancel_job(job_id)
    REVIEW.note(f"cancel_job -> {short(cancel, 200)}")
    REVIEW.check(
        "cancel.request_accepted",
        bool(cancel.get("ok")) and bool(cancel.get("cancelled")),
        short(cancel, 240) if not cancel.get("ok") else "cancel request accepted (cancelled=True)",
        "Medium",
    )

    job, error = poll_job(api, job_id, timeout=240.0)
    status = (job or {}).get("status")
    REVIEW.check(
        "cancel.terminal",
        error is None and status in TERMINAL_JOB_STATUSES,
        f"final status={status} err={short(error, 200)}",
        "High",
    )
    if status == "cancelled":
        message = (job or {}).get("error_message") or ""
        ok_msg = "cancel" in message.lower() and "kept" in message.lower()
        REVIEW.check(
            "cancel.message",
            ok_msg,
            f"cancelled job message: {message!r}",
            "Medium",
        )
        kept = len((job or {}).get("files") or [])
        REVIEW.note(f"files kept after cancel: {kept}")
    else:
        # The request was accepted (cancelled=True) yet the import ran to the end:
        # the worker's own blind `job.status = routing/parsing` writes erase the
        # cancel_requested flag when the cancel lands in that narrow window.
        REVIEW.observation(
            "Medium",
            "cancel.immediate_lost_update_race",
            "cancel_job returned cancelled=True (flag committed) but the job finished "
            f"{status!r} anyway: the worker's own blind status writes (routing/parsing) "
            "erase the cancel_requested flag when the cancel lands between the worker's "
            "job load and its next status write. Reproduced with an immediate cancel; a "
            "delayed cancel (0.9 s, scenario B) is honoured correctly.",
        )

    # --- Scenario B: cancel slightly later, past the status-write window.
    client2 = api.create_client("Review Cancel Late", gstin="")
    period2 = api.create_period((client2.get("client") or {}).get("id", 0), "Sep 2026")
    if not (client2.get("ok") and period2.get("ok")):
        REVIEW.check("cancel.scenario_b_setup", False, short({"client": client2, "period": period2}, 240), "Low")
        return
    started2 = api.start_dump(period2["period"]["id"], [str(MIXED_FOLDER)])
    if not started2.get("ok"):
        REVIEW.check("cancel.scenario_b_start", False, short(started2, 240), "Low")
        return
    CTX["cancel_late_job_id"] = started2["job_id"]
    # Cancel once the job is mid-parse: guarantees the flag is committed well
    # after the worker's routing/parsing status writes.
    late_status = None
    deadline_b = time.time() + 15
    while time.time() < deadline_b:
        late_status = ((api.get_job(started2["job_id"]) or {}).get("job") or {}).get("status")
        if late_status == "parsing" or late_status in TERMINAL_JOB_STATUSES:
            break
        time.sleep(0.02)
    REVIEW.note(f"scenario B: status just before cancel = {late_status!r}")
    cancel2 = api.cancel_job(started2["job_id"])
    REVIEW.note(f"scenario B cancel_job -> {short(cancel2, 200)}")
    job2, error2 = poll_job(api, started2["job_id"], timeout=240.0)
    status2 = (job2 or {}).get("status")
    message2 = (job2 or {}).get("error_message") or ""
    REVIEW.check(
        "cancel.delayed_honoured",
        status2 == "cancelled" and "cancel" in message2.lower() and "kept" in message2.lower(),
        f"delayed cancel final status={status2} message={message2!r}",
        "High",
    )
    REVIEW.note(f"scenario B files kept: {len((job2 or {}).get('files') or [])}")


def step11_no_stuck_jobs(api) -> None:
    print("== STEP 11: no stuck jobs anywhere ==")
    stuck = []
    for key in ("mixed_job_id", "sap_job_id", "cancel_job_id", "cancel_late_job_id"):
        job_id = CTX.get(key)
        if job_id is None:
            continue
        payload = api.get_job(job_id)
        status = ((payload or {}).get("job") or {}).get("status")
        if status in ACTIVE_JOB_STATUSES:
            stuck.append((key, status))
    REVIEW.check(
        "jobs.none_stuck",
        not stuck,
        "every started job is terminal" if not stuck else f"stuck: {stuck}",
        "High",
    )


def main() -> int:
    print(f"sandbox LOCALAPPDATA: {os.environ['LOCALAPPDATA']}")
    print("(the real %LOCALAPPDATA%\\CAUnpacker library is never touched)")
    print()

    from apps.desktop import app as desktop_app
    from apps.desktop.app import DesktopApi

    # Never let the review pop Explorer windows or start the webview runtime.
    desktop_app._open_path = lambda path: ("(suppressed)", str(path))

    api = DesktopApi()

    steps = (
        (step1_setup, "setup"),
        (step2_mixed_dump, "mixed dump"),
        (step3_dashboard, "dashboard"),
        (step4_reports, "reports"),
        (step5_sap, "SAP"),
        (step6_currency, "currency"),
        (step7_reconciliation, "reconciliation"),
        (step8_review_loop, "review loop"),
        (step9_source_crop, "source crop"),
        (step10_cancellation, "cancellation"),
        (step11_no_stuck_jobs, "job hygiene"),
    )
    for fn, label in steps:
        try:
            fn(api)
        except Exception:
            REVIEW.check(
                f"step.{label}.crash",
                False,
                "unhandled exception in review step:\n" + traceback.format_exc(limit=6),
                "Critical",
            )
        print()

    # Let background job threads drain so we never kill a writer at exit.
    deadline = time.time() + 60
    while desktop_app._job_threads and time.time() < deadline:
        time.sleep(0.2)

    print(f"sandbox preserved for inspection: {SANDBOX}")
    print()
    ok = REVIEW.summary()
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
