"""Office documents (Word, PowerPoint, RTF, legacy Excel) read locally.

Firecrawl's AnyDoc converts these formats in-process; nothing is uploaded and
no OCR option is ever passed.  A scanned page must fail here instead of being
sent to a hosted service, so the scan case is pinned too.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from apps.engine.classifier import classify_path
from apps.engine.parsers.bank.parser import parse_bank_statement
from apps.engine.parsers.invoice import parse_invoice_file
from apps.engine.parsers.office import (
    OFFICE_SUFFIXES,
    anydoc_available,
    extract_office,
    is_office_path,
    read_office_text,
)

_CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""


def _escape(text: str) -> str:
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def write_docx(path: Path, paragraphs: list[str], table: list[list[str]] | None = None) -> Path:
    body = "".join(
        '<w:p><w:r><w:t xml:space="preserve">' + _escape(text) + "</w:t></w:r></w:p>"
        for text in paragraphs
    )
    if table:
        rows = "".join(
            "<w:tr>"
            + "".join(
                '<w:tc><w:p><w:r><w:t xml:space="preserve">'
                + _escape(cell)
                + "</w:t></w:r></w:p></w:tc>"
                for cell in row
            )
            + "</w:tr>"
            for row in table
        )
        body += "<w:tbl>" + rows + "</w:tbl>"
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body>" + body + "</w:body></w:document>"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _RELS)
        archive.writestr("word/document.xml", document)
    return path


def invoice_docx(path: Path) -> Path:
    return write_docx(
        path,
        [
            "Tax Invoice",
            "Invoice No: INV-2026-0421",
            "Invoice Date: 14/07/2026",
            "Supplier GSTIN: 29AABCR9603R1ZM",
            "Place of Supply: Karnataka",
        ],
        [
            ["Description", "HSN", "Amount"],
            ["Consulting services", "998221", "10,000.00"],
            ["Support retainer", "998221", "5,000.00"],
        ],
    )


def statement_docx(path: Path) -> Path:
    return write_docx(
        path,
        [
            "HDFC Bank",
            "Account Number: 50100123456789 IFSC: HDFC0000123",
            "Statement of account - Opening Balance 1,00,000.00",
        ],
        [
            ["Date", "Narration", "Withdrawal", "Deposit", "Balance"],
            ["01/07/2026", "Opening Balance", "", "", "1,00,000.00"],
            ["03/07/2026", "UPI/ABC TRADERS", "2,500.00", "", "97,500.00"],
            ["05/07/2026", "NEFT RECEIVED", "", "15,000.00", "1,12,500.00"],
            ["09/07/2026", "CHEQUE CLEARED", "1,200.50", "", "1,11,299.50"],
            ["", "Closing Balance", "", "", "1,11,299.50"],
        ],
    )


class OfficeSuffixTests(unittest.TestCase):
    def test_formats_anydoc_reads_are_listed(self) -> None:
        for suffix in (".doc", ".docx", ".rtf", ".odt", ".ppt", ".pptx", ".epub", ".xls"):
            self.assertTrue(is_office_path(Path("file" + suffix)), suffix)
        self.assertIn(".xlsb", OFFICE_SUFFIXES)
        self.assertFalse(is_office_path(Path("scan.pdf")))
        self.assertFalse(is_office_path(Path("scan.png")))

    def test_reader_is_installed_in_this_environment(self) -> None:
        self.assertTrue(anydoc_available())


class OfflineContractTests(unittest.TestCase):
    def test_conversion_never_asks_for_hosted_ocr(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = invoice_docx(Path(tmp) / "invoice.docx")
            import anydoc

            calls: list[dict] = []
            real = anydoc.to_markdown

            def spy(*args, **kwargs):
                calls.append(dict(kwargs))
                return real(*args, **kwargs)

            with mock.patch.object(anydoc, "to_markdown", side_effect=spy):
                read = read_office_text(path)

            self.assertTrue(read.ok)
            self.assertEqual(calls, [{}])

    def test_scanned_pdf_inside_office_file_is_refused_locally(self) -> None:
        class NeedsOcrError(Exception):
            pages = [2]

        with tempfile.TemporaryDirectory() as tmp:
            path = invoice_docx(Path(tmp) / "scan.docx")
            import anydoc

            with mock.patch.object(anydoc, "to_markdown", side_effect=NeedsOcrError("scanned")):
                result = classify_path(path)
                read = read_office_text(path)

            self.assertEqual(result.kind, "unknown")
            self.assertIn("scanned pages", result.reason)
            self.assertTrue(read.needs_ocr)
            self.assertEqual(read.ocr_pages, [2])

    def test_missing_reader_degrades_with_a_plain_reason(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = invoice_docx(Path(tmp) / "invoice.docx")
            with mock.patch.dict(sys.modules, {"anydoc": None}):
                result = classify_path(path)
                read = read_office_text(path)

            self.assertEqual(result.kind, "unknown")
            self.assertIn("not installed", result.reason)
            self.assertIsNotNone(read.error)


class DocxParsingTests(unittest.TestCase):
    def test_word_invoice_is_classified_and_parsed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = invoice_docx(Path(tmp) / "invoice_july.docx")

            self.assertEqual(classify_path(path).kind, "invoice")

            parsed = parse_invoice_file(path, path.name)
            record = parsed["rows"][0]
            self.assertEqual(record["invoice_number"], "INV-2026-0421")
            self.assertEqual(record["invoice_date"], "2026-07-14")
            self.assertEqual(record["supplier_gstin"], "29AABCR9603R1ZM")
            self.assertEqual(len(parsed["line_items"]), 2)
            self.assertEqual(parsed["line_items"][0]["amount"], 10000.0)
            self.assertEqual(parsed["line_items"][0]["hsn"], "998221")

    def test_word_bank_statement_gives_transactions_and_balances(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = statement_docx(Path(tmp) / "hdfc_statement_july.docx")

            self.assertEqual(classify_path(path).kind, "bank")

            parsed = parse_bank_statement(path, path.name)
            rows = parsed["rows"]
            self.assertEqual(len(rows), 3)
            self.assertEqual([row["date"] for row in rows], ["2026-07-03", "2026-07-05", "2026-07-09"])
            self.assertAlmostEqual(rows[0]["debit"], 2500.0)
            self.assertAlmostEqual(rows[1]["credit"], 15000.0)
            self.assertAlmostEqual(rows[2]["debit"], 1200.5)
            self.assertAlmostEqual(rows[2]["balance"], 111299.5)
            self.assertIn("UPI/ABC TRADERS", rows[0]["description"])
            self.assertAlmostEqual(parsed["opening_balance"], 100000.0)
            self.assertAlmostEqual(parsed["stated_closing"], 111299.5)

    def test_extraction_carries_engine_and_readable_geometry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = invoice_docx(Path(tmp) / "invoice.docx")
            extracted = extract_office(path)

            self.assertEqual(extracted.engine, "anydoc")
            self.assertEqual(extracted.pdf_type, "text_based")
            self.assertEqual(len(extracted.tables), 1)
            ys = [line.y for line in extracted.lines]
            self.assertEqual(ys, sorted(ys))
            self.assertTrue(extracted.words)

    def test_damaged_document_is_reported_not_crashed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.docx"
            path.write_bytes(b"PK\x03\x04not really a document")

            result = classify_path(path)

            self.assertEqual(result.kind, "unknown")
            self.assertIn("could not be read", result.reason)
            with self.assertRaises(ValueError):
                extract_office(path)


if __name__ == "__main__":
    unittest.main()
