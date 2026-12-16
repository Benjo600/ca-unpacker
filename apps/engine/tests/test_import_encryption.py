"""Import-level encryption: success, refusal and interruption."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ImportEncryptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        os.environ["CA_UNPACKER_ENCRYPT_IMPORTS"] = "1"
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.clients import create_client
        from apps.engine.periods import create_period
        from apps.engine.tests.dump_paths import ACME, ensure_sample_dump

        ensure_sample_dump()
        self.inbox = Path(self._tmp.name) / "inbox"
        self.inbox.mkdir()
        self.source = self.inbox / "Acme.pdf"
        self.source.write_bytes(ACME.read_bytes())
        self.client = create_client("Acme")
        self.period = create_period(self.client["id"], "Jul 2026")

    def tearDown(self) -> None:
        os.environ.pop("CA_UNPACKER_ENCRYPT_IMPORTS", None)
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _ingest(self):
        from apps.engine.dump import ingest_paths, start_job

        job = start_job(self.period["id"])
        ingest_paths(job["id"], [str(self.source)])
        return job

    def _stored_path(self) -> Path | None:
        from apps.engine.db import StoredFile, get_session
        from apps.engine.library import resolve_storage_key

        session = get_session()
        try:
            row = session.query(StoredFile).filter_by(period_id=self.period["id"]).first()
            if row is None or not row.storage_key:
                return None
            return resolve_storage_key(row.storage_key)
        finally:
            session.close()

    def test_an_imported_document_is_encrypted_and_parses(self) -> None:
        from apps.engine import vault
        from apps.engine.db import StoredFile, get_session
        from apps.engine.pipeline import parse_period

        self._ingest()
        stored = self._stored_path()
        self.assertIsNotNone(stored, "no library copy was stored")
        self.assertTrue(vault.is_encrypted(stored), "the stored copy is plaintext")
        self.assertNotIn(b"%PDF", stored.read_bytes()[:8])
        # The source the customer chose is never modified.
        self.assertEqual(self.source.read_bytes()[:4], b"%PDF")
        session = get_session()
        try:
            row = session.query(StoredFile).filter_by(period_id=self.period["id"]).one()
            self.assertEqual(row.detected_kind, "invoice")
            self.assertEqual(row.parse_outcome, "processed")
            self.assertGreaterEqual(int(row.parse_row_count or 0), 1)
        finally:
            session.close()
        result = parse_period(self.period["id"])
        self.assertIsNotNone(result)
        keys = {item["key"] for item in (result.get("outputs") or [])}
        self.assertIn("purchase", keys)

    def test_a_failed_encryption_stores_nothing_and_keeps_the_source(self) -> None:
        from apps.engine import vault_migrate

        original = self.source.read_bytes()
        calls = {"n": 0}
        real = vault_migrate.migrate_file

        def failing(path, root, **kwargs):
            calls["n"] += 1
            raise RuntimeError("simulated encryption failure")

        vault_migrate.migrate_file = failing
        try:
            self._ingest()
        finally:
            vault_migrate.migrate_file = real
        self.assertGreater(calls["n"], 0, "import did not attempt encryption")
        self.assertEqual(self.source.read_bytes(), original, "the source was damaged")
        self.assertIsNone(self._stored_path(), "a failed file was left in the library")

    def test_encryption_failure_does_not_register_plaintext_bytes(self) -> None:
        from apps.engine import vault_migrate

        real = vault_migrate.migrate_file
        vault_migrate.migrate_file = lambda *a, **k: (_ for _ in ()).throw(
            RuntimeError("simulated failure")
        )
        try:
            self._ingest()
        finally:
            vault_migrate.migrate_file = real
        library_files = Path(self._tmp.name) / "CAUnpacker" / "files"
        leftovers = [p for p in library_files.rglob("*") if p.is_file()]
        self.assertEqual(leftovers, [], f"plaintext left behind: {leftovers}")


if __name__ == "__main__":
    unittest.main()
