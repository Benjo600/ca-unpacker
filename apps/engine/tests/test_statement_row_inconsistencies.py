"""Row-level inconsistencies that changed money.

Each test names the wrong answer the parser used to give:

* a printed ``Cr``/``Dr`` beside an amount was ignored when the column detector
  had already guessed a side, so a cheque paid ``Dr 5,000`` was booked as a
  credit, and the same rows lost their running balance;
* a fixed or recurring deposit advice was reported as "bank statement with no
  statement context" — no rows, no reason, no facts — because an advice is a
  certificate and not a ledger.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.pdf_extract import WordBox
from make_test_dump import pdf_with_text


def word(text: str, x: float, y: float, page: int = 1, width: float = 40.0) -> WordBox:
    return WordBox(page=page, text=text, x=x, y=y, width=width, height=8.0)


def cash_credit_words() -> list[WordBox]:
    """A ledger whose direction is printed beside the amount."""

    words = [
        word("Date", 40.0, 700.0),
        word("Particulars", 150.0, 700.0),
        word("Debit", 380.0, 700.0),
        word("Credit", 450.0, 700.0),
        word("Balance", 520.0, 700.0),
    ]
    rows = (
        ("03/07/2026", "NEFT", "Inward", "Cr", "25000.00", "125000.00"),
        ("08/07/2026", "Cheque", "Paid", "Dr", "5000.00", "120000.00"),
    )
    for index, (date, first, second, marker, amount, balance) in enumerate(rows):
        y = 680.0 - index * 20.0
        words.append(word(date, 40.0, y, width=56.0))
        words.append(word(first, 150.0, y, width=36.0))
        words.append(word(second, 190.0, y, width=36.0))
        words.append(word(marker, 240.0, y, width=16.0))
        # Printed near the left, so the column bands cannot decide the side.
        words.append(word(amount, 270.0, y, width=50.0))
        words.append(word(balance, 520.0, y, width=50.0))
    return words


class PrintedMarkerTests(unittest.TestCase):
    def setUp(self) -> None:
        from apps.engine.parsers.bank.profiles import detect_profile

        self.profile = detect_profile("ICICI Bank Cash Credit", "cc.pdf")

    def test_a_printed_dr_is_a_debit_even_outside_the_column_band(self) -> None:
        from apps.engine.parsers.bank.layout import rows_from_words

        rows = rows_from_words(cash_credit_words(), self.profile, "cc.pdf")
        self.assertEqual(len(rows), 2)
        by_date = {row["date"]: row for row in rows}
        self.assertEqual(by_date["2026-07-08"]["debit"], 5000.0)
        self.assertIsNone(by_date["2026-07-08"]["credit"], "a paid cheque is not a credit")

    def test_a_printed_cr_is_a_credit(self) -> None:
        from apps.engine.parsers.bank.layout import rows_from_words

        rows = {row["date"]: row for row in rows_from_words(cash_credit_words(), self.profile, "cc.pdf")}
        self.assertEqual(rows["2026-07-03"]["credit"], 25000.0)
        self.assertIsNone(rows["2026-07-03"]["debit"])

    def test_the_running_balance_survives_the_marker_path(self) -> None:
        from apps.engine.parsers.bank.layout import rows_from_words

        rows = {row["date"]: row for row in rows_from_words(cash_credit_words(), self.profile, "cc.pdf")}
        self.assertEqual(rows["2026-07-03"]["balance"], 125000.0)
        self.assertEqual(rows["2026-07-08"]["balance"], 120000.0)

    def test_the_marker_is_not_part_of_the_particulars(self) -> None:
        from apps.engine.parsers.bank.layout import rows_from_words

        rows = {row["date"]: row for row in rows_from_words(cash_credit_words(), self.profile, "cc.pdf")}
        self.assertEqual(rows["2026-07-03"]["description"], "NEFT Inward")
        self.assertEqual(rows["2026-07-08"]["description"], "Cheque Paid")


class SuffixMarkerTests(unittest.TestCase):
    """``2,563.50 Cr 453,250.50``: the marker sits between amount and balance.

    Reading the annotation by the marker's position made the *balance* look
    like the annotated transaction, so each row carried the balance as its
    amount and the gap repair then invented a second row per transaction: 8
    rows, credit 18,13,417.75 for a statement whose real credit was 5,420.00.
    """

    def test_the_amount_before_the_marker_is_the_transaction(self) -> None:
        from apps.engine.parsers.bank.money import annotated_txn_direction

        direction, value = annotated_txn_direction(
            "01/07/2026 NEFT CR ACME TRADERS INV/9000 2563.50 Cr 453250.50"
        )
        self.assertEqual(direction, "cr")
        self.assertEqual(float(value), 2563.5, "the balance is not the transaction")

    def test_a_suffix_marker_statement_produces_one_row_per_transaction(self) -> None:
        from apps.engine.parsers.bank.parser import parse_bank_statement

        lines = [
            "State Bank of India Account Statement",
            "Account Number 84437358177619",
            "IFSC SBIN0000789",
            "Statement Period 01/07/2026 to 31/07/2026",
            "Opening Balance 450687.00",
            "Date Narration Withdrawal Deposit Balance",
            "01/07/2026 NEFT CR ACME TRADERS INV/9000 2563.50 Cr 453250.50",
            "04/07/2026 UPI merchant LAKSHMI PRINTERS ref 610000000037 486.25 Dr 452764.25",
            "07/07/2026 UPI merchant NORTH RETAIL ref 610000000074 165.25 Dr 452599.00",
            "10/07/2026 NEFT CR SHREE STEELS INV/9003 2856.50 Cr 455455.50",
            "Closing Balance 455455.50",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sbi.pdf"
            path.write_bytes(pdf_with_text(lines))
            parsed = parse_bank_statement(path)

        self.assertEqual(len(parsed["rows"]), 4, "no invented gap rows")
        self.assertEqual(parsed["inferred_count"], 0)
        debit = sum(row["debit"] or 0 for row in parsed["rows"])
        credit = sum(row["credit"] or 0 for row in parsed["rows"])
        self.assertAlmostEqual(debit, 651.50, places=2)
        self.assertAlmostEqual(credit, 5420.00, places=2)


class EmptyStatementTests(unittest.TestCase):
    def test_a_month_with_no_transactions_is_still_a_statement(self) -> None:
        from apps.engine.classifier import classify_path
        from apps.engine.parsers.bank.parser import parse_bank_statement

        lines = [
            "HDFC Bank Statement",
            "Account Number 50100123456789",
            "No transactions were posted in this period",
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.pdf"
            path.write_bytes(pdf_with_text(lines))
            result = classify_path(path)
            self.assertEqual(result.kind, "bank", "an empty month is not an unknown format")
            parsed = parse_bank_statement(path)

        self.assertEqual(parsed["rows"], [])
        self.assertTrue(parsed["valid_empty"])
        self.assertIn("no transactions", parsed["reason"])


class DepositAdviceTests(unittest.TestCase):
    FD = [
        "State Bank of India Fixed Deposit Advice",
        "FD Account No 32456789012",
        "Principal 100000.00",
        "Rate of Interest 7.10%",
        "Date of Deposit 01/07/2026",
        "Maturity Date 01/07/2027",
        "Maturity Amount 107100.00",
    ]
    RD = [
        "HDFC Bank Recurring Deposit Advice",
        "RD Account No 9000001234",
        "Monthly Installment 5000.00",
        "Rate of Interest 7.00%",
        "Maturity Date 01/07/2027",
        "Maturity Amount 620000.00",
    ]

    def _parse(self, lines: list[str], name: str = "fd.pdf"):
        from apps.engine.parsers.bank.parser import parse_bank_statement

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / name
            path.write_bytes(pdf_with_text(lines))
            return parse_bank_statement(path)

    def test_an_fd_advice_is_a_bank_document(self) -> None:
        from apps.engine.classifier import classify_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fd.pdf"
            path.write_bytes(pdf_with_text(self.FD))
            result = classify_path(path)
        self.assertEqual(result.kind, "bank")
        self.assertIn("deposit-advice", result.reason)

    def test_an_fd_advice_is_read_as_a_certificate_not_a_ledger(self) -> None:
        parsed = self._parse(self.FD)
        self.assertEqual(parsed["document_type"], "fd_advice")
        self.assertEqual(parsed["rows"], [])
        self.assertTrue(parsed["valid_empty"])
        self.assertIn("deposit advice", parsed["reason"])
        facts = " ".join(parsed["warnings"])
        for expected in ("100000.00", "7.10%", "01/07/2027", "107100.00"):
            self.assertIn(expected, facts)

    def test_an_rd_advice_reports_its_maturity(self) -> None:
        parsed = self._parse(self.RD, "rd.pdf")
        self.assertEqual(parsed["document_type"], "fd_advice")
        facts = " ".join(parsed["warnings"])
        self.assertIn("620000.00", facts)
        self.assertIn("7.00%", facts)

    def test_the_import_keeps_the_parser_reason_instead_of_a_generic_sentence(self) -> None:
        import os

        with tempfile.TemporaryDirectory() as tmp:
            os.environ["LOCALAPPDATA"] = tmp
            from apps.engine.db import reset_engine

            reset_engine()
            from apps.engine.clients import create_client
            from apps.engine.dump import ingest_paths, start_job
            from apps.engine.periods import create_period

            client = create_client("Advice Client")
            period = create_period(client["id"], "Jul 2026")
            path = Path(tmp) / "fd.pdf"
            path.write_bytes(pdf_with_text(self.FD))

            job = start_job(period["id"])
            result = ingest_paths(job["id"], [str(path)])
            stored = result["files"][0]
            self.assertEqual(stored["parse_outcome"], "processed")
            self.assertIn("deposit advice", stored["classify_reason"])
            self.assertNotIn("no rows could be read", stored["classify_reason"])
            reset_engine()

    def test_a_statement_that_mentions_a_deposit_is_still_a_ledger(self) -> None:
        lines = [
            "HDFC Bank Statement",
            "Account Number 50100123456789",
            "Opening Balance 1,000.00",
            "Date        Narration              Withdrawal   Deposit    Balance",
            "02/07/2026  FD Booking 100000.00                          -99,000.00",
            "Closing Balance -99,000.00",
        ]
        parsed = self._parse(lines, "statement.pdf")
        self.assertEqual(parsed["document_type"], "")
        self.assertEqual(len(parsed["rows"]), 1)
        self.assertEqual(parsed["rows"][0]["debit"], 100000.0)


if __name__ == "__main__":
    unittest.main()
