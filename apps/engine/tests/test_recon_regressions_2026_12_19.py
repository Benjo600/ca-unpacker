"""Regression coverage for the 19 Dec 2026 reconciliation stress findings.

Covers domestic-currency normalisation and mixed-currency safety, unresolved
exposure counted once, local presentation timestamps (UTC storage), null-safe
workbook totals, and the Recon Centre -> legacy monthly pack adapter.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GSTIN = "27AAPFU0939F1ZV"


def _labels(book, sheet_name: str = "Executive Summary") -> dict:
    labels = {}
    for row in book[sheet_name].iter_rows(min_row=1, max_col=2):
        if row and row[0].value is not None:
            labels[row[0].value] = row[1].value if len(row) > 1 else None
    return labels


class _ServiceCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.clients import create_client
        from apps.engine.dump import start_job
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        self.client = create_client("Acme")
        self.period = create_period(self.client["id"], "Jul 2026")
        self.job = start_job(self.period["id"])

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def add_file(self, name: str, kind: str, outcome: str = "processed") -> int:
        from apps.engine.db import StoredFile, get_session

        session = get_session()
        try:
            stored = StoredFile(
                job_id=self.job["id"],
                period_id=self.period["id"],
                original_name=name,
                mime="application/pdf",
                size=10,
                storage_key=f"{self.period['id']}/{name}",
                detected_kind=kind,
                confidence=1.0,
                classify_reason="",
                parse_outcome=outcome,
                parse_row_count=1,
            )
            session.add(stored)
            session.commit()
            session.refresh(stored)
            return stored.id
        finally:
            session.close()

    def add_row(self, file_id: int, kind: str, payload: dict) -> int:
        from apps.engine.db import ExtractedRow, get_session

        session = get_session()
        try:
            row = ExtractedRow(
                file_id=file_id,
                period_id=self.period["id"],
                kind=kind,
                payload_json=json.dumps(payload),
                source_page=1,
                source_bbox="1,2,3,4",
                validation_flags="[]",
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row.id
        finally:
            session.close()

    def run_workflow(self, workflow_id: str):
        from apps.engine.recon_service import start_reconciliation

        return start_reconciliation(
            self.period["id"],
            workflow_id,
            actor="reviewer@firm.in",
            background=False,
        )


def _gstr_row(**overrides) -> dict:
    row = {
        "gstin": GSTIN,
        "invoice_number": "INV/001",
        "invoice_date": "12-07-2026",
        "invoice_value": 1180,
        "taxable": 1000,
        "igst": 180,
        "trade_name": "Acme Traders",
        "source": "GSTR-2B_July.json#b2b[0]",
        "document_type": "B2B",
    }
    row.update(overrides)
    return row


def _invoice_row(**overrides) -> dict:
    row = {
        "supplier_gstin": GSTIN,
        "invoice_number": "INV/001",
        "invoice_date": "2026-07-12",
        "taxable_value": 1000,
        "igst": 180,
        "invoice_value": 1180,
        "supplier_name": "Acme Traders",
        "currency": "INR",
        "source": "Tax_Invoice_Acme.pdf",
    }
    row.update(overrides)
    return row


def _register_row(**overrides) -> dict:
    row = {
        "gstin": GSTIN,
        "invoice_number": "INV-1",
        "invoice_date": "2026-07-12",
        "taxable_value": 1000,
        "igst": 180,
        "amount": 1180,
        "party_name": "Acme Traders",
        "voucher_type": "Purchase",
        "register": "purchase",
        "source": "Tally.xml",
    }
    row.update(overrides)
    return row


class CurrencyNormalisationRegressionTests(_ServiceCase):
    def test_engine_blank_gstr_currency_matches_invoice_inr(self) -> None:
        from apps.engine.recon_engine import match_records

        result = match_records(
            [_gstr_row(invoice_value=11800, taxable=10000, igst=1800)],
            [_invoice_row(invoice_value=11800, taxable_value=10000, igst=1800)],
        )
        totals = result["totals"]
        self.assertEqual(result["counts"]["matched"], 1)
        self.assertFalse(totals["mixed_currencies"])
        self.assertEqual(list(totals["by_currency"]), ["INR"])
        self.assertEqual(totals["left_amount"], 11800.0)
        self.assertEqual(totals["right_amount"], 11800.0)
        self.assertEqual(totals["difference"], 0.0)
        self.assertEqual(totals["matched_amount"], 11800.0)
        self.assertEqual(totals["records_amount_total"], 23600.0)
        self.assertEqual(result["rows"][0]["left"][0]["currency"], "INR")
        self.assertEqual(result["rows"][0]["right"][0]["currency"], "INR")

    def test_engine_blank_both_sides_reports_inr_not_unknown(self) -> None:
        from apps.engine.recon_engine import match_records

        result = match_records([_gstr_row()], [_register_row(invoice_number="INV/001")])
        totals = result["totals"]
        self.assertFalse(totals["mixed_currencies"])
        self.assertEqual(list(totals["by_currency"]), ["INR"])
        self.assertEqual(totals["records_amount_total"], 2360.0)
        self.assertEqual(totals["unresolved_amount"], 0.0)

    def test_engine_genuine_multi_currency_still_flagged(self) -> None:
        from apps.engine.recon_engine import match_records

        result = match_records(
            [_gstr_row(currency="USD")],
            [_invoice_row(currency="INR")],
        )
        totals = result["totals"]
        self.assertTrue(totals["mixed_currencies"])
        self.assertIsNone(totals["left_amount"])
        self.assertIsNone(totals["right_amount"])
        self.assertIsNone(totals["difference"])
        self.assertIsNone(totals["matched_amount"])
        self.assertIsNone(totals["unresolved_amount"])
        self.assertIsNone(totals["records_amount_total"])
        self.assertEqual(totals["by_currency"]["USD"]["left_amount"], 1180.0)
        self.assertEqual(totals["by_currency"]["INR"]["right_amount"], 1180.0)

        # A blank side defaults to domestic INR and cannot silently absorb USD.
        mixed_blank = match_records(
            [_gstr_row(currency="USD")],
            [_invoice_row(currency="")],
        )
        self.assertTrue(mixed_blank["totals"]["mixed_currencies"])
        self.assertIsNone(mixed_blank["totals"]["records_amount_total"])
        self.assertEqual(
            set(mixed_blank["totals"]["by_currency"]),
            {"USD", "INR"},
        )

    def test_service_clean_invoice_gstr_totals_and_workbook_are_real(self) -> None:
        from apps.engine.recon_report import export_reconciliation

        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        self.add_row(gstr_file, "gstr_2b", _gstr_row(invoice_value=11800, taxable=10000, igst=1800))
        invoice_file = self.add_file("Tax_Invoice_Acme.pdf", "invoice")
        self.add_row(invoice_file, "invoice", _invoice_row(invoice_value=11800, taxable_value=10000, igst=1800))

        run = self.run_workflow("gst_2b_invoices")
        totals = run["totals"]
        self.assertEqual(run["counts"]["matched"], 1)
        self.assertFalse(totals["mixed_currencies"])
        self.assertEqual(list(totals["by_currency"]), ["INR"])
        self.assertEqual(totals["left_amount"], 11800.0)
        self.assertEqual(totals["right_amount"], 11800.0)
        self.assertEqual(totals["difference"], 0.0)
        self.assertEqual(totals["matched_amount"], 11800.0)
        self.assertEqual(totals["unresolved_amount"], 0.0)
        self.assertEqual(totals["records_amount_total"], 23600.0)
        self.assertEqual(totals["match_rate"], 100.0)

        exported = export_reconciliation(run["id"])
        book = load_workbook(exported["xlsx"], data_only=True)
        try:
            labels = _labels(book)
            self.assertEqual(labels["Total value of all records"], 23600.0)
            self.assertEqual(labels["Unresolved exception value"], 0.0)
            self.assertEqual(labels["Run ID"], run["run_uuid"])
        finally:
            book.close()

    def test_service_mixed_currency_workbook_has_no_false_zero_totals(self) -> None:
        from apps.engine.recon_report import export_reconciliation
        from apps.engine.recon_service import control_centre

        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        self.add_row(gstr_file, "gstr_2b", _gstr_row(currency="USD"))
        invoice_file = self.add_file("Tax_Invoice_Acme.pdf", "invoice")
        self.add_row(invoice_file, "invoice", _invoice_row(currency="INR"))

        run = self.run_workflow("gst_2b_invoices")
        totals = run["totals"]
        self.assertTrue(totals["mixed_currencies"])
        self.assertIsNone(totals["records_amount_total"])
        self.assertIsNone(totals["unresolved_amount"])
        metrics = control_centre({})["metrics"]
        self.assertTrue(metrics["mixed_currencies"])
        self.assertIsNone(metrics["records_amount_total"])
        self.assertIsNone(metrics["unresolved_exception_value"])

        exported = export_reconciliation(run["id"])
        book = load_workbook(exported["xlsx"], data_only=True)
        try:
            labels = _labels(book)
            self.assertEqual(
                labels["Total value of all records"],
                "Not combined (mixed currencies)",
            )
            self.assertEqual(
                labels["Unresolved exception value"],
                "Not combined (mixed currencies)",
            )
            source_a_values = [
                row[2]
                for row in book["Executive Summary"].iter_rows(values_only=True)
                if row and row[0] == "Source A"
            ]
            self.assertEqual(source_a_values, ["Not combined (mixed currencies)"])
            summary_blob = " ".join(
                str(cell)
                for row in book["Executive Summary"].iter_rows(values_only=True)
                for cell in row
                if cell is not None
            )
            self.assertIn("USD", summary_blob)
            self.assertIn("INR", summary_blob)
        finally:
            book.close()
        self.assertTrue(Path(exported["pdf"]).is_file())

    def test_legacy_engine_normalises_blank_currency_to_inr(self) -> None:
        from apps.engine.recon import compare_records

        result = compare_records(
            [_invoice_row(currency_code="")],
            [_register_row(currency_code="")],
        )
        self.assertEqual(result["counts"]["matched"], 1)
        self.assertEqual(result["rows"][0]["left"]["currency"], "INR")
        self.assertEqual(result["rows"][0]["right"]["currency"], "INR")

    def test_legacy_workbooks_do_not_print_zero_for_null_totals(self) -> None:
        from apps.engine.pack.recon_xlsx import write_master_grid
        from apps.engine.recon_exports import write_audit_summary

        recon = {
            "rows": [],
            "counts": {},
            "totals": {"portal_total": None, "books_total": None, "gap": None},
            "decisions": {"counts": {}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            grid = write_master_grid(Path(tmp) / "grid.xlsx", recon)
            book = load_workbook(grid, data_only=True)
            try:
                pairs = {
                    str(row[0]).strip(): row[1]
                    for row in book["Cover"].iter_rows(values_only=True)
                    if row and row[0]
                }
            finally:
                book.close()
            self.assertEqual(pairs["On the portal (2B)"], "Not available")
            self.assertNotEqual(pairs["On the portal (2B)"], 0.0)

            summary = write_audit_summary(
                Path(tmp) / "summary.xlsx",
                client_name="Test client",
                period_label="Jul 2026",
                recon=recon,
            )
            book = load_workbook(summary, data_only=True)
            try:
                pairs = {
                    str(row[0]).strip(): row[1]
                    for row in book["Summary"].iter_rows(values_only=True)
                    if row and row[0]
                }
            finally:
                book.close()
            self.assertEqual(pairs["On the portal (2B)"], "Not available")
            self.assertNotEqual(pairs["On the portal (2B)"], 0.0)


class UnresolvedExposureRegressionTests(_ServiceCase):
    def _seed_four_row_run(self) -> int:
        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        for row in (
            _gstr_row(
                invoice_number="ACME/26-27/0142",
                invoice_value=11800,
                taxable=10000,
                igst=1800,
            ),
            _gstr_row(
                gstin="29AABCU9603R1ZX",
                trade_name="Lakshmi Printers",
                invoice_number="DIFF/001",
                invoice_date="22-07-2026",
                invoice_value=2360,
                taxable=2000,
                igst=360,
            ),
            _gstr_row(
                invoice_number="ONLY2B/001",
                invoice_date="20-07-2026",
                invoice_value=590,
                taxable=500,
                igst=None,
            ),
        ):
            self.add_row(gstr_file, "gstr_2b", row)
        tally_file = self.add_file("Tally_July.xml", "tally")
        for row in (
            _register_row(
                invoice_number="ACME/26-27/0142",
                amount=11800,
                taxable_value=10000,
                igst=1800,
            ),
            _register_row(
                gstin="29AABCU9603R1ZX",
                party_name="Lakshmi Printers",
                invoice_number="DIFF/001",
                invoice_date="2026-07-22",
                amount=2400,
                taxable_value=2000,
                igst=None,
            ),
            _register_row(
                gstin="27AABCM1234A1Z2",
                party_name="Mehta Supplies",
                invoice_number="ONLYBOOKS/9",
                invoice_date="2026-07-25",
                amount=3540,
                taxable_value=3000,
                igst=None,
            ),
        ):
            self.add_row(tally_file, "tally", row)
        run = self.run_workflow("gst_2b_purchase_register")
        return run["id"]

    def test_unresolved_counts_each_exposure_once_across_decisions(self) -> None:
        from apps.engine.recon_service import (
            accept_match,
            control_centre,
            get_exceptions,
            get_run,
            get_run_rows,
            manual_match,
            reject_match,
            unmatch,
            update_exception,
        )
        from apps.engine.recon_report import export_reconciliation

        run_id = self._seed_four_row_run()

        initial = get_run(run_id)
        self.assertEqual(initial["totals"]["unresolved_amount"], 6490.0)
        self.assertEqual(initial["totals"]["open_exceptions"], 4)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 6490.0)

        # One open record has two categories (unmatched + timing difference)
        # but contributes its value once.
        onlybooks_exceptions = [
            item
            for item in get_exceptions({"run_id": run_id})["exceptions"]
            if "ONLYBOOKS/9" in (item.get("title") or "")
        ]
        self.assertEqual(
            sorted(item["category"] for item in onlybooks_exceptions),
            ["timing_difference", "unmatched_transaction"],
        )

        rows = get_run_rows(run_id, {"page_size": 100})["rows"]
        by_ref = {}
        for row in rows:
            refs = [
                str(record.get("reference") or "")
                for record in [*row.get("left", []), *row.get("right", [])]
            ]
            if refs:
                by_ref[refs[0]] = row
        diff_id = by_ref["DIFF/001"]["id"]
        acme_id = by_ref["ACME/26-27/0142"]["id"]

        accept_match(diff_id, "Supplier confirmed rate difference", "reviewer@firm.in")
        after_accept = get_run(run_id)
        self.assertEqual(after_accept["totals"]["unresolved_amount"], 4130.0)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 4130.0)

        unmatch(diff_id, "Accepted by mistake", "reviewer@firm.in")
        after_unmatch = get_run(run_id)
        self.assertEqual(after_unmatch["totals"]["unresolved_amount"], 6490.0)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 6490.0)
        released_reasons = {
            row["reason_code"]
            for row in get_run_rows(run_id, {"page_size": 100})["rows"]
            if row.get("status") == "unmatched"
        }
        self.assertIn("released_from_rejected_match", released_reasons)

        reject_match(acme_id, "Wrong invoice booked", "reviewer@firm.in")
        after_reject = get_run(run_id)
        self.assertEqual(after_reject["totals"]["unresolved_amount"], 18290.0)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 18290.0)

        open_rows = get_run_rows(run_id, {"page_size": 100})["rows"]
        only2b_left = next(
            record["row_id"]
            for row in open_rows
            for record in row.get("left", [])
            if record.get("reference") == "ONLY2B/001"
        )
        onlybooks_right = next(
            record["row_id"]
            for row in open_rows
            for record in row.get("right", [])
            if record.get("reference") == "ONLYBOOKS/9"
        )
        manual_match(
            {
                "run_id": run_id,
                "left_ids": [only2b_left],
                "right_ids": [onlybooks_right],
                "reason": "Supplier set-off agreed",
            },
            "reviewer@firm.in",
        )
        after_manual = get_run(run_id)
        self.assertEqual(after_manual["totals"]["unresolved_amount"], 14160.0)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 14160.0)

        exported = export_reconciliation(run_id)
        book = load_workbook(exported["xlsx"], data_only=True)
        try:
            labels = _labels(book)
            self.assertEqual(labels["Unresolved exception value"], 14160.0)
        finally:
            book.close()

        # Resolving one side of a released pair leaves the pair's exposure
        # open; resolving both removes it once from the unresolved total.
        open_exceptions = get_exceptions({"run_id": run_id, "status": "outstanding"})["exceptions"]
        acme_exceptions = [
            item for item in open_exceptions if item.get("category") == "unmatched_transaction"
            and "ACME/26-27/0142" in (item.get("title") or "")
        ]
        self.assertEqual(len(acme_exceptions), 2)
        update_exception(
            {"id": acme_exceptions[0]["id"], "status": "resolved", "reason": "Credit note received"},
            "reviewer@firm.in",
        )
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 14160.0)
        update_exception(
            {"id": acme_exceptions[1]["id"], "status": "resolved", "reason": "Credit note received"},
            "reviewer@firm.in",
        )
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 2360.0)
        update_exception(
            {"id": acme_exceptions[0]["id"], "status": "reopened", "reason": "Rechecking credit note"},
            "reviewer@firm.in",
        )
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 14160.0)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 14160.0)

    def test_partial_resolution_of_asymmetric_released_pair_keeps_pair_exposure(self) -> None:
        from apps.engine.recon_service import (
            accept_match,
            control_centre,
            get_exceptions,
            get_run,
            get_run_rows,
            reject_match,
            unmatch,
            update_exception,
        )

        run_id = self._seed_four_row_run()
        rows = get_run_rows(run_id, {"page_size": 100})["rows"]
        diff_id = next(
            row["id"]
            for row in rows
            if any(record.get("reference") == "DIFF/001" for record in row.get("left", []))
            and any(record.get("reference") == "DIFF/001" for record in row.get("right", []))
        )
        acme_id = next(
            row["id"]
            for row in rows
            if any(record.get("reference") == "ACME/26-27/0142" for record in row.get("left", []))
            and any(record.get("reference") == "ACME/26-27/0142" for record in row.get("right", []))
        )
        accept_match(diff_id, "Supplier confirmed rate difference", "reviewer@firm.in")
        unmatch(diff_id, "Accepted by mistake", "reviewer@firm.in")
        reject_match(acme_id, "Wrong invoice booked", "reviewer@firm.in")
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 18290.0)

        released_rows = [
            row
            for row in get_run_rows(run_id, {"page_size": 100})["rows"]
            if row.get("status") == "unmatched"
        ]
        diff_left_match = next(
            row["id"]
            for row in released_rows
            if any(record.get("reference") == "DIFF/001" for record in row.get("left", []))
        )
        diff_right_match = next(
            row["id"]
            for row in released_rows
            if any(record.get("reference") == "DIFF/001" for record in row.get("right", []))
        )
        open_exceptions = get_exceptions({"run_id": run_id, "status": "outstanding"})["exceptions"]
        by_match = {item["match_id"]: item for item in open_exceptions}
        left_exception = by_match[diff_left_match]
        right_exception = by_match[diff_right_match]
        self.assertEqual(left_exception["amount"], 2360.0)
        self.assertEqual(right_exception["amount"], 2400.0)

        update_exception(
            {"id": left_exception["id"], "status": "resolved", "reason": "Left side cleared"},
            "reviewer@firm.in",
        )
        # Resolving only the left side must keep the pair's 2,360 exposure,
        # not fall back to the right side's 2,400.
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 18290.0)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 18290.0)

        update_exception(
            {"id": left_exception["id"], "status": "reopened", "reason": "Reopened left side"},
            "reviewer@firm.in",
        )
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 18290.0)

        update_exception(
            {"id": right_exception["id"], "status": "resolved", "reason": "Right side cleared"},
            "reviewer@firm.in",
        )
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 18290.0)

        update_exception(
            {"id": left_exception["id"], "status": "resolved", "reason": "Left side cleared"},
            "reviewer@firm.in",
        )
        # Both sides resolved: the pair's exposure comes off once.
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 15930.0)
        self.assertEqual(control_centre({})["metrics"]["unresolved_exception_value"], 15930.0)

        update_exception(
            {"id": right_exception["id"], "status": "reopened", "reason": "Reopened right side"},
            "reviewer@firm.in",
        )
        self.assertEqual(get_run(run_id)["totals"]["unresolved_amount"], 18290.0)


class TimestampPresentationRegressionTests(_ServiceCase):
    def test_db_stores_utc_and_api_and_workbooks_present_local_time(self) -> None:
        from apps.engine.db import (
            Client,
            Period,
            ReconAuditEvent,
            ReconException,
            ReconMatch,
            ReconRun,
            get_session,
        )
        from apps.engine.recon_report import export_reconciliation
        from apps.engine.recon_service import (
            accept_match,
            control_centre,
            get_match_detail,
            get_run,
            get_run_rows,
            run_audit,
        )
        from apps.engine.timestamps import as_local, iso_local

        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        self.add_row(gstr_file, "gstr_2b", _gstr_row())
        tally_file = self.add_file("Tally.xml", "tally")
        self.add_row(
            tally_file,
            "tally",
            _register_row(invoice_number="INV/001", amount=1200, taxable_value=1000),
        )
        run = self.run_workflow("gst_2b_purchase_register")
        row = get_run_rows(run["id"], {"status": "review"})["rows"][0]
        accept_match(row["id"], "Supplier confirmed the revised amount", "reviewer@firm.in")

        # First confirm the database itself was written with UTC wall time.
        session = get_session()
        try:
            stored = session.get(ReconRun, run["id"])
            self.assertIsNotNone(stored)
            self.assertIsNone(stored.created_at.tzinfo)
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            self.assertLess(abs((stored.created_at - now_utc).total_seconds()), 30)
        finally:
            session.close()

        # Pin every stored moment to the same UTC instant and verify every
        # presentation surface shows the same local clock, not the UTC clock.
        fixed_utc = datetime(2026, 12, 19, 5, 59, 18, tzinfo=timezone.utc)
        fixed_naive = fixed_utc.replace(tzinfo=None)
        expected_iso = iso_local(fixed_naive)
        expected_display = as_local(fixed_naive).strftime("%d-%b-%Y %H:%M")
        expected_seconds = as_local(fixed_naive).strftime("%d-%b-%Y %H:%M:%S")
        session = get_session()
        try:
            stored_period = session.get(Period, self.period["id"])
            stored_client = session.get(Client, self.client["id"])
            stored_period.created_at = datetime(2026, 12, 18, 0, 0, 0)
            stored_client.created_at = datetime(2026, 12, 18, 0, 0, 0)
            stored_run = session.get(ReconRun, run["id"])
            stored_run.created_at = fixed_naive
            stored_run.started_at = fixed_naive
            stored_run.completed_at = fixed_naive
            stored_run.updated_at = fixed_naive
            for match in session.query(ReconMatch).filter_by(run_id=run["id"]).all():
                match.created_at = fixed_naive
                match.updated_at = fixed_naive
                if match.decided_at is not None:
                    match.decided_at = fixed_naive
            for exception in session.query(ReconException).filter_by(run_id=run["id"]).all():
                exception.created_at = fixed_naive
                exception.updated_at = fixed_naive
                if exception.resolved_at is not None:
                    exception.resolved_at = fixed_naive
            for event in session.query(ReconAuditEvent).filter_by(run_id=run["id"]).all():
                event.created_at = fixed_naive
            session.commit()
        finally:
            session.close()

        payload = get_run(run["id"])
        self.assertEqual(payload["created_at"], expected_iso)
        self.assertEqual(payload["started_at"], expected_iso)
        self.assertEqual(payload["completed_at"], expected_iso)
        self.assertIn("+", expected_iso)
        self.assertNotEqual(expected_iso, "2026-12-19T05:59:18")

        rows = get_run_rows(run["id"], {"page_size": 50})["rows"]
        selected = next(item for item in rows if item["id"] == row["id"])
        self.assertEqual(selected["decided_at"], expected_iso)
        self.assertEqual(selected["created_at"], expected_iso)
        self.assertEqual(selected["exceptions"][0]["created_at"], expected_iso)
        self.assertEqual(selected["exceptions"][0]["resolved_at"], expected_iso)

        detail = get_match_detail(row["id"])
        self.assertEqual(detail["match"]["decided_at"], expected_iso)
        self.assertTrue(detail["audit"])
        self.assertTrue(all(event["created_at"] == expected_iso for event in detail["audit"]))
        audit = run_audit(run["id"])
        self.assertTrue(all(event["created_at"] == expected_iso for event in audit["events"]))

        def _header_row(sheet, marker: str) -> tuple[int, list]:
            for index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                if row and row[0] == marker:
                    return index, list(row)
            self.fail(f"{sheet.title} has no header row starting with {marker!r}")

        def _cell_under(sheet, header: str, column: int):
            header_index, headers = _header_row(sheet, "Exception ID" if sheet.title == "Exceptions & Variances" else "Event ID" if sheet.title == "Audit History" else "Match ID")
            return sheet.cell(header_index + 1, headers.index(header) + 1).value
        generated = control_centre({})["generated_at"]
        parsed_generated = datetime.fromisoformat(generated)
        self.assertIsNotNone(parsed_generated.tzinfo)
        self.assertEqual(parsed_generated.utcoffset(), as_local().utcoffset())

        with patch("apps.engine.recon_report.datetime", wraps=datetime) as clock:
            clock.now.return_value = fixed_utc
            exported = export_reconciliation(run["id"])
        book = load_workbook(exported["xlsx"], data_only=True)
        try:
            labels = _labels(book)
            self.assertEqual(labels["Run timestamp"], expected_display)
            self.assertEqual(labels["Generated"], expected_display)

            exceptions_sheet = book["Exceptions & Variances"]
            self.assertEqual(_cell_under(exceptions_sheet, "Created", 1), expected_display)
            self.assertEqual(_cell_under(exceptions_sheet, "Resolved", 1), expected_display)

            adjustments = book["Manual Adjustments"]
            self.assertEqual(_cell_under(adjustments, "Decided at", 1), expected_display)
            audit_sheet = book["Audit History"]
            self.assertEqual(_cell_under(audit_sheet, "Timestamp", 1), expected_seconds)
        finally:
            book.close()


class PackReconAdapterRegressionTests(_ServiceCase):
    def test_latest_pack_recon_reflects_latest_run_and_decisions(self) -> None:
        from apps.engine.recon_exports import (
            write_audit_summary,
            write_exceptions_workbook,
        )
        from apps.engine.recon_service import (
            accept_match,
            get_run_rows,
            latest_pack_recon,
            manual_match,
        )

        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        for row in (
            _gstr_row(invoice_number="ACME/26-27/0142", invoice_value=11800, taxable=10000, igst=1800),
            _gstr_row(
                gstin="29AABCU9603R1ZX",
                trade_name="Lakshmi Printers",
                invoice_number="DIFF/001",
                invoice_date="22-07-2026",
                invoice_value=2360,
                taxable=2000,
                igst=360,
            ),
            _gstr_row(
                invoice_number="ONLY2B/001",
                invoice_date="20-07-2026",
                invoice_value=590,
                taxable=500,
                igst=None,
            ),
        ):
            self.add_row(gstr_file, "gstr_2b", row)
        tally_file = self.add_file("Tally_July.xml", "tally")
        for row in (
            _register_row(
                invoice_number="ACME/26-27/0142",
                amount=11800,
                taxable_value=10000,
                igst=1800,
            ),
            _register_row(
                gstin="29AABCU9603R1ZX",
                party_name="Lakshmi Printers",
                invoice_number="DIFF/001",
                invoice_date="2026-07-22",
                amount=2400,
                taxable_value=2000,
                igst=None,
            ),
            _register_row(
                gstin="27AABCM1234A1Z2",
                party_name="Mehta Supplies",
                invoice_number="ONLYBOOKS/9",
                invoice_date="2026-07-25",
                amount=3540,
                taxable_value=3000,
                igst=None,
            ),
        ):
            self.add_row(tally_file, "tally", row)
        run = self.run_workflow("gst_2b_purchase_register")

        initial = latest_pack_recon(self.period["id"])
        self.assertIsNotNone(initial)
        assert initial is not None
        self.assertEqual(initial["run_id"], run["id"])
        self.assertEqual(initial["counts"]["matched"], 1)
        self.assertEqual(initial["counts"]["amount_mismatch"], 1)
        self.assertEqual(initial["counts"]["portal_only"], 1)
        self.assertEqual(initial["counts"]["books_only"], 1)
        self.assertEqual(initial["decisions"]["counts"]["undecided"], 3)

        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        diff_id = next(
            row["id"]
            for row in rows
            if any(record.get("reference") == "DIFF/001" for record in row.get("left", []))
            and any(record.get("reference") == "DIFF/001" for record in row.get("right", []))
        )
        accept_match(diff_id, "Supplier confirmed rate difference", "reviewer@firm.in")
        after_accept = latest_pack_recon(self.period["id"])
        assert after_accept is not None
        self.assertEqual(after_accept["decisions"]["counts"]["accepted"], 1)
        diff_row = next(
            item for item in after_accept["rows"] if item["status"] == "amount_mismatch"
        )
        self.assertEqual(diff_row["decision"], "accepted")
        self.assertEqual(diff_row["decision_by"], "reviewer@firm.in")
        self.assertIn("+", diff_row["decision_at"])
        self.assertEqual(diff_row["decision_reason"], "Supplier confirmed rate difference")

        open_rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        left_id = next(
            record["row_id"]
            for row in open_rows
            for record in row.get("left", [])
            if record.get("reference") == "ONLY2B/001"
        )
        right_id = next(
            record["row_id"]
            for row in open_rows
            for record in row.get("right", [])
            if record.get("reference") == "ONLYBOOKS/9"
        )
        manual_match(
            {
                "run_id": run["id"],
                "left_ids": [left_id],
                "right_ids": [right_id],
                "reason": "Supplier set-off agreed",
            },
            "reviewer@firm.in",
        )
        after_manual = latest_pack_recon(self.period["id"])
        assert after_manual is not None
        self.assertEqual(after_manual["run_id"], run["id"])
        self.assertEqual(after_manual["counts"]["matched"], 2)
        self.assertEqual(after_manual["counts"]["portal_only"], 0)
        self.assertEqual(after_manual["counts"]["books_only"], 0)
        self.assertEqual(after_manual["decisions"]["counts"]["accepted"], 1)
        self.assertEqual(after_manual["decisions"]["counts"]["undecided"], 0)
        self.assertIn("workflow_id", after_manual)

        with tempfile.TemporaryDirectory() as tmp:
            path = write_exceptions_workbook(
                Path(tmp) / "Exceptions_Only.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=after_manual,
            )
            book = load_workbook(path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Exceptions"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertNotIn("ONLY2B/001", blob)
            self.assertNotIn("ONLYBOOKS/9", blob)
            self.assertIn("DIFF/001", blob)
            self.assertIn("Accepted", blob)
            self.assertNotIn("Not decided", blob)

            summary_path = write_audit_summary(
                Path(tmp) / "Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=after_manual,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Supplier confirmed rate difference", blob)

        # Without any completed run the caller keeps the legacy block.
        other_client = __import__("apps.engine.clients", fromlist=["create_client"]).create_client("Empty")
        empty_period = __import__("apps.engine.periods", fromlist=["create_period"]).create_period(
            other_client["id"], "Jul 2026"
        )
        self.assertIsNone(latest_pack_recon(empty_period["id"]))


if __name__ == "__main__":
    unittest.main()
