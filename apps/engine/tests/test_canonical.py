"""Which copy of a document the folder inventory keeps, and what it must not merge.

The inventory is a report a chartered accountant reads before trusting a folder:
"three of these files are the same statement".  Two mistakes are expensive and
invisible in a correct-looking report:

* keeping the wrong copy — a scan when a text PDF exists, or an unreadable file;
* merging two documents that are not the same — two exports of the same account
  that differ by one transaction are *not* a duplicate, and calling one a copy
  invites the reader to ignore a missing row.

These tests use folder-inventory objects directly for the grouping rules (no PDF
or OCR work), and one real folder for the end-to-end path.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.canonical import (
    FileItem,
    _choose_canonical,
    _mark_similar,
    _money_tokens,
    inspect_file,
    plan_folder,
)


def item(
    name: str,
    *,
    text: str = "",
    read_via: str = "native",
    line_count: int = 20,
    size: int = 4096,
    error: str | None = None,
    kind: str = "bank_statement",
    folder: str = "dump",
) -> FileItem:
    path = Path(folder) / name
    return FileItem(
        path=path,
        sha256=f"hash-{name}",
        size=size,
        suffix=path.suffix.lower(),
        kind=kind,
        confidence=0.9,
        read_via=read_via,
        text=text,
        line_count=line_count,
        error=error,
    )


BANK_TEXT = """HDFC Bank Statement
Account Number 50100123456789
Opening Balance 10,000.00
01/07/2026 UPI PAYMENT 1,250.00 8,750.00
02/07/2026 NEFT RECEIVED 4,000.00 12,750.00
Closing Balance 12,750.00
"""


class CanonicalChoiceTests(unittest.TestCase):
    def test_the_plain_name_beats_a_copy_name_when_the_text_is_equal(self) -> None:
        original = item("statement.pdf", text=BANK_TEXT)
        copy = item("Copy of statement.pdf", text=BANK_TEXT)

        self.assertIs(_choose_canonical([copy, original]), original)

    def test_a_download_suffix_does_not_make_a_better_copy(self) -> None:
        original = item("statement.pdf", text=BANK_TEXT)
        downloaded = item("statement (2).pdf", text=BANK_TEXT)

        self.assertIs(_choose_canonical([downloaded, original]), original)

    def test_an_unreadable_copy_never_wins(self) -> None:
        # A file that cannot be read at all is the worst possible keeper: every
        # duplicate would then point at something the reader cannot open.
        broken = item("statement.pdf", error="file could not be opened: locked")
        good = item("statement copy.pdf", text=BANK_TEXT)

        self.assertIs(_choose_canonical([broken, good]), good)

    def test_a_text_layer_beats_a_scan_of_the_same_document(self) -> None:
        scan = item("statement.pdf", text=BANK_TEXT, read_via="ocr", line_count=40, size=9000)
        native = item("statement-2026.pdf", text=BANK_TEXT, read_via="native", line_count=20, size=1000)

        self.assertIs(_choose_canonical([scan, native]), native)


class NearDuplicateSafetyTests(unittest.TestCase):
    def test_a_statement_with_one_extra_transaction_is_not_a_copy(self) -> None:
        # The two files are 97% the same words.  They are still different
        # statements, and collapsing them would hide the extra row.
        shorter = item("statement.csv", text=BANK_TEXT)
        extra = BANK_TEXT.replace(
            "Closing Balance 12,750.00",
            "03/07/2026 ATM WITHDRAWAL 2,000.00 10,750.00\nClosing Balance 10,750.00",
        )
        longer = item("statement-export.csv", text=extra)

        _mark_similar([shorter, longer])

        self.assertIsNone(shorter.duplicate_of)
        self.assertIsNone(longer.duplicate_of)

    def test_the_same_statement_downloaded_twice_is_merged(self) -> None:
        first = item("statement.csv", text=BANK_TEXT)
        second = item("statement-1.csv", text=BANK_TEXT)

        _mark_similar([first, second])

        kept = [entry for entry in (first, second) if entry.duplicate_of is None]
        self.assertEqual(len(kept), 1)
        self.assertIs(kept[0], first)

    def test_a_chain_of_identical_files_points_at_one_keeper(self) -> None:
        first = item("statement.csv", text=BANK_TEXT)
        second = item("statement-1.csv", text=BANK_TEXT)
        third = item("statement-2.csv", text=BANK_TEXT)

        _mark_similar([first, second, third])

        self.assertIsNone(first.duplicate_of)
        for other in (second, third):
            self.assertEqual(other.duplicate_of, str(first.path))

    def test_two_different_invoices_are_never_merged_by_text_alone(self) -> None:
        body = (
            "TAX INVOICE\nInvoice No INV-2026-001\nGSTIN 29ABCDE1234F1Z5\n"
            "Consulting services 1,00,000.00\nCGST 9,000.00 SGST 9,000.00\nTotal 1,18,000.00\n"
        )
        first = item("invoice.pdf", text=body, kind="invoice")
        second = item("invoice-2.pdf", text=body.replace("INV-2026-001", "INV-2026-002"), kind="invoice")

        _mark_similar([first, second])

        self.assertIsNone(first.duplicate_of)
        self.assertIsNone(second.duplicate_of)

    def test_money_is_compared_without_thousands_separators(self) -> None:
        self.assertEqual(
            _money_tokens("Total 1,18,000.00 and 9,000.00"),
            _money_tokens("Total 118000.00 and 9000.00"),
        )


class FolderInventoryTests(unittest.TestCase):
    def test_a_folder_of_two_identical_files_keeps_one(self) -> None:
        from apps.engine.tests.test_office_documents import write_docx

        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "invoice.docx"
            write_docx(
                first,
                ["Tax Invoice", "Invoice No: INV-2026-0421", "Invoice Date: 02/07/2026"],
                [["Consulting services", "998221", "2,500.00"]],
            )
            second = Path(tmp) / "invoice (1).docx"
            second.write_bytes(first.read_bytes())

            plan = plan_folder([Path(tmp)])
            by_name = {entry.path.name: entry for entry in plan.items}

            self.assertIsNone(by_name["invoice.docx"].duplicate_of)
            self.assertIsNotNone(by_name["invoice (1).docx"].duplicate_of)
            self.assertEqual(plan.summary()["duplicates"], 1)

    def test_the_same_broken_file_twice_is_reported_as_two_unreadable_files(self) -> None:
        # Neither copy can be read, so neither can be dismissed as "the same as
        # that one": the reader needs to see both attempts.
        with tempfile.TemporaryDirectory() as tmp:
            broken = Path(tmp) / "board_pack.pages"
            broken.write_bytes(b"not really a pages file")
            copy = Path(tmp) / "board_pack (1).pages"
            copy.write_bytes(broken.read_bytes())

            plan = plan_folder([Path(tmp)])

            self.assertEqual(plan.summary()["duplicates"], 0)
            self.assertEqual(plan.summary()["unreadable"], 2)
            self.assertIsNotNone(inspect_file(broken).error)


if __name__ == "__main__":
    unittest.main()
