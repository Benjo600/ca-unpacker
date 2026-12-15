"""Fresh-profile recovery run on disposable copies of a library.

A Windows profile reset leaves the copied library's DPAPI-sealed key file
unreadable. These tests build a throwaway source library, copy it into a new
profile folder, replace the copied key file with a blob sealed on another
profile, and prove that the recovery file restores access to encrypted
documents, snapshots and backups. No real profile or customer library is used.
"""

from __future__ import annotations

import base64
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class FreshProfileRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.passphrase = "fresh profile recovery passphrase"
        self.old_profile = self.base / "old-profile"
        self.new_profile = self.base / "new-profile"
        os.environ["LOCALAPPDATA"] = str(self.old_profile)
        os.environ["CA_UNPACKER_ENCRYPT_IMPORTS"] = "1"

        from apps.engine import backup, crypto, library, recovery_key, safety, vault
        from apps.engine.clients import create_client
        from apps.engine.db import StoredFile, get_session, reset_engine
        from apps.engine.dump import ingest_paths, start_job
        from apps.engine.periods import create_period
        from apps.engine.pipeline import parse_period
        from apps.engine.tests.dump_paths import ACME, ensure_sample_dump

        ensure_sample_dump()
        reset_engine()
        self.original_document = ACME.read_bytes()

        client = create_client("Recovery Client")
        period = create_period(client["id"], "Jul 2026")
        self.period_id = period["id"]

        inbox = self.base / "inbox"
        inbox.mkdir()
        source = inbox / "Acme.pdf"
        source.write_bytes(self.original_document)
        job = start_job(self.period_id)
        ingest_paths(job["id"], [str(source)])

        session = get_session()
        try:
            row = session.query(StoredFile).filter_by(period_id=self.period_id).first()
            self.assertIsNotNone(row and row.storage_key, "no encrypted library copy was stored")
            stored = library.resolve_storage_key(row.storage_key)
        finally:
            session.close()
        self.assertTrue(vault.is_encrypted(stored), "the imported library copy is plaintext")
        self.assertNotIn(b"%PDF", stored.read_bytes()[:8])
        parsed = parse_period(self.period_id)
        self.assertIsNotNone(parsed)
        self.assertGreaterEqual(int(parsed.get("row_count") or 0), 1)

        # Rotate after the import so recovery must restore both the old key
        # (the document) and the current key (the snapshot and backup).
        rotated = crypto.rotate()
        self.old_keyring = crypto.keyring()
        self.assertEqual(rotated["keys"], ["k1", "k2"])

        self.pack_files = {
            "Purchase_Register.xlsx": b"PK\x03\x04 purchase register",
            "Needs_Review.xlsx": b"PK\x03\x04 needs review",
            "cover.txt": b"Recovery Client 29AABCR9603R1ZM",
        }
        pack = self.base / "exports" / "Recovery Pack"
        pack.mkdir(parents=True)
        for name, payload in self.pack_files.items():
            (pack / name).write_bytes(payload)
        record = safety.snapshot(pack, reason="fresh-profile-run", encrypt=True)
        self.assertIsNotNone(record)
        self.snapshot_id = record["id"]

        backup_record = backup.create_backup(self.base / "backups")
        self.backup_path = Path(backup_record["path"])
        self.backup_file_count = backup_record["files"]

        external = self.base / "external"
        external.mkdir()
        self.recovery_path = external / recovery_key.suggested_filename()
        recovery_key.export_to(self.recovery_path, self.passphrase)

        self.old_root = self.old_profile / "CAUnpacker"
        self.stored_relative = stored.relative_to(self.old_root)
        self.sealed_old_key = (
            "dpapi:"
            + base64.b64encode(b"sealed by another Windows profile").decode("ascii")
        )

        # Close the source library cleanly, then copy the whole folder as a
        # fresh Windows profile would receive it.
        reset_engine()
        shutil.copytree(self.old_root, self.new_profile / "CAUnpacker")

    def tearDown(self) -> None:
        os.environ.pop("CA_UNPACKER_ENCRYPT_IMPORTS", None)
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _open_fresh_profile(self) -> None:
        from apps.engine.db import reset_engine

        self.new_root = self.new_profile / "CAUnpacker"
        self.new_stored = self.new_root / self.stored_relative
        # The copied key file was sealed by DPAPI on the old profile and cannot
        # be opened here. Replace any key created during this test run with the
        # same unreadable blob so every test starts from the reset state.
        (self.new_root / "keys" / "library.key").write_text(
            self.sealed_old_key, encoding="utf-8"
        )
        os.environ["LOCALAPPDATA"] = str(self.new_profile)
        reset_engine()

    def test_fresh_profile_refuses_wrong_passphrase_and_keeps_library_locked(self) -> None:
        from apps.engine import crypto, recovery_key, safety, vault, vault_access

        self._open_fresh_profile()
        key_path = self.new_root / "keys" / "library.key"
        stored_before = self.new_stored.read_bytes()

        status = recovery_key.status()
        self.assertFalse(status["keyring_ok"])
        self.assertTrue(status["error"])
        self.assertNotIn(self.passphrase, str(status))
        self.assertEqual(key_path.read_text(encoding="utf-8"), self.sealed_old_key)

        with self.assertRaises(crypto.CryptoError):
            recovery_key.verify_from(self.recovery_path, "the wrong passphrase entirely")
        with self.assertRaises(crypto.CryptoError):
            recovery_key.import_from(self.recovery_path, "the wrong passphrase entirely")
        self.assertFalse(recovery_key.status()["keyring_ok"])
        self.assertEqual(key_path.read_text(encoding="utf-8"), self.sealed_old_key)
        self.assertEqual(self.new_stored.read_bytes(), stored_before)

        out = self.base / "never-written.pdf"
        with self.assertRaises(crypto.CryptoError):
            vault.decrypt_file(self.new_stored, out)
        self.assertFalse(out.exists())
        with self.assertRaises(crypto.CryptoError):
            with vault_access.readable(self.new_stored) as readable:
                readable.read_bytes()
        locked_pack = self.base / "locked-pack"
        with self.assertRaises(ValueError):
            safety.restore_snapshot(self.snapshot_id, locked_pack, protect_current=False)
        self.assertFalse(locked_pack.exists())
        staging_root = self.new_root / ".private-staging-v1"
        if staging_root.is_dir():
            self.assertEqual(list(staging_root.iterdir()), [])

    def test_correct_recovery_key_restores_everything_and_survives_restart(self) -> None:
        from apps.engine import backup, crypto, recovery_key, safety, vault, vault_access
        from apps.engine.db import reset_engine
        from apps.engine.pipeline import parse_period

        self._open_fresh_profile()

        checked = recovery_key.verify_from(self.recovery_path, self.passphrase)
        self.assertFalse(checked["local_keyring_readable"])
        self.assertFalse(checked["needs_replace"])
        self.assertEqual(checked["keys"], ["k1", "k2"])
        self.assertEqual(checked["current"], "k2")
        # Checking is read-only: the copied key file is still unreadable.
        self.assertFalse(recovery_key.status()["keyring_ok"])

        restored = recovery_key.import_from(self.recovery_path, self.passphrase)
        self.assertTrue(restored["replaced"])
        self.assertFalse(restored["merged"])
        self.assertEqual(restored["keys"], ["k1", "k2"])
        self.assertEqual(restored["current"], self.old_keyring["current"])

        status = recovery_key.status()
        self.assertTrue(status["keyring_ok"])
        self.assertEqual(status["keys"], 2)
        self.assertEqual(status["current"], "k2")
        self.assertTrue(status["restored_at"])
        self.assertEqual(Path(status["restored_from"]), self.recovery_path.resolve())
        self.assertTrue(status["export_present"])

        # The encrypted document written under the old key is readable and
        # parses through the normal pipeline again.
        with vault_access.readable(self.new_stored) as readable:
            staged = readable
            self.assertEqual(readable.read_bytes(), self.original_document)
        self.assertFalse(staged.exists())
        self.assertTrue(vault.is_encrypted(self.new_stored))
        parsed = parse_period(self.period_id)
        self.assertIsNotNone(parsed)
        self.assertGreaterEqual(int(parsed.get("row_count") or 0), 1)

        restored_pack = self.base / "restored-pack"
        result = safety.restore_snapshot(self.snapshot_id, restored_pack, protect_current=False)
        self.assertTrue(result["encrypted"])
        self.assertEqual(result["warning"], "")
        for name, payload in self.pack_files.items():
            self.assertEqual((restored_pack / name).read_bytes(), payload)

        manifest = backup.verify_backup(self.backup_path)
        self.assertEqual(len(manifest["files"]), self.backup_file_count)
        restored_backup = self.base / "restored-backup"
        backup_result = backup.restore_backup(self.backup_path, restored_backup)
        self.assertEqual(backup_result["restored"], self.backup_file_count)
        from_backup = restored_backup / self.stored_relative
        self.assertTrue(vault.is_encrypted(from_backup))
        out = self.base / "from-backup.pdf"
        vault.decrypt_file(from_backup, out)
        self.assertEqual(out.read_bytes(), self.original_document)

        staging_root = self.new_root / ".private-staging-v1"
        if staging_root.is_dir():
            self.assertEqual(list(staging_root.iterdir()), [])

        # A second launch on the restored profile reloads the sealed keyring.
        reset_engine()
        again = recovery_key.status()
        self.assertTrue(again["keyring_ok"])
        self.assertEqual(again["keys"], 2)
        self.assertEqual(again["current"], "k2")
        with vault_access.readable(self.new_stored) as readable:
            self.assertEqual(readable.read_bytes(), self.original_document)
        self.assertEqual(crypto.keyring()["current"], "k2")


if __name__ == "__main__":
    unittest.main()
