from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class VendorStatementParserTests(unittest.TestCase):
    def test_vendor_statement_xlsx_is_classified_and_parsed(self) -> None:
        from apps.engine.classifier import classify_path
        from apps.engine.parsers.vendor_statement import parse_vendor_statement_file

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Acme_Vendor_Statement_Jul2026.xlsx"
            book = Workbook()
            sheet = book.active
            sheet.append(["Vendor statement", "Acme Traders"])
            sheet.append(["Invoice No", "Date", "Party Name", "Debit", "Credit", "Balance", "Narration"])
            sheet.append(["INV/001", "12-07-2026", "Acme Traders", 11800, 0, 111800, "July purchase"])
            sheet.append(["INV/002", "14-07-2026", "Acme Traders", 0, 5900, 105900, "Credit note"])
            book.save(path)

            classification = classify_path(path)
            self.assertEqual(classification.kind, "vendor_statement")
            parsed = parse_vendor_statement_file(path)
            self.assertEqual(len(parsed["rows"]), 2)
            first = parsed["rows"][0]
            self.assertEqual(first["invoice_number"], "INV/001")
            self.assertEqual(first["party_name"], "Acme Traders")
            self.assertEqual(first["invoice_value"], 11800)
            self.assertEqual(first["invoice_date"], "2026-07-12")


class VendorStatementPipelineTests(unittest.TestCase):
    """Regression: parsed statement rows used to be dropped before the pack."""

    def setUp(self) -> None:
        import os

        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.clients import create_client
        from apps.engine.periods import create_period

        client = create_client("Statement Client")
        self.period = create_period(client["id"], "Jul 2026")
        self.statement = Path(self._tmp.name) / "Acme_Vendor_Statement_Jul2026.xlsx"
        book = Workbook()
        sheet = book.active
        sheet.append(["Vendor statement", "Acme Traders"])
        sheet.append(["Invoice No", "Date", "Party Name", "Debit", "Credit", "Balance", "Narration"])
        sheet.append(["INV/001", "12-07-2026", "Acme Traders", 11800, 0, 111800, "July purchase"])
        sheet.append(["INV/002", "14-07-2026", "Acme Traders", 0, 5900, 105900, "Credit note"])
        book.save(self.statement)

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def test_rows_reach_the_pack_and_are_not_blocked(self) -> None:
        from apps.engine.db import ExtractedRow, get_session
        from apps.engine.dump import ingest_paths, start_job
        from apps.engine.pipeline import get_period_pack

        job = start_job(self.period["id"])
        result = ingest_paths(job["id"], [str(self.statement)])

        stored = result["files"][0]
        self.assertEqual(stored["parse_outcome"], "processed")
        self.assertEqual(stored["parse_reason_code"], "rows_extracted")
        self.assertEqual(stored["parser_id"], "vendor_statement")
        self.assertEqual(stored["parse_row_count"], 2)

        with get_session() as session:
            rows = session.query(ExtractedRow).all()
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(row.kind == "vendor_statement" for row in rows))

        pack = get_period_pack(self.period["id"]) or {}
        self.assertFalse(pack.get("blocked"))
        self.assertGreaterEqual(pack.get("row_count") or 0, 2)


if __name__ == "__main__":
    unittest.main()
