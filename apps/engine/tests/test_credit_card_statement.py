"""Credit-card statements: two amount columns, no running balance.

A card statement is not a bank ledger. It has "Amount (Dr)" and "Amount (Cr)"
as separate columns, no balance column at all, and a summary block above the
table that repeats the statement period and the total amount due.

Before this, the parser read the summary block as a transaction, booked a
payment received as a debit (direction was decided by the order of the numbers,
and a card line has only one number), and took the "Balance Outstanding" line as
the last row's balance.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.parsers.bank import layout
from apps.engine.parsers.bank.parser import looks_like_card_statement, parse_bank_statement
from apps.engine.parsers.bank.profiles import detect_profile
from apps.engine.pdf_extract import WordBox
from make_test_dump import pdf_with_text

CARD_LINES = [
    "HDFC Bank Credit Card Statement",
    "Card No XXXX XXXX XXXX 1234",
    "Statement Period 01/07/2026 to 31/07/2026",
    "Total Amount Due 12,450.00",
    "Date        Transaction Details                     Amount (Dr)   Amount (Cr)",
    "02/07/2026  Amazon India                           2,500.00",
    "05/07/2026  Payment Received                                      5,000.00",
    "09/07/2026  Indian Oil Petrol Pump                  1,200.00",
    "12/07/2026  Swiggy                                 450.00",
    "Balance Outstanding 12,450.00",
]


def word(text: str, x: float, y: float, page: int = 1, width: float = 40.0) -> WordBox:
    return WordBox(page=page, text=text, x=x, y=y, width=width, height=8.0)


def card_words() -> list[WordBox]:
    """One OCR page: 'Amount (Dr)' / 'Amount (Cr)' header, three rows."""

    words = [
        word("Date", 40.0, 700.0),
        word("Transaction", 146.0, 700.0),
        word("Details", 210.0, 700.0),
        word("Amount", 380.0, 700.0),
        word("(Dr)", 440.0, 700.0, width=20.0),
        word("Amount", 480.0, 700.0),
        word("(Cr)", 540.0, 700.0, width=20.0),
    ]
    rows = (
        ("02/07/2026", "Amazon", "India", "2,500.00", None),
        ("05/07/2026", "Txn", "9981", None, "5,000.00"),
        ("09/07/2026", "Indian", "Oil", "1,200.00", None),
    )
    for index, (date, first, second, debit, credit) in enumerate(rows):
        y = 680.0 - index * 20.0
        words.append(word(date, 40.0, y, width=56.0))
        words.append(word(first, 146.0, y, width=40.0))
        words.append(word(second, 190.0, y, width=44.0))
        if debit:
            words.append(word(debit, 400.0, y, width=46.0))
        if credit:
            words.append(word(credit, 500.0, y, width=46.0))
    return words


class CardColumnTests(unittest.TestCase):
    def test_the_card_header_is_read_as_two_amount_columns(self) -> None:
        columns = layout._detect_columns(card_words())
        self.assertIn("debit", columns)
        self.assertIn("credit", columns)
        self.assertNotIn("balance", columns, "a card statement has no balance column")

    def test_a_number_under_dr_is_a_debit_and_under_cr_is_a_credit(self) -> None:
        profile = detect_profile("HDFC Bank Credit Card", "cc.pdf")
        rows = layout.rows_from_words(card_words(), profile, "cc.pdf")
        self.assertEqual(len(rows), 3)
        by_date = {row["date"]: row for row in rows}
        self.assertEqual(by_date["2026-07-02"]["debit"], 2500.0)
        self.assertIsNone(by_date["2026-07-02"]["credit"])
        # The credit is a credit because of where it sits: "Txn 9981" says
        # nothing about money coming in.
        self.assertEqual(by_date["2026-07-05"]["credit"], 5000.0)
        self.assertIsNone(by_date["2026-07-05"]["debit"])
        self.assertIsNone(by_date["2026-07-09"]["balance"])


class CardClassificationTests(unittest.TestCase):
    def test_a_card_statement_is_classified_as_a_bank_document(self) -> None:
        from apps.engine.classifier import classify_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "hdfc_cc_july.pdf"
            path.write_bytes(pdf_with_text(CARD_LINES))
            result = classify_path(path)
        self.assertEqual(result.kind, "bank", "nothing else can parse a card statement")
        self.assertIn("credit-card", result.reason)

    def test_an_invoice_is_not_called_a_card_statement(self) -> None:
        from apps.engine.classifier import classify_path

        lines = [
            "Tax Invoice",
            "Invoice No INV-1",
            "GSTIN 27AAPFU0939F1ZV",
            "Taxable 1000.00 CGST 90.00 SGST 90.00",
            "Total 1180.00",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invoice.pdf"
            path.write_bytes(pdf_with_text(lines))
            self.assertEqual(classify_path(path).kind, "invoice")


class CardPipelineTests(unittest.TestCase):
    """The fix must be reachable from an import, not only from a direct call."""

    def test_importing_a_card_statement_produces_a_bank_pack_with_four_rows(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["LOCALAPPDATA"] = tmp
            from apps.engine.db import reset_engine

            reset_engine()
            from apps.engine.clients import create_client
            from apps.engine.dump import ingest_paths, start_job
            from apps.engine.periods import create_period
            from apps.engine.pipeline import get_period_pack

            client = create_client("Card Client")
            period = create_period(client["id"], "Jul 2026")
            path = Path(tmp) / "hdfc_cc_july.pdf"
            path.write_bytes(pdf_with_text(CARD_LINES))

            job = start_job(period["id"])
            result = ingest_paths(job["id"], [str(path)])
            stored = result["files"][0]
            self.assertEqual(stored["detected_kind"], "bank")
            self.assertEqual(stored["parse_outcome"], "processed")

            pack = get_period_pack(period["id"])
            assert pack is not None
            bank_out = next(out for out in pack["outputs"] if out["key"] == "bank")
            self.assertEqual(bank_out["rows"], 4)
            reset_engine()


class CardStatementTests(unittest.TestCase):
    def _parse(self, lines: list[str], name: str = "hdfc_cc_july.pdf") -> dict:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_bytes(pdf_with_text(lines))
            return parse_bank_statement(path)

    def test_a_card_statement_is_recognised(self) -> None:
        self.assertTrue(
            looks_like_card_statement(
                "HDFC Bank Credit Card Statement\nCard No XXXX\nTotal Amount Due 12,450.00"
            )
        )
        self.assertFalse(
            looks_like_card_statement("HDFC Bank Statement\nOpening Balance 1,177.74")
        )

    def test_the_summary_block_is_not_a_transaction(self) -> None:
        parsed = self._parse(CARD_LINES)
        self.assertEqual(parsed["document_type"], "credit_card")
        dates = [row["date"] for row in parsed["rows"]]
        self.assertNotIn("2026-07-01", dates, "the statement period became a transaction")
        self.assertEqual(len(parsed["rows"]), 4)

    def test_debits_and_credits_land_in_the_right_columns(self) -> None:
        parsed = self._parse(CARD_LINES)
        rows = {row["date"]: row for row in parsed["rows"]}
        self.assertEqual(rows["2026-07-02"]["debit"], 2500.0)
        self.assertEqual(rows["2026-07-09"]["debit"], 1200.0)
        self.assertEqual(rows["2026-07-05"]["credit"], 5000.0)
        self.assertIsNone(rows["2026-07-05"]["debit"], "a payment must not be a spend")

        debit_total = sum(row["debit"] or 0 for row in parsed["rows"])
        credit_total = sum(row["credit"] or 0 for row in parsed["rows"])
        self.assertEqual(debit_total, 4150.0)
        self.assertEqual(credit_total, 5000.0)

    def test_particulars_survive_and_the_summary_label_does_not(self) -> None:
        parsed = self._parse(CARD_LINES)
        texts = {row["date"]: row["description"] for row in parsed["rows"]}
        self.assertEqual(texts["2026-07-02"], "Amazon India")
        self.assertEqual(texts["2026-07-05"], "Payment Received")
        self.assertNotIn("Balance Outstanding", texts["2026-07-12"])
        self.assertEqual(texts["2026-07-12"], "Swiggy")

    def test_no_running_balance_is_invented(self) -> None:
        parsed = self._parse(CARD_LINES)
        self.assertIsNone(parsed["opening_balance"])
        self.assertIsNone(parsed["stated_closing"])
        self.assertTrue(all(row["balance"] is None for row in parsed["rows"]))
        self.assertEqual(parsed["inferred_count"], 0)

    def test_the_pack_is_told_why_there_is_no_balance_check(self) -> None:
        parsed = self._parse(CARD_LINES)
        self.assertTrue(
            any("no running balance" in warning for warning in parsed["warnings"]),
            "a CA must be told the direction came from the columns",
        )

    def test_a_short_card_statement_is_not_refused_for_having_no_balance(self) -> None:
        """The no-statement-context guard exists for mislabelled invoices."""

        short = [
            "HDFC Bank Credit Card Statement",
            "Card No XXXX XXXX XXXX 1234",
            "Total Amount Due 2,500.00",
            "Date        Transaction Details                     Amount (Dr)   Amount (Cr)",
            "02/07/2026  Amazon India                           2,500.00",
        ]
        parsed = self._parse(short)
        self.assertEqual(len(parsed["rows"]), 1)
        self.assertEqual(parsed["rows"][0]["debit"], 2500.0)

    def test_a_bank_statement_is_still_read_as_a_ledger(self) -> None:
        lines = [
            "HDFC Bank Statement",
            "Account Number 50100123456789",
            "Opening Balance 1,000.00",
            "Date        Narration              Withdrawal   Deposit    Balance",
            "02/07/2026  UPI/Amazon             500.00                  500.00",
            "05/07/2026  Salary                              2,000.00   2,500.00",
            "Closing Balance 2,500.00",
        ]
        parsed = self._parse(lines, "hdfc_statement.pdf")
        self.assertEqual(parsed["document_type"], "", "a ledger is not a card statement")
        self.assertEqual(len(parsed["rows"]), 2)
        self.assertEqual(parsed["rows"][0]["debit"], 500.0)
        self.assertEqual(parsed["rows"][1]["credit"], 2000.0)
        self.assertEqual(parsed["rows"][1]["balance"], 2500.0)


if __name__ == "__main__":
    unittest.main()
