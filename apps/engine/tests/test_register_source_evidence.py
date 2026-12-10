"""Synthetic intake-to-workbook regressions for ordinary periods' evidence sheets."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

from apps.engine.pack.gstr_export_evidence import source_reference


class RegisterSourceEvidenceTests(unittest.TestCase):
    def setUp(self):
        from apps.engine.db import reset_engine

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(os.environ, {"LOCALAPPDATA": temp.name})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(reset_engine)
        reset_engine()

    def _pack(self, sources: list[Path], gstin: str = ""):
        from apps.engine.clients import create_client
        from apps.engine.db import StoredFile, get_session
        from apps.engine.dump import ingest_paths, start_job
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period
        from apps.engine.pipeline import get_period_pack

        save_firm("Synthetic evidence test")
        client = create_client("Synthetic evidence client", gstin=gstin)
        period = create_period(client["id"], "Jul 2026")
        ingest_paths(start_job(period["id"])["id"], [str(source) for source in sources])
        pack = get_period_pack(period["id"])
        self.assertIsNotNone(pack)
        self.assertFalse(pack.get("blocked"))
        with get_session() as session:
            catalog = {
                item.content_sha256: item.id
                for item in session.query(StoredFile).filter_by(period_id=period["id"])
            }
        return {out["key"]: Path(out["path"]) for out in pack["outputs"]}, catalog

    def _verify(self, path: Path, catalog, expected: list[Path], minimum_sheets: set[str]):
        workbook = load_workbook(path)
        try:
            evidence = list(workbook["Evidence Sources"].iter_rows(min_row=2))
            expected_digests = {hashlib.sha256(source.read_bytes()).hexdigest() for source in expected}
            self.assertEqual({row[3].value for row in evidence}, expected_digests)
            covered = {}
            for row in evidence:
                self.assertEqual(row[2].value, catalog[row[3].value])
                self.assertIsNone(row[0].hyperlink.target)
                link = re.fullmatch(r"'([^']+)'!A(\d+)", row[0].hyperlink.location)
                self.assertIsNotNone(link)
                name, first = link.group(1), int(link.group(2))
                span = str(row[4].value).split("–")
                length = int(span[-1]) - int(span[0]) + 1
                self.assertGreaterEqual(first, 2)
                self.assertLessEqual(first + length - 1, workbook[name].max_row)
                covered.setdefault(name, []).extend(range(first, first + length))
            self.assertTrue(minimum_sheets <= set(covered))
            for name, excel_rows in covered.items():
                self.assertEqual(sorted(excel_rows), list(range(2, workbook[name].max_row + 1)))
            for source in expected:
                self.assertNotIn(str(source), str(list(workbook["Evidence Sources"].values)))
        finally:
            workbook.close()

    def test_real_tally_zoho_registers_keep_exact_input_files(self):
        from apps.engine.tests.dump_paths import TALLY_XML, ZOHO_CSV

        outputs, catalog = self._pack([TALLY_XML, ZOHO_CSV])
        self._verify(outputs["purchase"], catalog, [TALLY_XML], {"Purchase register"})
        self._verify(outputs["sales"], catalog, [ZOHO_CSV], {"Sales register"})
        self._verify(outputs["books"], catalog, [TALLY_XML, ZOHO_CSV], {"Books"})

    def test_real_invoice_keeps_separate_header_and_line_item_positions(self):
        from apps.engine.tests.dump_paths import ACME

        outputs, catalog = self._pack([ACME])
        self._verify(outputs["purchase"], catalog, [ACME], {"Invoices", "Line items"})
        workbook = load_workbook(outputs["purchase"])
        try:
            roles = {row[1] for row in workbook["Evidence Sources"].iter_rows(min_row=2, values_only=True)}
            self.assertEqual(roles, {"Invoice header parser row", "Invoice line-item parser row"})
        finally:
            workbook.close()

    def test_real_sap_and_vendor_reports_keep_both_sources(self):
        from apps.engine.tests.fixtures_sap import fixture

        sap = fixture("synthetic_gl_line_items.csv")
        vendor = self.root / "Acme_Vendor_Statement_Jul2026.xlsx"
        book = Workbook()
        book.active.append(["Vendor statement", "Acme Traders"])
        book.active.append(["Invoice No", "Date", "Party Name", "Debit", "Credit", "Balance", "Narration"])
        book.active.append(["INV/001", "12-07-2026", "Acme Traders", 11800, 0, 111800, "July purchase"])
        book.save(vendor)
        book.close()
        outputs, catalog = self._pack([sap, vendor])
        self._verify(outputs["sap"], catalog, [sap, vendor], {"SAP reports"})

    def test_real_gst_returns_keep_exact_input_file_per_workbook(self):
        from apps.engine.tests.dump_paths import GSTR_1, GSTR_2B, GSTR_3B

        outputs, catalog = self._pack([GSTR_1, GSTR_2B, GSTR_3B], "29AABCR9603R1ZM")
        self._verify(outputs["gstr_1"], catalog, [GSTR_1], {"B2B", "HSN"})
        self._verify(outputs["gstr_2b"], catalog, [GSTR_2B], {"B2B"})
        self._verify(outputs["gstr_3b"], catalog, [GSTR_3B], {"Summary"})

    def test_real_gstr_2a_is_provisional_and_traces_its_own_file(self):
        from apps.engine.tests.test_gstr_2a import CLIENT_GSTIN, gstr_2a_payload

        gstr = self.root / "GSTR-2A_July.json"
        gstr.write_text(json.dumps(gstr_2a_payload()), encoding="utf-8")
        outputs, catalog = self._pack([gstr], CLIENT_GSTIN)
        self.assertNotIn("gstr_2b", outputs)
        self._verify(outputs["gstr_2a"], catalog, [gstr], {"B2B", "CDN"})

    def test_gst_filtered_sheets_keep_original_ordinals_not_filtered_positions(self):
        from apps.engine.pack.gstr_xlsx import write_gstr_2b

        rows = [
            {"invoice_number": "Normal", "document_type": "B2B"},
            {"invoice_number": "Note", "document_type": "CDNR", "flags": ["gstin_checksum"]},
            {"invoice_number": "Flagged", "document_type": "B2B", "flags": ["gstin_checksum"]},
        ]
        sources = [source_reference(91, "a" * 64, n) for n in range(1, 4)]
        path = self.root / "filtered.xlsx"
        write_gstr_2b(path, rows, source_refs=sources)
        book = load_workbook(path)
        try:
            rows = {row[0].hyperlink.location: row[4].value for row in book["Evidence Sources"].iter_rows(min_row=2)}
            self.assertEqual(rows, {
                "'B2B'!A2": 1, "'B2B'!A3": 3,
                "'CDN'!A2": 2, "'Flags'!A2": "2–3",
            })
        finally:
            book.close()
