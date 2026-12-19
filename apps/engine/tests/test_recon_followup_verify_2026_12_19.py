"""Follow-up regressions from the independent verification (19 Dec 2026).

Covers mixed-currency state through the monthly-pack adapter and legacy
exports, manual per-file currency overrides in reconciliation datasets/engine,
and common currency symbol/name normalisation.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.tests.test_recon_regressions_2026_12_19 import (
    _ServiceCase,
    _gstr_row,
    _invoice_row,
    _register_row,
)


def _cover_pairs(sheet) -> dict:
    pairs = {}
    for row in sheet.iter_rows(values_only=True):
        if row and row[0] is not None:
            pairs[str(row[0]).strip()] = row[1] if len(row) > 1 else None
    return pairs


class MixedCurrencyPackAdapterRegressionTests(_ServiceCase):
    def _mixed_run(self) -> int:
        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        self.add_row(
            gstr_file,
            "gstr_2b",
            _gstr_row(invoice_value=11800, taxable=10000, igst=1800),
        )
        invoice_file = self.add_file("Tax_Invoice_AcmeUSD.pdf", "invoice")
        self.add_row(
            invoice_file,
            "invoice",
            _invoice_row(
                invoice_value=11800,
                taxable_value=10000,
                igst=1800,
                currency="USD",
            ),
        )
        run = self.run_workflow("gst_2b_invoices")
        self.assertTrue(run["totals"]["mixed_currencies"])
        return run["id"]

    def test_adapter_carries_mixed_state_and_currency_mismatch_status(self) -> None:
        from apps.engine.recon_service import latest_pack_recon

        run_id = self._mixed_run()
        block = latest_pack_recon(self.period["id"])
        self.assertIsNotNone(block)
        assert block is not None
        self.assertEqual(block["run_id"], run_id)
        self.assertTrue(block["mixed_currencies"])
        totals = block["totals"]
        self.assertTrue(totals["mixed_currencies"])
        for key in (
            "portal_total",
            "books_total",
            "gap",
            "credit_at_risk",
            "unsupported_credit",
            "same_bill_total",
            "credit_note_total",
        ):
            self.assertIsNone(totals[key], key)
        self.assertEqual(totals["by_currency"]["INR"]["left_amount"], 11800.0)
        self.assertEqual(totals["by_currency"]["USD"]["right_amount"], 11800.0)
        self.assertEqual(block["counts"]["currency_mismatch"], 1)
        mismatch_row = next(
            row for row in block["rows"] if row["status"] == "currency_mismatch"
        )
        self.assertIn("currencies differ", mismatch_row["reason"].lower())
        self.assertTrue(mismatch_row["needs_decision"])
        self.assertEqual(block["decisions"]["counts"]["exceptions"], 1)
        self.assertEqual(block["decisions"]["counts"]["undecided"], 1)
        self.assertEqual(block["decisions"]["money"]["undecided"], 11800.0)

    def test_legacy_exports_and_master_grid_do_not_combine_mixed_currencies(self) -> None:
        from apps.engine.pack.recon_xlsx import write_master_grid
        from apps.engine.recon_exports import (
            write_audit_summary,
            write_exceptions_workbook,
        )
        from apps.engine.recon_service import latest_pack_recon

        self._mixed_run()
        block = latest_pack_recon(self.period["id"])
        assert block is not None
        combined_marker = "Not combined (mixed currencies)"
        with tempfile.TemporaryDirectory() as tmp:
            summary_path = write_audit_summary(
                Path(tmp) / "Reconciliation_Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=block,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                pairs = _cover_pairs(book["Summary"])
                for label in (
                    "On the portal (2B)",
                    "In the books",
                    "Difference",
                    "Credit at risk (portal only)",
                    "Credit claimed without support (books only)",
                    "Credit notes (kept separate)",
                    "Same bill from another source (not extra credit)",
                ):
                    self.assertEqual(pairs[label], combined_marker, label)
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
                self.assertIn("Currencies were not converted", blob)
                self.assertIn("Currency mismatch", blob)
            finally:
                book.close()

            exceptions_path = write_exceptions_workbook(
                Path(tmp) / "Exceptions_Only.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=block,
            )
            book = load_workbook(exceptions_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Exceptions"].iter_rows(values_only=True)
                )
                self.assertIn("Currency mismatch 1", blob)
                self.assertIn("Currencies were not converted", blob)
                self.assertNotIn("Likely (confirm) 1", blob)
            finally:
                book.close()

            grid_path = write_master_grid(Path(tmp) / "master.xlsx", block)
            book = load_workbook(grid_path, data_only=True)
            try:
                pairs = _cover_pairs(book["Cover"])
                self.assertEqual(pairs["On the portal (2B)"], combined_marker)
                self.assertEqual(pairs["In the books"], combined_marker)
                self.assertEqual(pairs["Difference"], combined_marker)
            finally:
                book.close()


class CurrencyOverrideRegressionTests(_ServiceCase):
    def _seed_invoice_and_tally(self) -> tuple[int, int]:
        invoice_file = self.add_file("Tax_Invoice_Acme.pdf", "invoice")
        self.add_row(
            invoice_file,
            "invoice",
            _invoice_row(
                invoice_number="INV/001",
                invoice_value=11800,
                taxable_value=10000,
                igst=1800,
                currency="INR",
            ),
        )
        tally_file = self.add_file("Tally_July.xml", "tally")
        self.add_row(
            tally_file,
            "tally",
            _register_row(
                invoice_number="INV/001",
                amount=11800,
                taxable_value=10000,
                igst=1800,
            ),
        )
        return invoice_file, tally_file

    def test_manual_usd_override_makes_run_mixed_and_blocks_currency_match(self) -> None:
        from apps.engine.dump import set_file_currency
        from apps.engine.recon_service import get_run, get_run_rows, latest_pack_recon

        _invoice_file, tally_file = self._seed_invoice_and_tally()
        updated = set_file_currency(tally_file, "USD")
        self.assertEqual(updated["currency_override"], "USD")
        self.assertEqual(updated["currency_code"], "USD")

        run = self.run_workflow("invoices_purchase_register")
        totals = run["totals"]
        self.assertTrue(totals["mixed_currencies"])
        self.assertIsNone(totals["left_amount"])
        self.assertIsNone(totals["right_amount"])
        self.assertIsNone(totals["records_amount_total"])
        self.assertEqual(totals["by_currency"]["INR"]["left_amount"], 11800.0)
        self.assertEqual(totals["by_currency"]["USD"]["right_amount"], 11800.0)
        self.assertEqual(run["counts"]["matched"], 0)
        rows = get_run_rows(run["id"], {"page_size": 50})["rows"]
        self.assertEqual(rows[0]["left"][0]["currency"], "INR")
        self.assertEqual(rows[0]["right"][0]["currency"], "USD")
        self.assertEqual(rows[0]["reason_code"], "currency_mismatch")

        block = latest_pack_recon(self.period["id"])
        assert block is not None
        self.assertTrue(block["mixed_currencies"])
        self.assertIsNone(block["totals"]["portal_total"])
        self.assertEqual(block["counts"]["currency_mismatch"], 1)

        # Same-currency override still works and returns to one INR bucket.
        set_file_currency(tally_file, "INR")
        second = self.run_workflow("invoices_purchase_register")
        self.assertFalse(second["totals"]["mixed_currencies"])
        self.assertEqual(list(second["totals"]["by_currency"]), ["INR"])
        self.assertEqual(second["totals"]["left_amount"], 11800.0)
        self.assertEqual(second["totals"]["right_amount"], 11800.0)
        self.assertEqual(second["counts"]["matched"], 1)
        stored = get_run(second["id"])
        self.assertEqual(stored["totals"]["records_amount_total"], 23600.0)

    def test_legacy_engine_honours_file_currency_override(self) -> None:
        from apps.engine.dump import set_file_currency
        from apps.engine.recon_workflows import run_reconciliation

        invoice_file, tally_file = self._seed_invoice_and_tally()
        set_file_currency(tally_file, "USD")
        result = run_reconciliation(self.period["id"], "invoices_purchase_register")
        self.assertTrue(result["available"])
        right = result["rows"][0]["right"]
        left = result["rows"][0]["left"]
        self.assertEqual(left["currency"], "INR")
        self.assertEqual(right["currency"], "USD")
        self.assertEqual(result["rows"][0]["status"], "review_required")
        self.assertEqual(result["rows"][0]["reason_code"], "currency_differs")


class OneSidedPackDecisionRegressionTests(_ServiceCase):
    def _one_sided_run(self) -> int:
        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        self.add_row(
            gstr_file,
            "gstr_2b",
            _gstr_row(
                invoice_number="ACME/26-27/0142",
                invoice_value=11800,
                taxable=10000,
                igst=1800,
            ),
        )
        self.add_row(
            gstr_file,
            "gstr_2b",
            _gstr_row(
                invoice_number="ONLY2B/001",
                invoice_date="20-07-2026",
                invoice_value=590,
                taxable=500,
                igst=None,
            ),
        )
        tally_file = self.add_file("Tally_July.xml", "tally")
        self.add_row(
            tally_file,
            "tally",
            _register_row(
                invoice_number="ACME/26-27/0142",
                amount=11800,
                taxable_value=10000,
                igst=1800,
            ),
        )
        self.add_row(
            tally_file,
            "tally",
            _register_row(
                gstin="27AABCM1234A1Z2",
                party_name="Mehta Supplies",
                invoice_number="ONLYBOOKS/9",
                invoice_date="2026-07-25",
                amount=3540,
                taxable_value=3000,
                igst=None,
            ),
        )
        return self.run_workflow("gst_2b_purchase_register")["id"]

    def _rows(self, block: dict) -> dict[str, dict]:
        by_invoice = {}
        for row in block["rows"]:
            ref = row.get("invoice_2b") or row.get("invoice_books")
            by_invoice[ref] = row
        return by_invoice

    def _exception_ids(self, run_id: int, match_id: int) -> list[int]:
        from apps.engine.recon_service import get_exceptions

        return [
            item["id"]
            for item in get_exceptions({"run_id": run_id})["exceptions"]
            if item.get("match_id") == match_id
        ]

    def _match_id(self, run_id: int, side: str, reference: str) -> int:
        from apps.engine.recon_service import get_run_rows

        for row in get_run_rows(run_id, {"page_size": 100})["rows"]:
            if any(
                record.get("reference") == reference
                for record in row.get(side, [])
            ):
                return row["id"]
        raise AssertionError(f"no match for {side} {reference}")

    def test_one_sided_reject_and_note_surface_in_pack_and_exports(self) -> None:
        from apps.engine.recon_service import (
            add_exception_note,
            add_match_note,
            latest_pack_recon,
            update_exception,
        )
        from apps.engine.recon_exports import (
            write_audit_summary,
            write_exceptions_workbook,
        )

        run_id = self._one_sided_run()
        initial = latest_pack_recon(self.period["id"])
        assert initial is not None
        initial_rows = self._rows(initial)
        self.assertEqual(initial_rows["ONLY2B/001"]["decision"], "")
        self.assertEqual(initial_rows["ONLYBOOKS/9"]["decision"], "")
        self.assertEqual(initial["decisions"]["counts"]["undecided"], 2)

        only2b_match = self._match_id(run_id, "left", "ONLY2B/001")
        reject_reason = "Something else Wrong invoice"
        update_exception(
            {
                "id": self._exception_ids(run_id, only2b_match)[0],
                "status": "open",
                "reason": reject_reason,
            },
            "local user",
        )
        after_reject = latest_pack_recon(self.period["id"])
        assert after_reject is not None
        rows = self._rows(after_reject)
        self.assertEqual(rows["ONLY2B/001"]["decision"], "rejected")
        self.assertEqual(rows["ONLY2B/001"]["decision_label"], "Rejected")
        self.assertEqual(rows["ONLY2B/001"]["decision_reason"], reject_reason)
        self.assertEqual(rows["ONLY2B/001"]["decision_by"], "local user")
        self.assertIn("+", rows["ONLY2B/001"]["decision_at"])
        self.assertEqual(rows["ONLYBOOKS/9"]["decision"], "")
        self.assertEqual(after_reject["decisions"]["counts"]["rejected"], 1)
        self.assertEqual(after_reject["decisions"]["counts"]["undecided"], 1)
        self.assertEqual(after_reject["decisions"]["money"]["rejected"], 590.0)
        self.assertEqual(after_reject["decisions"]["money"]["undecided"], 3540.0)

        onlybooks_match = self._match_id(run_id, "right", "ONLYBOOKS/9")
        onlybooks_exceptions = self._exception_ids(run_id, onlybooks_match)
        self.assertEqual(len(onlybooks_exceptions), 2)
        note_reason = "Supplier has not filed Chase supplier note"
        add_match_note({"match_id": onlybooks_match, "note": note_reason}, "local user")
        add_exception_note(
            {"exception_id": onlybooks_exceptions[0], "note": note_reason},
            "local user",
        )
        after_note = latest_pack_recon(self.period["id"])
        assert after_note is not None
        rows = self._rows(after_note)
        self.assertEqual(rows["ONLYBOOKS/9"]["decision"], "noted")
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_label"], "Noted")
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_reason"], note_reason)
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_by"], "local user")
        self.assertIn("+", rows["ONLYBOOKS/9"]["decision_at"])
        self.assertEqual(rows["ONLY2B/001"]["decision"], "rejected")
        self.assertEqual(after_note["decisions"]["counts"]["rejected"], 1)
        self.assertEqual(after_note["decisions"]["counts"]["noted"], 1)
        self.assertEqual(after_note["decisions"]["counts"]["undecided"], 0)
        self.assertEqual(after_note["decisions"]["money"]["noted"], 3540.0)

        with tempfile.TemporaryDirectory() as tmp:
            exceptions_path = write_exceptions_workbook(
                Path(tmp) / "Exceptions_Only.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=after_note,
            )
            book = load_workbook(exceptions_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Exceptions"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Rejected", blob)
            self.assertIn(reject_reason, blob)
            self.assertIn("Noted", blob)
            self.assertIn(note_reason, blob)
            self.assertNotIn("Not decided", blob)

            summary_path = write_audit_summary(
                Path(tmp) / "Reconciliation_Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=after_note,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                summary_blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Rows rejected", summary_blob)
            self.assertIn("Rows noted", summary_blob)
            self.assertIn(reject_reason, summary_blob)
            self.assertIn(note_reason, summary_blob)

    def test_one_sided_resolved_is_accepted_and_clear_or_reopen_is_undecided(self) -> None:
        from apps.engine.recon_exports import (
            write_audit_summary,
            write_exceptions_workbook,
        )
        from apps.engine.recon_service import (
            get_exceptions,
            latest_pack_recon,
            update_exception,
        )

        run_id = self._one_sided_run()
        match_id = self._match_id(run_id, "right", "ONLYBOOKS/9")
        exception_ids = self._exception_ids(run_id, match_id)
        accept_reason = "Something else Accepted in the monthly pack"
        for exception_id in exception_ids:
            update_exception(
                {
                    "id": exception_id,
                    "status": "resolved",
                    "reason": accept_reason,
                },
                "local user",
            )
        accepted = latest_pack_recon(self.period["id"])
        assert accepted is not None
        rows = self._rows(accepted)
        self.assertEqual(rows["ONLYBOOKS/9"]["decision"], "accepted")
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_label"], "Accepted")
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_reason"], accept_reason)
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_by"], "local user")
        self.assertIn("+", rows["ONLYBOOKS/9"]["decision_at"])
        self.assertEqual(accepted["decisions"]["counts"]["accepted"], 1)
        self.assertEqual(accepted["decisions"]["counts"]["undecided"], 1)
        self.assertEqual(accepted["decisions"]["money"]["accepted"], 3540.0)

        with tempfile.TemporaryDirectory() as tmp:
            exceptions_path = write_exceptions_workbook(
                Path(tmp) / "Exceptions_Only.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=accepted,
            )
            book = load_workbook(exceptions_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Exceptions"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("ONLYBOOKS/9", blob)
            self.assertIn("Accepted", blob)
            self.assertIn(accept_reason, blob)

            summary_path = write_audit_summary(
                Path(tmp) / "Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=accepted,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                summary_blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Accepted", summary_blob)
            self.assertIn(accept_reason, summary_blob)

        for exception_id in exception_ids:
            update_exception(
                {
                    "id": exception_id,
                    "status": "reopened",
                    "reason": "Decision cleared in the monthly pack.",
                },
                "local user",
            )
        cleared = latest_pack_recon(self.period["id"])
        assert cleared is not None
        rows = self._rows(cleared)
        self.assertEqual(rows["ONLYBOOKS/9"]["decision"], "")
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_label"], "Not decided")
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_reason"], "")
        self.assertEqual(cleared["decisions"]["counts"]["accepted"], 0)
        self.assertEqual(cleared["decisions"]["counts"]["rejected"], 0)
        self.assertEqual(cleared["decisions"]["counts"]["undecided"], 2)

        # A manual Recon Centre reopen after acceptance is also undecided,
        # not falsely labelled rejected.
        for exception_id in exception_ids:
            update_exception(
                {
                    "id": exception_id,
                    "status": "resolved",
                    "reason": accept_reason,
                },
                "local user",
            )
        reopened_current = get_exceptions({"run_id": run_id})["exceptions"]
        first = next(
            item for item in reopened_current if item["id"] == exception_ids[0]
        )
        self.assertEqual(first["status"], "resolved")
        update_exception(
            {
                "id": exception_ids[0],
                "status": "reopened",
                "reason": "Rechecking supplier documents",
            },
            "reviewer@firm.in",
        )
        after_reopen = latest_pack_recon(self.period["id"])
        assert after_reopen is not None
        rows = self._rows(after_reopen)
        self.assertEqual(rows["ONLYBOOKS/9"]["decision"], "")
        self.assertEqual(rows["ONLYBOOKS/9"]["decision_label"], "Not decided")
        self.assertEqual(after_reopen["decisions"]["counts"]["accepted"], 0)
        self.assertEqual(after_reopen["decisions"]["counts"]["rejected"], 0)
        self.assertEqual(after_reopen["decisions"]["counts"]["undecided"], 2)

    def test_record_pack_marker_contract_and_marker_overrides(self) -> None:
        from apps.engine.recon_exports import (
            write_audit_summary,
            write_exceptions_workbook,
        )
        from apps.engine.recon_service import (
            get_exceptions,
            get_run,
            get_run_rows,
            latest_pack_recon,
            record_pack_marker,
            update_exception,
        )

        run_id = self._one_sided_run()
        match_id = self._match_id(run_id, "left", "ONLY2B/001")
        before = get_run(run_id)
        before_counts = dict(before["counts"])
        before_totals = {
            key: before["totals"].get(key)
            for key in (
                "unresolved_amount",
                "records_processed",
                "matched_records",
                "open_exceptions",
                "total_exceptions",
            )
        }

        accepted_result = record_pack_marker(
            {
                "match_id": match_id,
                "action": "pack_decision_accepted",
            },
            "partner@firm.in",
        )
        self.assertEqual(
            accepted_result,
            {
                "ok": True,
                "match_id": match_id,
                "action": "pack_decision_accepted",
            },
        )
        after_marker = get_run(run_id)
        self.assertEqual(after_marker["counts"], before_counts)
        self.assertEqual(
            {
                key: after_marker["totals"].get(key)
                for key in before_totals
            },
            before_totals,
        )
        run_row = next(
            row
            for row in get_run_rows(run_id, {"page_size": 100})["rows"]
            if row["id"] == match_id
        )
        self.assertEqual(run_row["status"], "unmatched")

        accepted = latest_pack_recon(self.period["id"])
        assert accepted is not None
        rows = self._rows(accepted)
        self.assertEqual(rows["ONLY2B/001"]["decision"], "accepted")
        self.assertEqual(rows["ONLY2B/001"]["decision_label"], "Accepted")
        self.assertEqual(
            rows["ONLY2B/001"]["decision_reason"],
            "Accepted in the monthly pack.",
        )
        self.assertEqual(rows["ONLY2B/001"]["decision_by"], "partner@firm.in")
        self.assertIn("+", rows["ONLY2B/001"]["decision_at"])
        self.assertEqual(accepted["decisions"]["counts"]["accepted"], 1)
        self.assertEqual(accepted["decisions"]["counts"]["undecided"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            exceptions_path = write_exceptions_workbook(
                Path(tmp) / "Exceptions_Only.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=accepted,
            )
            book = load_workbook(exceptions_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Exceptions"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("ONLY2B/001", blob)
            self.assertIn("Accepted in the monthly pack.", blob)

            summary_path = write_audit_summary(
                Path(tmp) / "Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=accepted,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                summary_blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Accepted in the monthly pack.", summary_blob)

        # A reject marker after an accepted marker overrides the earlier
        # marker even though the exception is still open.
        rejected_result = record_pack_marker(
            {
                "match_id": match_id,
                "action": "pack_decision_rejected",
                "reason": "Marker rejected after accept",
            },
            "partner@firm.in",
        )
        self.assertEqual(rejected_result["action"], "pack_decision_rejected")
        rejected = latest_pack_recon(self.period["id"])
        assert rejected is not None
        rows = self._rows(rejected)
        self.assertEqual(rows["ONLY2B/001"]["decision"], "rejected")
        self.assertEqual(rows["ONLY2B/001"]["decision_label"], "Rejected")
        self.assertEqual(
            rows["ONLY2B/001"]["decision_reason"],
            "Marker rejected after accept",
        )
        self.assertEqual(rejected["decisions"]["counts"]["rejected"], 1)
        self.assertEqual(rejected["decisions"]["counts"]["accepted"], 0)

        # Default rejected reason applies when no reason is supplied.
        record_pack_marker(
            {"match_id": match_id, "action": "pack_decision_rejected"},
            "partner@firm.in",
        )
        default_rejected = latest_pack_recon(self.period["id"])
        assert default_rejected is not None
        self.assertEqual(
            self._rows(default_rejected)["ONLY2B/001"]["decision_reason"],
            "Rejected in the monthly pack.",
        )

        # A cleared marker overrides resolved/open state and returns undecided.
        cleared_result = record_pack_marker(
            {
                "match_id": match_id,
                "action": "pack_decision_cleared",
            },
            "partner@firm.in",
        )
        self.assertEqual(cleared_result["action"], "pack_decision_cleared")
        cleared = latest_pack_recon(self.period["id"])
        assert cleared is not None
        rows = self._rows(cleared)
        self.assertEqual(rows["ONLY2B/001"]["decision"], "")
        self.assertEqual(rows["ONLY2B/001"]["decision_label"], "Not decided")
        self.assertEqual(rows["ONLY2B/001"]["decision_reason"], "")
        self.assertEqual(cleared["decisions"]["counts"]["rejected"], 0)
        self.assertEqual(cleared["decisions"]["counts"]["undecided"], 2)

        # A newer ordinary audit event after a marker wins over that marker.
        record_pack_marker(
            {
                "match_id": match_id,
                "action": "pack_decision_accepted",
                "reason": "Marker accepted before resolve",
            },
            "partner@firm.in",
        )
        open_exception = next(
            item
            for item in get_exceptions({"run_id": run_id})["exceptions"]
            if item["match_id"] == match_id and item["status"] in {"open", "reopened"}
        )
        update_exception(
            {
                "id": open_exception["id"],
                "status": "resolved",
                "reason": "Ordinary resolve after marker",
            },
            "reviewer@firm.in",
        )
        after_resolve = latest_pack_recon(self.period["id"])
        assert after_resolve is not None
        row = self._rows(after_resolve)["ONLY2B/001"]
        self.assertEqual(row["decision"], "accepted")
        self.assertEqual(row["decision_reason"], "Ordinary resolve after marker")
        self.assertEqual(row["decision_by"], "reviewer@firm.in")

        # A later cleared marker overrides that resolved state again.
        record_pack_marker(
            {
                "match_id": match_id,
                "action": "pack_decision_cleared",
                "reason": "Marker cleared after resolve",
            },
            "partner@firm.in",
        )
        after_clear = latest_pack_recon(self.period["id"])
        assert after_clear is not None
        row = self._rows(after_clear)["ONLY2B/001"]
        self.assertEqual(row["decision"], "")
        self.assertEqual(row["decision_reason"], "")
        self.assertEqual(after_clear["decisions"]["counts"]["accepted"], 0)

    def test_record_pack_marker_validates_action_and_live_match(self) -> None:
        from apps.engine.recon_service import get_run, record_pack_marker

        run_id = self._one_sided_run()
        match_id = self._match_id(run_id, "left", "ONLY2B/001")
        before = get_run(run_id)
        with self.assertRaises(ValueError):
            record_pack_marker(
                {"match_id": match_id, "action": "not_a_marker", "reason": "x"},
                "partner@firm.in",
            )
        with self.assertRaises(ValueError):
            record_pack_marker(
                {"action": "pack_decision_cleared", "reason": "x"},
                "partner@firm.in",
            )
        with self.assertRaises(ValueError):
            record_pack_marker(
                {
                    "match_id": 999999,
                    "action": "pack_decision_accepted",
                    "reason": "x",
                },
                "partner@firm.in",
            )
        after = get_run(run_id)
        self.assertEqual(after["audit_count"], before["audit_count"])
        self.assertEqual(after["counts"], before["counts"])


class PairAndMatchedDecisionPresentationRegressionTests(_ServiceCase):
    def _run(self) -> tuple[int, dict[str, dict]]:
        from apps.engine.recon_service import get_run_rows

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
        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        ids = {}
        for row in rows:
            left_refs = [r.get("reference") for r in row.get("left", [])]
            right_refs = [r.get("reference") for r in row.get("right", [])]
            refs = set(left_refs + right_refs)
            if "ACME/26-27/0142" in refs:
                ids["acme"] = row["id"]
            if "DIFF/001" in refs:
                ids["diff"] = row["id"]
        return run["id"], ids

    @staticmethod
    def _rows(block: dict) -> list[dict]:
        return list(block["rows"])

    def test_rejected_pair_released_rows_inherit_rejected_decision_and_reason(self) -> None:
        from apps.engine.recon_service import latest_pack_recon, reject_match
        from apps.engine.recon_exports import (
            write_audit_summary,
            write_exceptions_workbook,
        )

        run_id, ids = self._run()
        reason = "Wrong invoice booked pack rejects pair"
        reject_match(ids["diff"], reason, "local user")
        block = latest_pack_recon(self.period["id"])
        assert block is not None
        released = [
            row
            for row in self._rows(block)
            if row["status"] in {"portal_only", "books_only"}
            and "DIFF/001" in (row["invoice_2b"], row["invoice_books"])
        ]
        self.assertEqual(len(released), 2)
        for row in released:
            self.assertEqual(row["decision"], "rejected")
            self.assertEqual(row["decision_label"], "Rejected")
            self.assertEqual(row["decision_reason"], reason)
            self.assertEqual(row["decision_by"], "local user")
            self.assertIn("+", row["decision_at"])
        self.assertEqual(block["decisions"]["counts"]["rejected"], 2)
        self.assertEqual(block["decisions"]["counts"]["undecided"], 2)
        self.assertEqual(block["counts"]["matched"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            exceptions_path = write_exceptions_workbook(
                Path(tmp) / "Exceptions_Only.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=block,
            )
            book = load_workbook(exceptions_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Exceptions"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Rejected", blob)
            self.assertIn(reason, blob)

            summary_path = write_audit_summary(
                Path(tmp) / "Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=block,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                pairs = _cover_pairs(book["Summary"])
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertEqual(int(pairs["Rows rejected"]), 2)
            self.assertEqual(int(pairs["Still to decide"]), 2)
            self.assertIn(reason, blob)

    def test_accepting_matched_row_stays_matched_and_clear_releases_undecided(self) -> None:
        from apps.engine.recon_service import (
            accept_match,
            latest_pack_recon,
            unmatch,
        )
        from apps.engine.recon_exports import write_audit_summary

        run_id, ids = self._run()
        initial = latest_pack_recon(self.period["id"])
        assert initial is not None
        initial_exceptions = initial["decisions"]["counts"]["exceptions"]
        accept_match(ids["acme"], "Matched pack accept", "local user")
        accepted = latest_pack_recon(self.period["id"])
        assert accepted is not None
        acme_row = next(
            row
            for row in self._rows(accepted)
            if row["invoice_2b"] == "ACME/26-27/0142"
            and row["invoice_books"] == "ACME/26-27/0142"
        )
        self.assertEqual(acme_row["status"], "matched")
        self.assertEqual(acme_row["decision"], "accepted")
        self.assertEqual(acme_row["decision_label"], "Accepted")
        self.assertEqual(acme_row["decision_reason"], "Matched pack accept")
        self.assertEqual(accepted["counts"]["matched"], 1)
        self.assertEqual(accepted["counts"]["likely"], 0)
        self.assertEqual(accepted["counts"]["amount_mismatch"], 1)
        self.assertEqual(accepted["decisions"]["counts"]["exceptions"], initial_exceptions)
        self.assertEqual(accepted["decisions"]["counts"]["accepted"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            summary_path = write_audit_summary(
                Path(tmp) / "Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=accepted,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Matched pack accept", blob)
            self.assertNotIn("Likely (confirm) 1", blob)

        unmatch(ids["acme"], "Decision cleared in the monthly pack.", "local user")
        cleared = latest_pack_recon(self.period["id"])
        assert cleared is not None
        released = [
            row
            for row in self._rows(cleared)
            if row["status"] in {"portal_only", "books_only"}
            and "ACME/26-27/0142" in (row["invoice_2b"], row["invoice_books"])
        ]
        self.assertEqual(len(released), 2)
        for row in released:
            self.assertEqual(row["decision"], "")
            self.assertEqual(row["decision_label"], "Not decided")
            self.assertEqual(row["decision_reason"], "")
        self.assertEqual(cleared["decisions"]["counts"]["accepted"], 0)
        self.assertEqual(cleared["counts"]["matched"], 0)

    def test_matched_row_note_surfaces_as_noted_without_new_exception(self) -> None:
        from apps.engine.recon_service import add_match_note, latest_pack_recon
        from apps.engine.recon_exports import (
            write_audit_summary,
            write_exceptions_workbook,
        )

        run_id, ids = self._run()
        initial = latest_pack_recon(self.period["id"])
        assert initial is not None
        note = "Matched pack note text"
        add_match_note({"match_id": ids["acme"], "note": note}, "local user")
        noted = latest_pack_recon(self.period["id"])
        assert noted is not None
        acme_row = next(
            row
            for row in self._rows(noted)
            if row["invoice_2b"] == "ACME/26-27/0142"
            and row["invoice_books"] == "ACME/26-27/0142"
        )
        self.assertEqual(acme_row["status"], "matched")
        self.assertEqual(acme_row["decision"], "noted")
        self.assertEqual(acme_row["decision_label"], "Noted")
        self.assertEqual(acme_row["decision_reason"], note)
        self.assertEqual(acme_row["decision_by"], "local user")
        self.assertIn("+", acme_row["decision_at"])
        self.assertEqual(noted["counts"]["matched"], 1)
        self.assertEqual(noted["decisions"]["counts"]["exceptions"], initial["decisions"]["counts"]["exceptions"])
        self.assertEqual(noted["decisions"]["counts"]["noted"], 1)

        with tempfile.TemporaryDirectory() as tmp:
            summary_path = write_audit_summary(
                Path(tmp) / "Summary.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=noted,
            )
            book = load_workbook(summary_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Summary"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            self.assertIn("Noted", blob)
            self.assertIn(note, blob)

            exceptions_path = write_exceptions_workbook(
                Path(tmp) / "Exceptions_Only.xlsx",
                client_name="Acme",
                period_label="Jul 2026",
                recon=noted,
            )
            book = load_workbook(exceptions_path, data_only=True)
            try:
                blob = "\n".join(
                    " ".join(str(cell) for cell in row if cell is not None)
                    for row in book["Exceptions"].iter_rows(values_only=True)
                )
            finally:
                book.close()
            # Clean matched rows remain outside "Exceptions only".
            self.assertNotIn("ACME/26-27/0142", blob)


class CurrencyNormalizerFormRegressionTests(unittest.TestCase):
    def test_common_symbols_and_names(self) -> None:
        from apps.engine.recon_engine import normalize_currency
        from apps.engine.recon_parsing import normalize_currency_value

        expected = {
            "US$": "USD",
            "US $": "USD",
            "USD": "USD",
            "US Dollar": "USD",
            "US Dollars": "USD",
            "U.S. Dollar": "USD",
            "Hong Kong Dollar": "HKD",
            "Hong Kong Dollars": "HKD",
            "Hong Kong $": "HKD",
            "Singapore Dollar": "SGD",
            "Singapore Dollars": "SGD",
            "Singapore $": "SGD",
            "Canadian Dollar": "CAD",
            "$": "USD",
            "$11,800": "USD",
            "Indian Rupees": "INR",
            "Indian Rupee": "INR",
            "Rupee": "INR",
            "Rupees": "INR",
            "INR": "INR",
            "₹": "INR",
            "₹11,800": "INR",
            "Rs.": "INR",
            "Rs": "INR",
            "Rs. 1,180": "INR",
            "INR (Rs.)": "INR",
            "unknown": "INR",
            "N/A": "INR",
            "UNK": "INR",
            "": "INR",
            "XYZ": "XYZ",
        }
        for raw, code in expected.items():
            self.assertEqual(normalize_currency_value(raw), code, raw)
            self.assertEqual(normalize_currency(raw), code, raw)

    def test_engine_normalises_equivalent_forms_without_false_mixed_flag(self) -> None:
        from apps.engine.recon_engine import match_records

        def row(amount, currency):
            return {
                "gstin": "27AAPFU0939F1ZV",
                "invoice_number": "INV/001",
                "invoice_date": "12-07-2026",
                "invoice_value": amount,
                "taxable": amount,
                "trade_name": "Acme",
                "currency": currency,
                "source": "x",
            }

        for left_currency, right_currency, expected_code in (
            ("US$", "USD", "USD"),
            ("US Dollar", "USD", "USD"),
            ("$", "USD", "USD"),
            ("Indian Rupees", "INR", "INR"),
            ("₹", "INR", "INR"),
            ("Hong Kong Dollar", "HKD", "HKD"),
            ("Hong Kong Dollars", "HKD", "HKD"),
            ("Singapore Dollar", "SGD", "SGD"),
            ("Singapore Dollars", "SGD", "SGD"),
        ):
            result = match_records(
                [row(11800, left_currency)],
                [row(11800, right_currency)],
            )
            totals = result["totals"]
            self.assertFalse(totals["mixed_currencies"], left_currency)
            self.assertEqual(list(totals["by_currency"]), [expected_code], left_currency)
            self.assertEqual(result["counts"]["matched"], 1, left_currency)

        # A bare $ is treated as USD, never silently INR: against INR it is
        # genuinely mixed and flagged, not combined.
        dollar_vs_inr = match_records([row(11800, "$")], [row(11800, "INR")])
        totals = dollar_vs_inr["totals"]
        self.assertTrue(totals["mixed_currencies"])
        self.assertEqual(set(totals["by_currency"]), {"USD", "INR"})
        self.assertIsNone(totals["records_amount_total"])
        self.assertEqual(dollar_vs_inr["rows"][0]["reason_code"], "currency_mismatch")


if __name__ == "__main__":
    unittest.main()
