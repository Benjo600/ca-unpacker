"""Encrypted previews: every renderer, wrong key, corruption and cleanup."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class EncryptedPreviewTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        os.environ["CA_UNPACKER_ENCRYPT_IMPORTS"] = "1"
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.clients import create_client
        from apps.engine.periods import create_period
        from apps.engine.tests.dump_paths import (
            ACME, GSTR_2B, ensure_sample_dump,
        )

        ensure_sample_dump()
        self.client = create_client("Acme")
        self.period = create_period(self.client["id"], "Jul 2026")
        self.inbox = Path(self._tmp.name) / "inbox"
        self.inbox.mkdir()
        self.sources = {}
        for label, source in (("pdf", ACME), ("json", GSTR_2B)):
            target = self.inbox / source.name
            target.write_bytes(source.read_bytes())
            self.sources[label] = target
        # A real raster, drawn locally: the junk fixture is deliberately not an
        # image, so it cannot prove the image renderer.
        from PIL import Image

        image_path = self.inbox / "scan.png"
        Image.new("RGB", (60, 30), "white").save(image_path)
        self.sources["image"] = image_path
        # A real workbook, built locally so no fixture is needed.
        try:
            from openpyxl import Workbook

            book = Workbook()
            sheet = book.active
            sheet.append(["Invoice", "Amount"])
            sheet.append(["ACME/1", 1180])
            xlsx = self.inbox / "book.xlsx"
            book.save(xlsx)
            self.sources["sheet"] = xlsx
        except Exception:
            pass

    def tearDown(self) -> None:
        os.environ.pop("CA_UNPACKER_ENCRYPT_IMPORTS", None)
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _ingest(self, path: Path) -> int:
        from apps.engine.db import StoredFile, get_session
        from apps.engine.dump import ingest_paths, start_job

        job = start_job(self.period["id"])
        ingest_paths(job["id"], [str(path)])
        session = get_session()
        try:
            row = (
                session.query(StoredFile)
                .filter_by(original_name=path.name)
                .order_by(StoredFile.id.desc())
                .first()
            )
            self.assertIsNotNone(row, f"{path.name} was not imported")
            return int(row.id)
        finally:
            session.close()

    def _stored_path(self, file_id: int) -> Path:
        from apps.engine.db import StoredFile, get_session
        from apps.engine.library import resolve_storage_key

        session = get_session()
        try:
            row = session.get(StoredFile, file_id)
            return resolve_storage_key(row.storage_key)
        finally:
            session.close()

    def _staging_children(self) -> set[str]:
        try:
            root = Path(self._tmp.name) / "CAUnpacker" / ".private-staging-v1"
            return {p.name for p in root.iterdir()} if root.is_dir() else set()
        except OSError:
            return set()

    def _preview(self, file_id: int) -> dict:
        from apps.engine.preview import preview_file

        return preview_file(file_id)

    def test_pdf_preview_from_an_encrypted_source(self) -> None:
        from apps.engine import vault

        file_id = self._ingest(self.sources["pdf"])
        stored = self._stored_path(file_id)
        self.assertTrue(vault.is_encrypted(stored))
        before = stored.read_bytes()
        payload = self._preview(file_id)
        self.assertTrue(payload.get("ok"), payload)
        self.assertNotEqual(payload.get("preview_type"), "unsupported")
        self.assertEqual(stored.read_bytes(), before, "preview changed the stored file")

    def test_image_preview_from_an_encrypted_source(self) -> None:
        file_id = self._ingest(self.sources["image"])
        payload = self._preview(file_id)
        self.assertTrue(payload.get("ok"), payload)

    def test_json_preview_from_an_encrypted_source(self) -> None:
        file_id = self._ingest(self.sources["json"])
        payload = self._preview(file_id)
        self.assertTrue(payload.get("ok"), payload)

    def test_spreadsheet_preview_from_an_encrypted_source(self) -> None:
        source = self.sources.get("sheet")
        if source is None:
            self.skipTest("openpyxl unavailable")
        file_id = self._ingest(source)
        payload = self._preview(file_id)
        self.assertTrue(payload.get("ok"), payload)

    def test_a_plaintext_document_still_previews(self) -> None:
        os.environ.pop("CA_UNPACKER_ENCRYPT_IMPORTS", None)
        file_id = self._ingest(self.sources["pdf"])
        from apps.engine import vault

        self.assertFalse(vault.is_encrypted(self._stored_path(file_id)))
        payload = self._preview(file_id)
        self.assertTrue(payload.get("ok"), payload)

    def test_a_wrong_key_is_refused_and_the_file_is_untouched(self) -> None:
        from apps.engine import crypto

        file_id = self._ingest(self.sources["pdf"])
        stored = self._stored_path(file_id)
        before = stored.read_bytes()
        crypto._key_path().unlink()
        crypto.keyring()
        payload = self._preview(file_id)
        self.assertFalse(payload.get("ok"))
        self.assertIn("safely", str(payload.get("error", "")))
        self.assertEqual(stored.read_bytes(), before)

    def test_corrupted_ciphertext_is_refused(self) -> None:
        file_id = self._ingest(self.sources["pdf"])
        stored = self._stored_path(file_id)
        data = bytearray(stored.read_bytes())
        data[-10] ^= 0xFF
        stored.write_bytes(bytes(data))
        payload = self._preview(file_id)
        self.assertFalse(payload.get("ok"))
        self.assertIn("safely", str(payload.get("error", "")))

    def test_no_staging_folder_is_left_after_success_or_failure(self) -> None:
        before = self._staging_children()
        self._preview(self._ingest(self.sources["pdf"]))
        self.assertEqual(self._staging_children(), before)

    def test_an_interrupted_render_removes_the_decrypted_copy(self) -> None:
        from apps.engine import preview

        file_id = self._ingest(self.sources["pdf"])
        before = self._staging_children()
        original = preview._pdf_preview
        preview._pdf_preview = lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("simulated render interruption")
        )
        try:
            payload = preview.preview_file(file_id)
        finally:
            preview._pdf_preview = original
        self.assertFalse(payload.get("ok"))
        self.assertEqual(self._staging_children(), before)


if __name__ == "__main__":
    unittest.main()
