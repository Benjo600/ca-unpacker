"""Pin the sign conventions and the honest 'unverified' preflight wording.

The audit of 2026-12-03 found these seams asserted nowhere: a trailing minus,
an explicit Dr/Cr prefix, and the preflight branch that speaks about a bank
balance that *could not be verified* (as opposed to one that did not add up).
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from decimal import Decimal

from apps.engine.parsers.bank.money import parse_amount  # noqa: E402
from apps.engine.preflight import run_preflight  # noqa: E402


class SignConventionTests(unittest.TestCase):
    def test_trailing_minus_is_negative(self) -> None:
        self.assertEqual(parse_amount("1,234.56-"), Decimal("-1234.56"))

    def test_leading_minus_is_negative(self) -> None:
        self.assertEqual(parse_amount("-1,234.56"), Decimal("-1234.56"))

    def test_trailing_minus_survives_indian_grouping(self) -> None:
        self.assertEqual(parse_amount("1,23,456.78-"), Decimal("-123456.78"))

    def test_dr_and_cr_prefixes_carry_the_magnitude(self) -> None:
        # Dr/Cr names a column direction, not a signed value; the magnitude is
        # positive either way and the debit/credit mapping uses the marker.
        self.assertEqual(parse_amount("Dr 500.00"), 500.00)
        self.assertEqual(parse_amount("Cr 500.00"), 500.00)
        self.assertEqual(parse_amount("Dr. 500.00"), 500.00)

    def test_prefix_and_suffix_forms_agree(self) -> None:
        self.assertEqual(parse_amount("Dr 500.00"), parse_amount("500.00 Dr"))
        self.assertEqual(parse_amount("Cr 500.00"), parse_amount("500.00 Cr"))

    def test_parentheses_stay_negative(self) -> None:
        self.assertEqual(parse_amount("(1,234.56)"), Decimal("-1234.56"))


class PreflightUnverifiedTests(unittest.TestCase):
    def _report(self, status: str):
        with tempfile.TemporaryDirectory() as tmp:
            return run_preflight(
                dest_dir=Path(tmp),
                bank_files=[
                    {
                        "rows": [{"debit": 1.0}, {"debit": 2.0}],
                        "check": {"status": status, "row_count": 2},
                        "meta": {"filename": "AXIS_Jul2026.pdf"},
                    },
                ],
            )

    def _codes(self, report) -> dict:
        return {issue.code: issue for issue in report.issues}

    def test_unverified_balance_names_the_limitation(self) -> None:
        issue = self._codes(self._report("unverified"))["bank_unreconciled"]
        self.assertEqual(issue.count, 1)
        self.assertIn("could not be verified", issue.samples[0].detail)

    def test_a_matching_statement_raises_no_bank_issue(self) -> None:
        report = self._report("match")
        self.assertNotIn("bank_unreconciled", self._codes(report))

    def test_a_statusless_check_raises_no_bank_issue(self) -> None:
        report = self._report("")
        self.assertNotIn("bank_unreconciled", self._codes(report))

    def test_an_unknown_status_is_reported_verbatim(self) -> None:
        issue = self._codes(self._report("mystery"))["bank_unreconciled"]
        self.assertIn("mystery", issue.samples[0].detail)


if __name__ == "__main__":
    unittest.main()

