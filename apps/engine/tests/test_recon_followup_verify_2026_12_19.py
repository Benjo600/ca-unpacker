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
