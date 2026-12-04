"""A printed Dr/Cr marker is the strongest direction evidence on a bank row.

``NEFT 25,000 Dr 975,000`` says the 25,000 left the account, whatever the
narration suggests.  The rule is applied before every positional or
word-based guess, it ignores a marker that describes the balance column
(``975,000 Dr``), and it refuses to guess when a line carries both markers.
The coverage audit found the rule had no test of its own.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from make_test_dump import pdf_with_text


class AnnotatedDirectionRuleTests(unittest.TestCase):
    def test_a_marker_after_the_transaction_amount_gives_its_direction(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        self.assertEqual(annotated_txn_direction("NEFT 25,000 Dr 975,000"), ("dr", Decimal("25000")))
        self.assertEqual(
            annotated_txn_direction("SALARY 40,000.00 Cr 60,000.00"), ("cr", Decimal("40000.00"))
        )
        self.assertEqual(annotated_txn_direction("upi 2,500.00 cr 52,500.00"), ("cr", Decimal("2500.00")))

    def test_a_glued_marker_counts(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        self.assertEqual(annotated_txn_direction("UPI 5,000.00Dr 55,000.00"), ("dr", Decimal("5000.00")))
        self.assertEqual(annotated_txn_direction("CHQ 1,200CR 3,700.50"), ("cr", Decimal("1200")))

    def test_the_transaction_amount_is_used_not_the_balance(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        direction, value = annotated_txn_direction("NEFT 25,000 Dr 975,000")
        self.assertEqual((direction, value), ("dr", Decimal("25000")))

    def test_a_marker_on_the_balance_column_is_not_a_transaction_direction(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        # "975,000 Dr" describes the closing balance of the row, not the money moved.
        self.assertIsNone(annotated_txn_direction("NEFT 25,000 975,000 Dr"))

    def test_both_markers_on_one_line_is_no_evidence(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        self.assertIsNone(annotated_txn_direction("25,000 Dr 25,000 Cr"))
        self.assertIsNone(annotated_txn_direction("TRANSFER 1,000Cr 2,000Dr 3,000"))

    def test_words_and_reference_numbers_are_not_markers(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        self.assertIsNone(annotated_txn_direction("Dr. Smith 25,000 975,000"))
        self.assertIsNone(annotated_txn_direction("NEFT CREDIT 25,000 975,000"))
        # A bare integer before the marker is a reference number, not money.
        self.assertIsNone(annotated_txn_direction("REF 12345 DR 975,000"))

    def test_a_lone_amount_with_a_marker_still_counts(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        self.assertEqual(annotated_txn_direction("25,000 Dr"), ("dr", Decimal("25000")))


class NarrationKeepsItsWordsTests(unittest.TestCase):
    def test_a_marker_used_for_direction_is_not_left_in_the_narration(self) -> None:
        from apps.engine.parsers.bank.money import strip_drcr_marker

        self.assertEqual(strip_drcr_marker("RENT Dr"), "RENT")
        self.assertEqual(strip_drcr_marker("SALARY Cr."), "SALARY")
        self.assertEqual(strip_drcr_marker("UPI  Dr"), "UPI")

    def test_a_real_word_is_kept(self) -> None:
        from apps.engine.parsers.bank.money import strip_drcr_marker

        self.assertEqual(strip_drcr_marker("Dr. Smith"), "Dr. Smith")
        self.assertEqual(strip_drcr_marker("CREDIT CARD"), "CREDIT CARD")
        self.assertEqual(strip_drcr_marker("RENT"), "RENT")
        self.assertEqual(strip_drcr_marker(""), "")


class AnnotatedDirectionInRowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        from apps.engine.parsers.bank.profiles import detect_profile

        cls.profile = detect_profile("HDFC Bank Statement\nAccount Number 50100123456789", "x.pdf")

    def _debit_credit(self, text: str):
        from apps.engine.parsers.bank.layout import _debit_credit
        from apps.engine.parsers.bank.money import amounts_in

        return _debit_credit(amounts_in(text), text, self.profile)

    def test_the_marker_beats_the_narration(self) -> None:
        # "Salary" reads as a credit by word; the printed Dr says otherwise.
        debit, credit = self._debit_credit("SALARY 40,000.00 Dr 60,000.00")
        self.assertEqual((debit, credit), (Decimal("40000.00"), None))

        debit, credit = self._debit_credit("RENT 12,000.00 Cr 8,000.00")
        self.assertEqual((debit, credit), (None, Decimal("12000.00")))

    def test_an_unmarked_row_falls_back_to_the_positional_rule(self) -> None:
        debit, credit = self._debit_credit("SALARY 40,000.00 60,000.00")
        self.assertEqual((debit, credit), (None, Decimal("40000.00")))


class AnnotatedStatementTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._env = patch.dict(os.environ, {"LOCALAPPDATA": self._tmp.name})
        self._env.start()

    def tearDown(self) -> None:
        self._env.stop()
        self._tmp.cleanup()

    def _parse(self, lines: list[str]):
        from apps.engine.parsers.bank.parser import parse_bank_statement

        path = Path(self._tmp.name) / "HDFC_Statement_Jul2026.pdf"
        path.write_bytes(pdf_with_text(lines))
        return parse_bank_statement(path, path.name)

    def test_rows_carrying_markers_read_their_direction_from_the_marker(self) -> None:
        from apps.engine.validators.balance import check_balance

        parsed = self._parse(
            [
                "HDFC Bank Statement",
                "Account Number 50100123456789",
                "IFSC HDFC0001234",
                "Opening Balance 20,000.00",
                "01/07/2026 RENT Dr 12,000.00 8,000.00",
                "02/07/2026 SALARY Cr 40,000.00 48,000.00",
                "03/07/2026 FUEL Dr 2,000.00 46,000.00",
                "Closing Balance 46,000.00",
            ]
        )

        self.assertEqual(
            [(row["description"], row["debit"], row["credit"]) for row in parsed["rows"]],
            [("RENT", 12000.0, None), ("SALARY", None, 40000.0), ("FUEL", 2000.0, None)],
        )
        check = check_balance(parsed["rows"], parsed["opening_balance"], parsed["stated_closing"])
        self.assertEqual(check["status"], "match", check)

    def test_a_misread_marker_is_repaired_by_the_printed_balance(self) -> None:
        # The marker says Cr but the balance falls by exactly 2,000: the
        # running balance on the page is the evidence the parser trusts.
        parsed = self._parse(
            [
                "HDFC Bank Statement",
                "Account Number 50100123456789",
                "IFSC HDFC0001234",
                "Opening Balance 48,000.00",
                "03/07/2026 FUEL Cr 2,000.00 46,000.00",
                "Closing Balance 46,000.00",
            ]
        )

        row = parsed["rows"][0]
        self.assertEqual((row["debit"], row["credit"]), (2000.0, None))
        self.assertEqual(parsed["inferred_count"], 0)


if __name__ == "__main__":
    unittest.main()
