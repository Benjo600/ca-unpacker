"""One unreadable transaction row must produce exactly one approval item.

A row whose amount could not be read still prints its date, its narration and
its own balance.  That printed balance used to be read as the transaction
amount, which invented a balance for the row and then a second, fabricated
bridging transaction at the next row — two approval items for one unreadable
row, and money that was never on the page.  These tests pin the owner's
decision: one item, no invented amount, evidence kept, readable rows untouched.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _extracted(text_lines: list[str]):
    from apps.engine.pdf_extract import ExtractedPdf, LineBox, PageText

    lines = [
        LineBox(page=1, text=value, x=20, y=760 - index * 20, width=520, height=12)
        for index, value in enumerate(text_lines)
    ]
    return ExtractedPdf(
        pdf_type="image_based",
        page_count=1,
        pages=[PageText(page=1, text="\n".join(text_lines), needs_ocr=False)],
        lines=lines,
        words=[],
        engine="rapidocr",
    )


def _parse(text_lines: list[str]) -> dict:
    from apps.engine.parsers.bank.parser import parse_bank_statement

    return parse_bank_statement(
        Path("statement.pdf"), "statement.pdf", extracted=_extracted(text_lines)
    )


def _is_item(row: dict) -> bool:
    flags = row.get("flags") or row.get("validation_flags") or []
    return bool(row.get("needs_approval")) or "inferred_from_balance" in flags


HEADER = [
    "AXIS BANK — Statement of Account",
    "Account No: 918020045678901  IFSC: UTIB0001234",
    "Opening Balance 1000000.00",
]

ONE_UNREADABLE = HEADER + [
    "01/07/2026 UPI TRANSFER 500.00 999500.00",
    "02/07/2026 DEPOSIT via branch 1025000.00",
    "03/07/2026 NEFT OUT 2000.00 1023000.00",
    "Closing Balance 1023000.00",
]

TWO_UNREADABLE = HEADER + [
    "01/07/2026 UPI TRANSFER 500.00 999500.00",
    "02/07/2026 DEPOSIT via branch 1025000.00",
    "03/07/2026 NEFT OUT 2000.00 1023000.00",
    "04/07/2026 DEPOSIT slip 1053000.00",
    "05/07/2026 NEFT OUT 3000.00 1050000.00",
    "Closing Balance 1050000.00",
]

CLEAN = HEADER + [
    "01/07/2026 UPI TRANSFER 500.00 999500.00",
    "03/07/2026 NEFT OUT 2000.00 997500.00",
    "Closing Balance 997500.00",
]


class UnreadableAmountTests(unittest.TestCase):
    def test_one_unreadable_amount_is_one_approval_item(self) -> None:
        parsed = _parse(ONE_UNREADABLE)
        rows = parsed["rows"]
        items = [row for row in rows if _is_item(row)]

        self.assertEqual(len(items), 1, [(r.get("debit"), r.get("credit"), r.get("flags")) for r in rows])
        item = items[0]
        self.assertIn("amount_unreadable", item["flags"])
        self.assertEqual(item["approval"], "pending")
        self.assertIsNone(item["debit"])
        self.assertIsNone(item["credit"])
        self.assertEqual(item["balance"], 1025000.0)
        self.assertEqual(item["date"], "2026-07-02")
        self.assertIn("DEPOSIT via branch", item["description"])
        self.assertEqual(item["source_page"], 1)
        self.assertTrue(item["source_bbox"])

    def test_no_bridging_transaction_is_invented(self) -> None:
        parsed = _parse(ONE_UNREADABLE)
        invent = [
            row
            for row in parsed["rows"]
            if "not in the statement" in str(row.get("description") or "").lower()
        ]
        self.assertEqual(invent, [])
        # Nothing that was never printed may appear in the money columns.
        self.assertEqual(len(parsed["rows"]), 3, [r.get("description") for r in parsed["rows"]])

    def test_two_unreadable_rows_give_one_item_each(self) -> None:
        parsed = _parse(TWO_UNREADABLE)
        items = [row for row in parsed["rows"] if _is_item(row)]
        self.assertEqual(len(items), 2)
        self.assertEqual([row["balance"] for row in items], [1025000.0, 1053000.0])
        for row in items:
            self.assertIsNone(row["debit"])
            self.assertIsNone(row["credit"])
            self.assertIn("amount_unreadable", row["flags"])
        # The printed balances still chain: the last printed row keeps its own.
        self.assertEqual(parsed["rows"][-1]["balance"], 1050000.0)

    def test_readable_rows_are_unaffected(self) -> None:
        parsed = _parse(CLEAN)
        self.assertEqual(len(parsed["rows"]), 2)
        self.assertEqual([row for row in parsed["rows"] if _is_item(row)], [])
        debit_total = sum(row["debit"] or 0 for row in parsed["rows"])
        credit_total = sum(row["credit"] or 0 for row in parsed["rows"])
        self.assertEqual(debit_total, 2500.0)
        self.assertEqual(credit_total, 0.0)

    def test_processing_the_same_document_twice_keeps_one_string(self) -> None:
        from apps.engine.row_approvals import row_key

        first = [row for row in _parse(ONE_UNREADABLE)["rows"] if _is_item(row)]
        second = [row for row in _parse(ONE_UNREADABLE)["rows"] if _is_item(row)]
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        # Same document, same unreadable row: the approval fingerprint must not
        # move, or a repeated import would ask the CA the same question twice.
        self.assertEqual(row_key(1, "bank", first[0]), row_key(1, "bank", second[0]))


class ApprovalWorkflowTests(unittest.TestCase):
    """Approve, reject, then resubmit the same document."""

    def setUp(self) -> None:
        import os

        from apps.engine.db import reset_engine

        self._tmp = tempfile.TemporaryDirectory()
        self._old = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        reset_engine()
        from apps.engine.clients import create_client
        from apps.engine.dump import start_job
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        self.client = create_client("Acme")
        self.period = create_period(self.client["id"], "Jul 2026")
        self.job = start_job(self.period["id"])
        self.file_id = self._store_file()

    def tearDown(self) -> None:
        import os

        from apps.engine.db import reset_engine

        reset_engine()
        if self._old is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old
        self._tmp.cleanup()

    def _store_file(self) -> int:
        from apps.engine.db import StoredFile, get_session

        session = get_session()
        try:
            stored = StoredFile(
                job_id=self.job["id"],
                period_id=self.period["id"],
                original_name="statement.pdf",
                storage_key="files/statement.pdf",
                detected_kind="bank",
            )
            session.add(stored)
            session.commit()
            session.refresh(stored)
            return stored.id
        finally:
            session.close()

    def _files(self) -> list[dict]:
        rows = [row for row in _parse(ONE_UNREADABLE)["rows"] if _is_item(row)]
        return [{"file_id": self.file_id, "kind": "bank", "rows": rows, "meta": {"filename": "statement.pdf"}}]

    def test_pending_until_decided_then_approved(self) -> None:
        from apps.engine.row_approvals import apply_decisions, pending_rows, row_key, set_decision

        files = self._files()
        self.assertEqual(len(pending_rows(self.period["id"], files)), 1)
        key = row_key(self.file_id, "bank", files[0]["rows"][0])
        set_decision(self.period["id"], key, "approved")

        approved = self._files()
        self.assertEqual(apply_decisions(self.period["id"], approved), 1)
        self.assertEqual(approved[0]["rows"][0]["approval"], "approved")
        self.assertEqual(pending_rows(self.period["id"], approved), [])

    def test_a_rejected_row_leaves_the_queue_and_the_pack(self) -> None:
        from apps.engine.row_approvals import exportable_bank_row, pending_rows, row_key, set_decision

        files = self._files()
        row = files[0]["rows"][0]
        key = row_key(self.file_id, "bank", row)
        set_decision(self.period["id"], key, "rejected")

        # A rejection is a decision: the row stops waiting for the CA and is
        # never written into the pack (the export view keeps approved rows
        # only).
        self.assertEqual(pending_rows(self.period["id"], self._files()), [])
        self.assertFalse(exportable_bank_row(row))

    def test_resubmitting_the_document_does_not_add_a_second_item(self) -> None:
        from apps.engine.row_approvals import apply_decisions, pending_rows, row_key, set_decision

        first = self._files()
        self.assertEqual(len(first[0]["rows"]), 1)
        set_decision(self.period["id"], row_key(self.file_id, "bank", first[0]["rows"][0]), "approved")

        resubmitted = self._files()
        apply_decisions(self.period["id"], resubmitted)
        self.assertEqual(len(resubmitted[0]["rows"]), 1)
        self.assertEqual(resubmitted[0]["rows"][0]["approval"], "approved")
        self.assertEqual(pending_rows(self.period["id"], resubmitted), [])


if __name__ == "__main__":
    unittest.main()
