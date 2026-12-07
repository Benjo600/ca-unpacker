"""Pin the running-balance repairs the bank parser is allowed to make.

The printed running balance is evidence on the page: when a misread
Dr/Cr marker is the only thing standing between a row and a balance that
ties, the parser repairs the direction. These tests pin that contract —
a repair justified by printed balances, and an honest
``running_balance_break`` when nothing on the page supports the row.
"""

import sys
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from apps.engine.parsers.bank.parser import _align_to_running  # noqa: E402


def row(**overrides) -> dict:
    base = {"debit": None, "credit": None, "balance": None, "description": "UPI", "flags": []}
    base.update(overrides)
    return base


class RunningBalanceRepairTests(unittest.TestCase):
    def test_a_row_that_already_ties_is_left_alone(self) -> None:
        original = row(debit=100.0, balance=900.0)
        aligned = _align_to_running(dict(original), Decimal("1000"))
        self.assertEqual(aligned["debit"], 100.0)
        self.assertIsNone(aligned["credit"])
        self.assertEqual(aligned["flags"], [])

    def test_both_amounts_only_debit_ties_so_credit_is_dropped(self) -> None:
        # Running 1000, stated 900: debit 100 ties, credit 100 would not.
        aligned = _align_to_running(row(debit=100.0, credit=100.0, balance=900.0), Decimal("1000"))
        self.assertEqual(aligned["debit"], 100.0)
        self.assertIsNone(aligned["credit"])
        self.assertEqual(aligned["flags"], [])

    def test_both_amounts_only_credit_ties_so_debit_is_dropped(self) -> None:
        # Running 1000, stated 1100: credit 100 ties, debit 100 would not.
        aligned = _align_to_running(row(debit=100.0, credit=100.0, balance=1100.0), Decimal("1000"))
        self.assertIsNone(aligned["debit"])
        self.assertEqual(aligned["credit"], 100.0)
        self.assertEqual(aligned["flags"], [])

    def test_a_single_amount_is_flipped_when_the_balance_says_so(self) -> None:
        # Running 1000, stated 1100: the 100 must have been a credit.
        aligned = _align_to_running(row(debit=100.0, balance=1100.0), Decimal("1000"))
        self.assertIsNone(aligned["debit"])
        self.assertEqual(aligned["credit"], 100.0)
        self.assertEqual(aligned["flags"], [])

    def test_flip_works_from_credit_to_debit_too(self) -> None:
        # Running 1000, stated 900: the 100 must have been a debit.
        aligned = _align_to_running(row(credit=100.0, balance=900.0), Decimal("1000"))
        self.assertEqual(aligned["debit"], 100.0)
        self.assertIsNone(aligned["credit"])
        self.assertEqual(aligned["flags"], [])

    def test_no_interpretation_ties_so_the_break_is_flagged(self) -> None:
        aligned = _align_to_running(row(debit=100.0, balance=700.0), Decimal("1000"))
        self.assertIn("running_balance_break", aligned["flags"])

    def test_no_running_balance_means_no_guessing(self) -> None:
        original = row(debit=100.0, balance=700.0)
        aligned = _align_to_running(dict(original), None)
        self.assertEqual(aligned["debit"], 100.0)
        self.assertEqual(aligned["flags"], [])

    def test_a_missing_printed_balance_is_inferred_and_flagged(self) -> None:
        # A stamp or fold can hide only the balance column.  The row's own
        # amount is printed evidence, so the running balance continues from
        # it and the inference is flagged for the CA (the stamped-scan fix).
        original = row(debit=100.0)
        aligned = _align_to_running(dict(original), Decimal("1000"))
        self.assertEqual(aligned["debit"], 100.0)
        self.assertEqual(aligned["balance"], 900.0)
        self.assertIn("inferred_from_balance", aligned["flags"])

    def test_a_rupee_of_tolerance_is_allowed(self) -> None:
        aligned = _align_to_running(row(debit=100.0, balance=901.0), Decimal("1000"))
        self.assertEqual(aligned["debit"], 100.0)
        self.assertEqual(aligned["flags"], [])


if __name__ == "__main__":
    unittest.main()
