from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine import csvio

ZOHO_HEADER = (
    "Invoice Number,Invoice Date,GST Treatment,GST Identification Number (GSTIN),"
    "Item Tax %,Total,Customer Name"
)
ZOHO_ROW = "INV-204,01-07-2026,Business,"

# Deliberately not ASCII: an accented trading name and a pound sign, the kind of
# text a Windows-written export carries and UTF-8 alone cannot explain.
PAYLOAD = "Café Traders £1,180\n"


class DecodingTests(unittest.TestCase):
    def _write(self, path: Path, text: str, encoding: str) -> Path:
        path.write_bytes(text.encode(encoding))
        return path

    def test_utf8_with_bom_loses_the_marker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp) / "a.csv", "a,b\n1,2\n", "utf-8-sig")
            decoded = csvio.decode(path)
            self.assertEqual(decoded, "a,b\n1,2\n")
            self.assertEqual(csvio.encoding_of(path), "utf-8-sig")

    def test_utf16_with_a_bom_is_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp) / "a.csv", "Invoice Number\nINV-1\n", "utf-16")
            self.assertEqual(csvio.decode(path), "Invoice Number\nINV-1\n")
            self.assertEqual(csvio.encoding_of(path), "utf-16")

    def test_a_windows_code_page_is_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(Path(tmp) / "a.csv", PAYLOAD, "cp1252")
            self.assertEqual(csvio.decode(path), PAYLOAD)
            self.assertEqual(csvio.encoding_of(path), "cp1252")

    def test_bytes_no_encoding_explains_are_refused_not_replaced(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.csv"
            path.write_bytes(b"\x81\x8d\x8f\x90\x9d")
            self.assertIsNone(csvio.decode(path), "strict mode must refuse, not guess")
            self.assertIsNotNone(csvio.decode(path, strict=False))

    def test_a_missing_file_is_not_an_exception(self) -> None:
        self.assertIsNone(csvio.decode(Path("/nonexistent/file.csv")))
        self.assertEqual(csvio.encoding_of(Path("/nonexistent/file.csv")), "")

    def test_utf16_is_never_guessed_without_a_bom(self) -> None:
        """A code-page file must not be decoded as UTF-16 hangul."""

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.csv"
            path.write_bytes("Invoice Number,Total\nINV-9,500\n".encode("cp1252"))
            self.assertEqual(csvio.decode(path), "Invoice Number,Total\nINV-9,500\n")


class DelimiterTests(unittest.TestCase):
    def test_each_separator_is_found(self) -> None:
        self.assertEqual(csvio.choose_delimiter("a,b,c\n1,2,3\n"), ",")
        self.assertEqual(csvio.choose_delimiter("a;b;c\n1;2;3\n"), ";")
        self.assertEqual(csvio.choose_delimiter("a\tb\tc\n1\t2\t3\n"), "\t")
        self.assertEqual(csvio.choose_delimiter("a|b|c\n1|2|3\n"), "|")

    def test_text_without_a_separator_defaults_to_comma(self) -> None:
        self.assertEqual(csvio.choose_delimiter("Invoice Number\nINV-1\n"), ",")


class ReaderAgreementTests(unittest.TestCase):
    """The Zoho and SAP readers must give the same answer for one file."""

    def _zoho_csv(self, tmp: str, encoding: str, delimiter: str) -> Path:
        header = delimiter.join(ZOHO_HEADER.split(","))
        row = delimiter.join(
            ["INV-204", "01-07-2026", "Business", "27AAPFU0939F1ZV", "18", "1180", "Café Ltd"]
        )
        path = Path(tmp) / f"Zoho_Books_Invoices_{encoding}.csv"
        path.write_bytes(f"{header}\n{row}\n".encode(encoding))
        return path

    def test_zoho_register_in_windows_code_page_with_semicolons(self) -> None:
        from apps.engine.parsers.zoho import parse_zoho_file

        with tempfile.TemporaryDirectory() as tmp:
            path = self._zoho_csv(tmp, "cp1252", ";")
            parsed = parse_zoho_file(path)
            self.assertEqual(len(parsed["rows"]), 1)
            self.assertEqual(parsed["rows"][0]["invoice_number"], "INV-204")
            self.assertEqual(parsed["rows"][0]["supplier_name"], "Café Ltd")
            self.assertEqual(parsed["rows"][0]["invoice_value"], 1180.0)

    def test_zoho_register_in_utf16_with_tabs(self) -> None:
        from apps.engine.parsers.zoho import parse_zoho_file

        with tempfile.TemporaryDirectory() as tmp:
            path = self._zoho_csv(tmp, "utf-16", "\t")
            parsed = parse_zoho_file(path)
            self.assertEqual(len(parsed["rows"]), 1)
            self.assertEqual(parsed["rows"][0]["invoice_number"], "INV-204")

    def test_sap_reader_reads_the_same_utf16_file(self) -> None:
        from apps.engine.parsers.sap.tables import read_tables

        with tempfile.TemporaryDirectory() as tmp:
            path = self._zoho_csv(tmp, "utf-16", ";")
            result = read_tables(path)
            self.assertIsNone(result["error"])
            self.assertEqual(len(result["tables"]), 1)

    def test_an_undecodable_register_is_refused(self) -> None:
        from apps.engine.parsers.zoho import parse_zoho_file

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Zoho_Books_Invoices.csv"
            path.write_bytes(b"\x81\x8d\x8f\x90\x9d" * 4)
            parsed = parse_zoho_file(path)
            self.assertEqual(parsed["rows"], [])


if __name__ == "__main__":
    unittest.main()
