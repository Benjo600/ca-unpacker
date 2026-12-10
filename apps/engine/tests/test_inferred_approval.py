"""Inferred bank rows must be marked and kept out of the approved totals.

A row that is invented to bridge a gap in the running balance is not a
transaction from the statement. It may be kept, but only as something the CA
has to approve on purpose.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from openpyxl import load_workbook


def _txn(day: str, description: str, debit: float | None, credit: float | None, balance: float) -> dict:
    return {
        "date": day,
        "description": description,
        "cheque_ref": None,
        "debit": debit,
        "credit": credit,
        "balance": balance,
        "source_page": 1,
        "source_bbox": "0,0,1,1",
        "source": "statement.pdf#p1@0,0,1,1",
        "raw_text": "",
        "flags": [],
    }


class InferredRowMarkingTests(unittest.TestCase):
    def test_inferred_row_asks_for_approval(self) -> None:
        from apps.engine.parsers.bank.parser import _implied_gap_row

        row = _txn("2026-07-05", "UPI payment", None, 4000.0, 4011.71)
        inferred = _implied_gap_row(row, Decimal("12761.71"))

        self.assertIsNotNone(inferred)
        assert inferred is not None
        self.assertTrue(inferred.get("needs_approval"))
        self.assertEqual(inferred.get("approval"), "pending")
        self.assertIn("inferred_from_balance", inferred.get("flags") or [])
        self.assertIn("not in the statement", inferred["description"].lower())


class ClientBankWorkbookApprovalTests(unittest.TestCase):
    def _files(self, rows_one: list[dict]) -> list[dict]:
        return [
            {
                "meta": {"filename": "statement.pdf"},
                "rows": rows_one,
                "currency": {"code": "INR", "source": "stated"},
                "check": {
                    "status": "unverified",
                    "row_count": len(rows_one),
                    "opening_balance": None,
                    "stated_closing": None,
                    "computed_closing": None,
                    "broken_at_row": None,
                    "flags": [],
                },
            }
        ]

    def test_client_excel_omits_pending_and_rejected_rows_from_every_sheet(self) -> None:
        from apps.engine.pack.bank_xlsx import write_bank_workbook

        printed = _txn("2026-07-05", "Printed payment", None, 4000.0, 4011.71)
        inferred = []
        for decision, marker, value in (
            ("pending", "Waiting entry marker", 3789.12),
            ("rejected", "Rejected entry marker", 1876.54),
            ("approved", "Approved entry marker", 321.98),
        ):
            row = _txn("2026-07-06", marker, value, None, 211.71)
            inferred.append(dict(row, flags=["inferred_from_balance"], needs_approval=True, approval=decision))

        with tempfile.TemporaryDirectory() as folder:
            path = write_bank_workbook(Path(folder) / "pack.xlsx", self._files([printed, *inferred]))
            book = load_workbook(path, read_only=True)
            try:
                all_values = [
                    value for sheet in book.worksheets for row in sheet.values for value in row
                    if value is not None
                ]
                for forbidden in ("Waiting entry marker", "Rejected entry marker", 3789.12, 1876.54):
                    self.assertNotIn(forbidden, all_values)
                self.assertEqual(book.sheetnames, ["Balance Check", "Transactions"])
                self.assertIn("Printed payment", all_values)
                self.assertIn("Approved entry marker", all_values)
                self.assertIn(321.98, all_values)
                headers, summary = list(book["Balance Check"].iter_rows(
                    min_row=4, max_row=5, values_only=True
                ))
                self.assertEqual(summary[headers.index("Rows")], 2)
                self.assertTrue(any("1 pending row" in str(value) for value in all_values))
            finally:
                book.close()

    def test_pack_without_inferred_rows_has_no_approval_sheet(self) -> None:
        from apps.engine.pack.bank_xlsx import write_bank_workbook

        approved = _txn("2026-07-05", "UPI payment", None, 4000.0, 4011.71)
        with tempfile.TemporaryDirectory() as folder:
            path = write_bank_workbook(Path(folder) / "pack.xlsx", self._files([approved]))
            book = load_workbook(path)
            self.assertEqual(
                [name for name in book.sheetnames if "approve" in name.lower()], []
            )


if __name__ == "__main__":
    unittest.main()
