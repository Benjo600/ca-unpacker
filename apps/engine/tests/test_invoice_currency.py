"""Invoice currency: two false flags that made every invoice look suspect.

* one printed symbol was reported as *ambiguous*, because a currency with zero
  hits counted as a competing candidate ("Currency unclear" on a plain rupee
  invoice);
* a domestic tax invoice with no symbol at all was flagged "Currency not
  stated", although a GSTIN only exists for an Indian supply — so the Flags
  column carried a warning on almost every invoice.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.parsers.invoice import _detect_currency
from apps.engine.tests.fixtures_stage5 import invoice_lines, write_invoice_pdf


class DetectionTests(unittest.TestCase):
    def test_a_single_printed_currency_is_not_ambiguous(self) -> None:
        for text, expected in (
            ("Total ₹1,000.00", "INR"),
            ("Total Rs. 1,000.00", "INR"),
            ("Total USD 1,000.00", "USD"),
            ("Total $ 1,000.00", "USD"),
        ):
            with self.subTest(text=text):
                code, ambiguous = _detect_currency(text)
                self.assertEqual(code, expected)
                self.assertFalse(ambiguous, "one currency printed is not a conflict")

    def test_two_printed_currencies_are_ambiguous(self) -> None:
        code, ambiguous = _detect_currency("₹ 1,000.00 and $ 500.00")
        self.assertTrue(ambiguous)

    def test_no_currency_at_all_stays_unknown(self) -> None:
        self.assertEqual(_detect_currency("Grand Total 1,000.00"), (None, False))


class InvoiceFlagTests(unittest.TestCase):
    def _row(self, lines: list[str]) -> dict:
        from apps.engine.parsers.invoice import parse_invoice_file

        with tempfile.TemporaryDirectory() as tmp:
            path = write_invoice_pdf(Path(tmp) / "invoice.pdf", lines)
            return parse_invoice_file(path)["rows"][0]

    def test_a_domestic_invoice_reads_as_rupees_without_a_warning(self) -> None:
        row = self._row(invoice_lines(invoice_no="ACME/26-27/0142"))
        self.assertEqual(row["supplier_gstin"], "27AAPFU0939F1ZV")
        self.assertEqual(row["currency"], "INR")
        self.assertNotIn("currency_unknown", row["flags"])
        self.assertNotIn("currency_ambiguous", row["flags"])

    def test_an_invoice_without_a_gstin_and_without_a_currency_is_flagged(self) -> None:
        lines = [
            line
            for line in invoice_lines(invoice_no="DRAFT/1")
            if "GSTIN" not in line.upper()
        ]
        row = self._row(lines)
        self.assertIsNone(row["supplier_gstin"])
        self.assertIn("currency_unknown", row["flags"])


if __name__ == "__main__":
    unittest.main()
