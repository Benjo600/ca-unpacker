"""A statement printed newest first reads like one printed oldest first.

Some bank portals and apps list the newest transaction at the top.  The
register is always written oldest first, so the parser has to read the page
in the order its printed running balances support instead of assuming the
top row follows the opening balance.

Until this was pinned, a newest-first statement collected an invented
"inferred from the balance gap" row in front of nearly every real row, had
its credits and debits swapped, and was reported as a balance mismatch.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from make_test_dump import pdf_with_text

HEAD = [
    "HDFC Bank Statement",
    "Account Number 50100123456789",
    "IFSC HDFC0001234",
    "Opening Balance 20,000.00",
]
OLDEST_FIRST = [
    "01/07/2026 Rent 12,000.00 8,000.00",
    "02/07/2026 Salary 40,000.00 48,000.00",
    "03/07/2026 Fuel 2,000.00 46,000.00",
]
NEWEST_FIRST = list(reversed(OLDEST_FIRST))
TAIL = ["Closing Balance 46,000.00"]

# date, description, debit, credit, balance - the three transactions above.
LEDGER = [
    ("2026-07-01", "Rent", 12000.0, None, 8000.0),
    ("2026-07-02", "Salary", None, 40000.0, 48000.0),
    ("2026-07-03", "Fuel", 2000.0, None, 46000.0),
]


def _ledger(rows: list[dict]) -> list[tuple]:
    return [
        (
            row.get("date"),
            row.get("description"),
            row.get("debit"),
            row.get("credit"),
            row.get("balance"),
        )
        for row in rows
    ]


class NewestFirstStatementTests(unittest.TestCase):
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

    def test_newest_first_statement_yields_exactly_its_transactions(self) -> None:
        parsed = self._parse(HEAD + NEWEST_FIRST + TAIL)

        self.assertEqual(len(parsed["rows"]), 3, parsed["rows"])
        self.assertEqual(parsed["inferred_count"], 0)
        self.assertEqual(_ledger(parsed["rows"]), LEDGER)

    def test_newest_first_statement_keeps_debits_and_credits(self) -> None:
        rows = self._parse(HEAD + NEWEST_FIRST + TAIL)["rows"]

        self.assertEqual([row["debit"] for row in rows], [12000.0, None, 2000.0])
        self.assertEqual([row["credit"] for row in rows], [None, 40000.0, None])
        self.assertEqual([row["balance"] for row in rows], [8000.0, 48000.0, 46000.0])

    def test_both_print_orders_read_the_same(self) -> None:
        oldest_first = self._parse(HEAD + OLDEST_FIRST + TAIL)["rows"]
        newest_first = self._parse(HEAD + NEWEST_FIRST + TAIL)["rows"]

        self.assertEqual(_ledger(newest_first), _ledger(oldest_first))
        self.assertEqual(_ledger(oldest_first), LEDGER)

    def test_newest_first_statement_balance_ties(self) -> None:
        from apps.engine.validators.balance import check_balance

        parsed = self._parse(HEAD + NEWEST_FIRST + TAIL)
        check = check_balance(parsed["rows"], parsed["opening_balance"], parsed["stated_closing"])

        self.assertEqual(check["status"], "match", check)
        self.assertEqual(check["computed_closing"], 46000.0)
        for row in parsed["rows"]:
            self.assertFalse(
                {"running_balance_break", "balance_mismatch", "closing_mismatch"}
                & set(row.get("flags") or []),
                row,
            )

    def test_newest_first_statement_is_named_as_such(self) -> None:
        parsed = self._parse(HEAD + NEWEST_FIRST + TAIL)

        self.assertEqual(parsed["statement_order"], "newest_first")
        self.assertTrue(
            any(str(item).startswith("statement_newest_first") for item in parsed["warnings"]),
            parsed["warnings"],
        )

    def test_oldest_first_statement_is_untouched(self) -> None:
        parsed = self._parse(HEAD + OLDEST_FIRST + TAIL)

        self.assertEqual(parsed["statement_order"], "oldest_first")
        self.assertEqual(
            [item for item in parsed["warnings"] if str(item).startswith("statement_newest_first")],
            [],
        )
        self.assertEqual(parsed["inferred_count"], 0)
        self.assertEqual(_ledger(parsed["rows"]), LEDGER)

    def test_a_real_gap_in_an_oldest_first_statement_is_still_repaired_in_place(self) -> None:
        # 02/07 is missing from the page: the balance jumps by 1,300 between
        # the two printed rows.  The repair belongs between them, and the
        # dates say the page is already oldest first, so nothing is reversed.
        parsed = self._parse(
            [
                "HDFC Bank Statement",
                "Account Number 50100123456789",
                "IFSC HDFC0001234",
                "Opening Balance 10,000.00",
                "01/07/2026 UPI 100.00 10,100.00",
                "03/07/2026 NEFT 200.00 11,600.00",
                "Closing Balance 11,600.00",
            ]
        )

        self.assertEqual(parsed["statement_order"], "oldest_first")
        self.assertEqual(parsed["inferred_count"], 1)
        self.assertTrue(parsed["rows"][1]["description"].startswith("Inferred from the balance gap"))
        self.assertEqual(
            [row["description"] for row in parsed["rows"] if not row["description"].startswith("Inferred")],
            ["UPI", "NEFT"],
        )
        self.assertTrue(parsed["rows"][1]["needs_approval"])

    def test_one_transaction_statement_keeps_its_printed_order(self) -> None:
        parsed = self._parse(
            HEAD[:3]
            + ["Opening Balance 1,000.00", "01/07/2026 UPI 100.00 1,100.00", "Closing Balance 1,100.00"]
        )

        self.assertEqual(parsed["statement_order"], "oldest_first")
        self.assertEqual(_ledger(parsed["rows"]), [("2026-07-01", "UPI", None, 100.0, 1100.0)])

    def test_statement_without_a_printed_opening_balance_is_read_by_its_closing(self) -> None:
        from apps.engine.validators.balance import check_balance

        parsed = self._parse(
            [
                "HDFC Bank Statement",
                "Account Number 50100123456789",
                "IFSC HDFC0001234",
                *NEWEST_FIRST,
                "Closing Balance 46,000.00",
            ]
        )

        self.assertIsNone(parsed["opening_balance"])
        self.assertEqual(parsed["statement_order"], "newest_first")
        self.assertEqual([row["date"] for row in parsed["rows"]], ["2026-07-01", "2026-07-02", "2026-07-03"])
        check = check_balance(parsed["rows"], None, parsed["stated_closing"])
        self.assertEqual(check["computed_closing"], 46000.0)
        self.assertNotIn("closing_mismatch", check["flags"])

    def test_pack_names_the_reordering_on_its_balance_check_sheet(self) -> None:
        from openpyxl import load_workbook

        from apps.engine.pack.bank_xlsx import write_bank_workbook
        from apps.engine.pipeline import _dispatch

        path = Path(self._tmp.name) / "HDFC_Statement_Jul2026.pdf"
        path.write_bytes(pdf_with_text(HEAD + NEWEST_FIRST + TAIL))
        rows, info = _dispatch(path, "bank", path.name)

        self.assertIn("statement_newest_first", info["check"]["flags"])
        self.assertEqual(info["meta"]["statement_order"], "newest_first")

        pack = Path(self._tmp.name) / "bank.xlsx"
        write_bank_workbook(pack, [{"rows": rows, "check": info["check"], "meta": info["meta"]}])
        cover = load_workbook(pack)["Balance Check"]
        headers = [cell.value for cell in cover[4]]
        flags = str(cover.cell(5, headers.index("Flags") + 1).value or "")
        self.assertIn("statement_newest_first", flags)
        text = " ".join(str(cell.value or "") for row in cover.iter_rows() for cell in row)
        self.assertIn("newest first", text.lower())


class PrintedOrderEvidenceTests(unittest.TestCase):
    """The dates on the page decide whether a back-to-front reading may be tried."""

    @staticmethod
    def _rows(*dates: str | None) -> list[dict]:
        return [{"date": date} for date in dates]

    def test_rows_that_get_newer_down_the_page_are_already_oldest_first(self) -> None:
        from apps.engine.parsers.bank.parser import _may_be_newest_first

        self.assertFalse(_may_be_newest_first(self._rows("2026-07-01", "2026-07-02", "2026-07-03")))
        self.assertFalse(_may_be_newest_first(self._rows("2026-07-01", "2026-07-03", "2026-07-02", "2026-07-04")))

    def test_rows_that_get_older_down_the_page_may_be_newest_first(self) -> None:
        from apps.engine.parsers.bank.parser import _may_be_newest_first

        self.assertTrue(_may_be_newest_first(self._rows("2026-07-03", "2026-07-02", "2026-07-01")))
        self.assertTrue(_may_be_newest_first(self._rows("2026-07-03", "2026-07-01", "2026-07-02")))

    def test_equal_or_missing_dates_leave_the_decision_to_the_balances(self) -> None:
        from apps.engine.parsers.bank.parser import _may_be_newest_first

        self.assertTrue(_may_be_newest_first(self._rows("2026-07-01", "2026-07-01", "2026-07-01")))
        self.assertTrue(_may_be_newest_first(self._rows(None, None)))
        self.assertTrue(_may_be_newest_first(self._rows("2026-07-01", None, "2026-07-01")))


if __name__ == "__main__":
    unittest.main()
