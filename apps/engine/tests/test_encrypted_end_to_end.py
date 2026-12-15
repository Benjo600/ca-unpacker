"""Encrypted library end to end: import, parse, pack, reconcile and evidence.

A disposable library under a temporary LOCALAPPDATA stores every synthetic
document encrypted. The test proves the normal workflow still produces the
pack, the reconciliation result and the source-evidence crop, and that the
stored ciphertext and the customer's source files are never altered.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.tests.fixtures_stage5 import GOOD_GSTIN, invoice_lines, write_invoice_pdf

CLIENT_GSTIN = "29AABCR9603R1ZM"
INVOICE_NO = "ENC/26-27/0101"


class EncryptedLibraryEndToEndTests(unittest.TestCase):
    def setUp(self) -> None:
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        self._original_encrypt = os.environ.get("CA_UNPACKER_ENCRYPT_IMPORTS")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        os.environ["CA_UNPACKER_ENCRYPT_IMPORTS"] = "1"
        from apps.engine.db import reset_engine
        from apps.engine.firm import save_firm
        from apps.engine.clients import create_client
        from apps.engine.periods import create_period

        reset_engine()
        save_firm("Encrypted Test Firm")
        self.client = create_client("Acme Traders", gstin=CLIENT_GSTIN)
        self.period = create_period(self.client["id"], "Jul 2026")
        self.inbox = Path(self._tmp.name) / "inbox"
        self.inbox.mkdir()
        self.invoice = write_invoice_pdf(
            self.inbox / "Tax_Invoice_Enc.pdf",
            invoice_lines(
                invoice_no=INVOICE_NO,
                date="12/07/2026",
                taxable="10000.00",
                cgst="900.00",
                sgst="900.00",
                total="11800.00",
            ),
        )
        self.gstr = self.inbox / "GSTR-2B_Jul2026.json"
        self.gstr.write_text(
            json.dumps(
                {
                    "gstin": CLIENT_GSTIN,
                    "rtnprd": "072026",
                    "data": {
                        "docdata": {
                            "b2b": [
                                {
                                    "ctin": GOOD_GSTIN,
                                    "trdnm": "Acme Traders",
                                    "inv": [
                                        {
                                            "inum": INVOICE_NO,
                                            "dt": "12-07-2026",
                                            "val": 11800,
                                            "txval": 10000,
                                            "iamt": 0,
                                            "camt": 900,
                                            "samt": 900,
                                        }
                                    ],
                                }
                            ]
                        }
                    },
                }
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata
        if self._original_encrypt is None:
            os.environ.pop("CA_UNPACKER_ENCRYPT_IMPORTS", None)
        else:
            os.environ["CA_UNPACKER_ENCRYPT_IMPORTS"] = self._original_encrypt

    def _stored_files(self) -> dict[int, tuple[dict, Path]]:
        from apps.engine.db import StoredFile, get_session
        from apps.engine.library import resolve_storage_key

        session = get_session()
        try:
            rows = session.query(StoredFile).filter_by(period_id=self.period["id"]).all()
            result = {}
            for row in rows:
                result[row.id] = (
                    {
                        "id": row.id,
                        "name": row.original_name,
                        "kind": row.override_kind or row.detected_kind,
                        "outcome": row.parse_outcome,
                        "reason": row.classify_reason,
                    },
                    resolve_storage_key(row.storage_key),
                )
            return result
        finally:
            session.close()

    def _staging_entries(self) -> list[Path]:
        root = Path(self._tmp.name) / "CAUnpacker" / ".private-staging-v1"
        return list(root.rglob("*")) if root.is_dir() else []

    def test_encrypted_import_parse_pack_reconciliation_and_evidence(self) -> None:
        from apps.engine import vault
        from apps.engine.db import ExtractedRow, get_session
        from apps.engine.dump import ingest_paths, start_job
        from apps.engine.pipeline import get_source_crop, parse_period
        from apps.engine.recon_service import get_run_rows, start_reconciliation

        source_bytes = {
            "Tax_Invoice_Enc.pdf": self.invoice.read_bytes(),
            "GSTR-2B_Jul2026.json": self.gstr.read_bytes(),
        }
        staging_before = self._staging_entries()

        # 1. Import with encryption enabled: both library copies are encrypted
        #    and both are recognised and parsed.
        job = start_job(self.period["id"])
        ingest_result = ingest_paths(
            job["id"], [str(self.invoice), str(self.gstr)]
        )
        self.assertNotEqual(ingest_result.get("status"), "failed", ingest_result)

        stored = self._stored_files()
        self.assertEqual(len(stored), 2, stored)
        ciphertext_before = {}
        for file_id, (info, path) in stored.items():
            self.assertTrue(vault.is_encrypted(path), info)
            self.assertEqual(path.read_bytes()[:8], vault.MAGIC)
            ciphertext_before[file_id] = path.read_bytes()
            self.assertEqual(info["outcome"], "processed", info)
            self.assertIn(info["kind"], {"invoice", "gstr_2b"}, info)
            self.assertTrue(path.is_file())

        # Both source files the customer chose are untouched.
        self.assertEqual(self.invoice.read_bytes(), source_bytes["Tax_Invoice_Enc.pdf"])
        self.assertEqual(self.gstr.read_bytes(), source_bytes["GSTR-2B_Jul2026.json"])

        session = get_session()
        try:
            kinds = {
                row.kind
                for row in session.query(ExtractedRow)
                .filter_by(period_id=self.period["id"])
                .all()
            }
        finally:
            session.close()
        self.assertEqual(kinds, {"invoice", "gstr_2b"})

        # 2. Rebuild the pack through the normal pipeline.
        pack = parse_period(self.period["id"])
        self.assertIsNotNone(pack)
        pack_dir = Path(pack["path"])
        purchase_book = pack_dir / "Purchase_Register_Extracted.xlsx"
        self.assertTrue(purchase_book.is_file(), pack.get("outputs"))
        self.assertGreater(int(pack.get("row_count") or 0), 0)

        # 3. Run reconciliation against the encrypted library's catalogue.
        run = start_reconciliation(
            self.period["id"],
            "gst_2b_invoices",
            actor="reviewer@firm.in",
            background=False,
        )
        self.assertTrue(run.get("available"), run)
        self.assertEqual(run.get("status"), "completed", run)
        self.assertEqual(run["counts"]["matched"], 1, run["counts"])
        self.assertEqual(run["totals"]["records_processed"], 2, run["totals"])
        self.assertEqual(run["totals"]["open_exceptions"], 0, run["totals"])
        self.assertGreaterEqual(int(run.get("audit_count") or 0), 2)

        expected_id_by_name = {
            info["name"]: file_id for file_id, (info, _path) in stored.items()
        }
        source_ids = {
            source["file_id"] for source in run.get("source_files") or []
        }
        self.assertEqual(source_ids, set(expected_id_by_name.values()))
        dataset_ids = run.get("source_dataset_ids") or {}
        self.assertEqual(
            set(dataset_ids.get("left") or []),
            {expected_id_by_name["GSTR-2B_Jul2026.json"]},
        )
        self.assertEqual(
            set(dataset_ids.get("right") or []),
            {expected_id_by_name["Tax_Invoice_Enc.pdf"]},
        )

        rows = get_run_rows(run["id"], {"page_size": 20})
        self.assertEqual(rows["total"], 1, rows)
        matched = rows["rows"][0]
        self.assertEqual(matched["status"], "matched")
        self.assertTrue(matched["matched_fields"])
        self.assertEqual(matched["left"][0]["file_name"], "GSTR-2B_Jul2026.json")
        self.assertEqual(matched["right"][0]["file_name"], "Tax_Invoice_Enc.pdf")
        invoice_ref = matched["right"][0]
        self.assertEqual(
            invoice_ref["file_id"], expected_id_by_name["Tax_Invoice_Enc.pdf"]
        )
        gstr_ref = matched["left"][0]
        self.assertEqual(
            gstr_ref["file_id"], expected_id_by_name["GSTR-2B_Jul2026.json"]
        )

        # 4. Source evidence crop renders from the encrypted invoice and returns
        #    a real PNG without leaving a decrypted copy behind.
        crop = get_source_crop(
            int(invoice_ref["file_id"]),
            int(invoice_ref.get("source_page") or 1),
            invoice_ref.get("source_bbox") or "",
        )
        self.assertTrue(crop.get("ok"), crop)
        data_url = str(crop.get("data_url") or "")
        self.assertIn(",", data_url)
        png = base64.b64decode(data_url.split(",", 1)[1])
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png), 100)

        # 5. The encrypted stored copies and private staging are unchanged.
        for file_id, (_info, path) in stored.items():
            self.assertEqual(path.read_bytes(), ciphertext_before[file_id])
        self.assertEqual(self._staging_entries(), staging_before)
        self.assertEqual(
            self.invoice.read_bytes(), source_bytes["Tax_Invoice_Enc.pdf"]
        )
        self.assertEqual(self.gstr.read_bytes(), source_bytes["GSTR-2B_Jul2026.json"])


if __name__ == "__main__":
    unittest.main()
