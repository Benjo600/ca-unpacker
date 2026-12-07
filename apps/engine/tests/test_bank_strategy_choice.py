"""Pin how the bank parser chooses between competing readings of a page.

A real factory document (HDFC, deliberately broken running balance) was read
twice: the printed lines gave 6 real rows plus one honest gap row, and the
pdfplumber table re-pass split the digits of one amount across two cells and
then "verified" itself by inventing two more gap rows.  Because both readings
ended on the printed closing balance, the strategy chooser preferred the one
with more total rows and shipped 9 rows where 7 were printed.  These tests pin
the rule that comes out of that finding: a reading that has to invent more
rows is worse, not better.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def bank_row(debit=None, credit=None, balance=None, flags=None) -> dict:
    return {
        "date": "2026-07-01",
        "description": "UPI",
        "debit": debit,
        "credit": credit,
        "balance": balance,
        "flags": list(flags or []),
    }


class StrategyChoiceTests(unittest.TestCase):
    def test_the_reading_that_invents_fewer_rows_wins(self) -> None:
        from apps.engine.parsers.bank.parser import _choose_rows

        clean = [
            bank_row(debit=100.0, balance=900.0),
            bank_row(credit=100.0, balance=1000.0),
            bank_row(debit=200.0, balance=800.0),
        ]
        # Same three printed rows, but a misread balance forced one invented
        # gap row in front of them.  It still ties the closing balance.
        worn = [
            bank_row(debit=100.0, balance=900.0, flags=["inferred_from_balance"]),
            bank_row(debit=100.0, balance=800.0),
            bank_row(credit=100.0, balance=900.0),
            bank_row(debit=100.0, balance=800.0),
        ]

        rows, _, strategy = _choose_rows(
            1000.0,
            800.0,
            ("pdfplumber", worn, len(worn)),
            ("lines", clean, len(clean)),
        )

        self.assertEqual(strategy, "lines")
        self.assertEqual(rows, clean)

    def test_more_printed_rows_still_wins_when_neither_invents_any(self) -> None:
        from apps.engine.parsers.bank.parser import _choose_rows

        short = [bank_row(debit=200.0, balance=800.0)]
        full = [
            bank_row(debit=100.0, balance=900.0),
            bank_row(credit=100.0, balance=1000.0),
            bank_row(debit=200.0, balance=800.0),
        ]

        rows, _, strategy = _choose_rows(
            1000.0,
            800.0,
            ("columns", short, len(short)),
            ("lines", full, len(full)),
        )

        self.assertEqual(strategy, "lines")
        self.assertEqual(rows, full)


class TableNarrationTests(unittest.TestCase):
    def test_a_row_without_a_narration_column_keeps_money_out_of_the_text(self) -> None:
        from apps.engine.parsers.bank.profiles import detect_profile
        from apps.engine.parsers.bank.tables import _cells_to_row

        profile = detect_profile("HDFC Bank Account Statement", "statement.pdf")
        row = _cells_to_row(
            ["04/07/2026", "266.25", "777.13"],
            {0: "date", 1: "debit", 2: "balance"},
            profile,
            "statement.pdf",
            1,
            None,
        )

        self.assertIsNotNone(row)
        assert row is not None
        self.assertEqual(row["debit"], 266.25)
        self.assertEqual(row["balance"], 777.13)
        self.assertNotIn("266.25", row["description"])
        self.assertNotIn("777.13", row["description"])

    def test_a_mapped_narration_cell_is_kept_verbatim(self) -> None:
        from apps.engine.parsers.bank.profiles import detect_profile
        from apps.engine.parsers.bank.tables import _cells_to_row

        profile = detect_profile("HDFC Bank Account Statement", "statement.pdf")
        row = _cells_to_row(
            ["04/07/2026", "UPI merchant LAKSHMI", "266.25", "777.13"],
            {0: "date", 1: "narration", 2: "debit", 3: "balance"},
            profile,
            "statement.pdf",
            1,
            None,
        )

        self.assertIsNotNone(row)
        assert row is not None
        self.assertEqual(row["description"], "UPI merchant LAKSHMI")


if __name__ == "__main__":
    unittest.main()
