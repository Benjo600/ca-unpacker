"""Encrypted catalogue (SQLCipher) readiness on disposable libraries.

These tests prove the runtime can create, read, reconcile, back up and recover an
encrypted SQLCipher catalogue, and can migrate an existing plaintext catalogue
without losing rows. No real customer library is used.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class CatalogueEncryptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self._env = mock.patch.dict(
            os.environ,
            {
                "LOCALAPPDATA": str(self.base / "profile"),
                "CA_UNPACKER_ENCRYPT_IMPORTS": "1",
                "CA_UNPACKER_ENCRYPT_CATALOGUE": "1",
            },
        )
        self._env.start()
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._env.stop()
        self._tmp.cleanup()

    def test_encrypted_catalogue_round_trip_reconciliation_and_export(self) -> None:
        from apps.engine import catalogue, preview, recon_report, vault
        from apps.engine.clients import create_client
        from apps.engine.db import StoredFile, get_session
        from apps.engine.dump import ingest_paths, start_job
        from apps.engine.firm import save_firm
        from apps.engine.library import get_db_path, resolve_storage_key
        from apps.engine.periods import create_period
        from apps.engine.pipeline import parse_period
        from apps.engine.recon_service import start_reconciliation
        from apps.engine.recon_workflows import run_reconciliation
        from apps.engine.settings import set_output_root
        from apps.engine.tests.dump_paths import ACME, GSTR_2B, ensure_sample_dump

        ensure_sample_dump()
        db_path = get_db_path()
        save_firm("Encrypted Firm")
        set_output_root(str(self.base / "exports"))
        client = create_client("Acme Traders", "29AABCR9603R1ZM")
        period = create_period(client["id"], "Jul 2026")
        inbox = self.base / "inbox"
        inbox.mkdir()
        for source in (ACME, GSTR_2B):
            shutil.copy2(source, inbox / source.name)
        job = start_job(period["id"])
        ingest_paths(job["id"], [str(inbox)])
        parsed = parse_period(period["id"])
        self.assertTrue(parsed and parsed.get("outputs"))

        raw = db_path.read_bytes()
        self.assertFalse(catalogue.is_plaintext_sqlite(db_path))
        self.assertNotIn(b"SQLite format 3", raw[:16])
        self.assertNotIn(b"Acme Traders", raw)
        self.assertNotIn(b"ACME/26-27/0142", raw)
        connection = sqlite3.connect(db_path)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("SELECT name FROM clients").fetchall()
        finally:
            connection.close()

        # Ordinary SQLAlchemy reads and writes still work through SQLCipher.
        session = get_session()
        try:
            stored = session.query(StoredFile).order_by(StoredFile.id).first()
            file_id = int(stored.id)
            stored_path = resolve_storage_key(stored.storage_key)
        finally:
            session.close()
        self.assertTrue(vault.is_encrypted(stored_path))
        previewed = preview.preview_file(file_id)
        self.assertTrue(previewed.get("ok"), previewed)

        workflow = run_reconciliation(period["id"], "gst_2b_invoices")
        self.assertTrue(workflow.get("available"), workflow)
        self.assertGreaterEqual(int((workflow.get("counts") or {}).get("matched") or 0), 1)
        started = start_reconciliation(
            period["id"], "gst_2b_invoices", background=False, actor="test"
        )
        self.assertTrue(started.get("available"), started)
        self.assertEqual(started.get("status"), "completed")
        run_id = int(started["id"])
        exported = recon_report.export_reconciliation(run_id)
        self.assertTrue(Path(exported["xlsx"]).is_file())
        self.assertTrue(Path(exported["pdf"]).is_file())
        self.assertTrue(catalogue.is_encrypted_database(db_path))

    def test_encrypted_catalogue_backup_restore_and_recovery_key(self) -> None:
        from apps.engine import backup, catalogue, crypto, recovery_key
        from apps.engine.clients import create_client
        from apps.engine.db import get_session, reset_engine
        from apps.engine.library import get_db_path
        from apps.engine.settings import set_output_root

        set_output_root(str(self.base / "exports"))
        create_client("Backup Client", "27AAPFU0939F1ZV")
        db_path = get_db_path()
        self.assertTrue(catalogue.is_encrypted_database(db_path))
        reset_engine()  # flush WAL so the backup contains a clean database
        record = backup.create_backup(self.base / "backups")
        self.assertEqual(len(backup.verify_backup(Path(record["path"]))["files"]), record["files"])
        # Export while the original profile can read its keyring.
        recovery = self.base / "recovery.carecovery"
        recovery_key.export_to(recovery, "encrypted catalogue recovery phrase")
        reset_engine()

        restored_root = self.base / "restored-profile"
        backup.restore_backup(Path(record["path"]), restored_root / "CAUnpacker")
        os.environ["LOCALAPPDATA"] = str(restored_root)
        # A copied library on another profile carries a DPAPI file that cannot
        # open here; the encrypted catalogue must refuse rather than replace it.
        key_path = restored_root / "CAUnpacker" / "keys" / "library.key"
        key_path.write_text("dpapi:sealed-on-another-profile", encoding="utf-8")
        with self.assertRaises(crypto.CryptoError):
            get_session()
        reset_engine()
        recovery_key.import_from(recovery, "encrypted catalogue recovery phrase")
        session = get_session()
        try:
            from apps.engine.db import Client

            names = [row.name for row in session.query(Client).all()]
            self.assertEqual(names, ["Backup Client"])
        finally:
            session.close()
        self.assertTrue(catalogue.is_encrypted_database(restored_root / "CAUnpacker" / "app.db"))

    def test_a_missing_or_unreadable_key_ring_refuses_without_replacing_it(self) -> None:
        from apps.engine import catalogue, crypto
        from apps.engine.clients import create_client
        from apps.engine.db import get_session, reset_engine

        create_client("Locked Client")
        db_path = Path(os.environ["LOCALAPPDATA"]) / "CAUnpacker" / "app.db"
        reset_engine()  # checkpoint WAL so the bytes compared are stable
        before = db_path.read_bytes()
        key_path = crypto._key_path()
        key_path.write_text("dpapi:sealed-on-another-profile", encoding="utf-8")
        sealed_before = key_path.read_text(encoding="utf-8")
        with self.assertRaises(crypto.CryptoError):
            get_session()
        self.assertEqual(key_path.read_text(encoding="utf-8"), sealed_before)
        self.assertEqual(db_path.read_bytes(), before)
        self.assertTrue(catalogue.is_encrypted_database(db_path))
        reset_engine()

    def test_migrating_an_existing_plaintext_catalogue_keeps_rows_and_rotation(self) -> None:
        from apps.engine import catalogue, crypto, migrations, vault_migrate
        from apps.engine.clients import create_client, list_clients
        from apps.engine.db import get_session, reset_engine
        from apps.engine.library import get_db_path
        from apps.engine.periods import create_period

        os.environ["CA_UNPACKER_ENCRYPT_CATALOGUE"] = "0"
        reset_engine()
        client = create_client("Legacy Client", "27AAPFU0939F1ZV")
        create_period(client["id"], "Jul 2026")
        db_path = get_db_path()
        self.assertTrue(catalogue.is_plaintext_sqlite(db_path))
        # A plaintext WAL sidecar may exist while the app has the file open.
        reset_engine()
        report = vault_migrate.migrate_database(db_path, apply=True)
        self.assertGreater(report["rows"], 0)
        self.assertTrue(catalogue.is_encrypted_database(db_path))
        backup_path = db_path.with_name(db_path.name + vault_migrate.DB_BACKUP_SUFFIX)
        self.assertTrue(backup_path.is_file())
        self.assertTrue(catalogue.is_plaintext_sqlite(backup_path))
        self.assertEqual(
            list(db_path.parent.glob(db_path.name + "-wal")), [],
            "plaintext WAL sidecar was left beside the encrypted catalogue",
        )

        # Opening has no env flag: the file itself proves it is encrypted.
        os.environ["CA_UNPACKER_ENCRYPT_CATALOGUE"] = "0"
        reset_engine()
        self.assertEqual([item["name"] for item in list_clients()], ["Legacy Client"])
        rotated = crypto.rotate()
        self.assertEqual(rotated["current"], "k2")
        reset_engine()
        self.assertEqual([item["name"] for item in list_clients()], ["Legacy Client"])

        # Schema migration backup of an encrypted database stays encrypted.
        backup_file = migrations.create_backup(db_path, 12, 13)
        self.assertTrue(backup_file.is_file())
        self.assertTrue(catalogue.is_encrypted_database(backup_file))
        plain_attempt = sqlite3.connect(backup_file)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                plain_attempt.execute("SELECT COUNT(*) FROM clients").fetchone()
        finally:
            plain_attempt.close()

        self.assertTrue(vault_migrate.cleanup_plaintext(db_path))
        self.assertFalse(backup_path.exists())
        reset_engine()
        session = get_session()
        try:
            from apps.engine.db import Client

            self.assertEqual(session.query(Client).count(), 1)
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
