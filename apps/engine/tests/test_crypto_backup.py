"""Encrypted backups, key rotation and recovery."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class CryptoBackupTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()
        self.dest = Path(self._tmp.name) / "backups"

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def test_a_blob_round_trips(self) -> None:
        from apps.engine import crypto

        blob = crypto.encrypt(b"client statement", aad=b"test")
        self.assertTrue(blob.startswith(crypto.MAGIC))
        self.assertEqual(crypto.decrypt(blob, aad=b"test"), b"client statement")
        self.assertNotIn(b"client statement", blob)

    def test_a_different_keyring_cannot_open_it(self) -> None:
        from apps.engine import crypto

        blob = crypto.encrypt(b"secret")
        # Simulate another machine's keyring.
        path = crypto._key_path()
        path.unlink()
        crypto.keyring()
        with self.assertRaises(crypto.CryptoError):
            crypto.decrypt(blob)

    def test_rotation_keeps_old_archives_readable(self) -> None:
        from apps.engine import crypto

        before = crypto.encrypt(b"old backup")
        result = crypto.rotate()
        self.assertEqual(result["current"], "k2")
        self.assertEqual(crypto.decrypt(before), b"old backup")
        after = crypto.encrypt(b"new backup")
        self.assertEqual(crypto.decrypt(after), b"new backup")
        self.assertNotEqual(before[:12], after[:12])

    def test_a_passphrase_recovery_export_restores_the_keyring(self) -> None:
        from apps.engine import crypto

        blob = crypto.encrypt(b"recoverable")
        recovery = crypto.export_recovery("a long recovery passphrase")
        crypto._key_path().unlink()
        crypto.keyring()  # a fresh, unrelated keyring
        with self.assertRaises(crypto.CryptoError):
            crypto.decrypt(blob)
        crypto.import_recovery("a long recovery passphrase", recovery)
        self.assertEqual(crypto.decrypt(blob), b"recoverable")

    def test_the_wrong_recovery_passphrase_is_refused(self) -> None:
        from apps.engine import crypto

        recovery = crypto.export_recovery("correct horse battery")
        with self.assertRaises(crypto.CryptoError):
            crypto.import_recovery("wrong passphrase entirely", recovery)

    def test_a_short_recovery_passphrase_is_refused(self) -> None:
        from apps.engine import crypto

        with self.assertRaises(crypto.CryptoError):
            crypto.export_recovery("short")

    def test_backup_restore_round_trip(self) -> None:
        from apps.engine import backup, library

        root = library.get_library_path()
        root.mkdir(parents=True, exist_ok=True)
        (root / "library").mkdir(exist_ok=True)
        (root / "library" / "invoice.pdf").write_bytes(b"%PDF client data")
        (root / "settings.json").write_text('{"k": "v"}', encoding="utf-8")

        record = backup.create_backup(self.dest)
        self.assertTrue(Path(record["path"]).is_file())
        self.assertEqual(record["files"], 2)
        raw = Path(record["path"]).read_bytes()
        self.assertNotIn(b"%PDF client data", raw)

        manifest = backup.verify_backup(Path(record["path"]))
        self.assertEqual(len(manifest["files"]), 2)

        (root / "library" / "invoice.pdf").unlink()
        (root / "settings.json").unlink()
        result = backup.restore_backup(Path(record["path"]), root, overwrite=True)
        self.assertEqual(result["restored"], 2)
        self.assertEqual((root / "library" / "invoice.pdf").read_bytes(), b"%PDF client data")

    def test_restore_refuses_a_non_empty_folder(self) -> None:
        from apps.engine import backup, library

        root = library.get_library_path()
        root.mkdir(parents=True, exist_ok=True)
        (root / "settings.json").write_text("{}", encoding="utf-8")
        record = backup.create_backup(self.dest)
        with self.assertRaises(backup.BackupError):
            backup.restore_backup(Path(record["path"]), root)

    def test_a_tampered_archive_is_refused(self) -> None:
        from apps.engine import backup, library

        root = library.get_library_path()
        root.mkdir(parents=True, exist_ok=True)
        (root / "settings.json").write_text("{}", encoding="utf-8")
        record = backup.create_backup(self.dest)
        path = Path(record["path"])
        data = bytearray(path.read_bytes())
        data[-5] ^= 0xFF
        path.write_bytes(bytes(data))
        with self.assertRaises(backup.BackupError):
            backup.verify_backup(path)

    def test_an_unsafe_backup_path_is_refused(self) -> None:
        from apps.engine import backup

        self.assertIsNone(backup._safe_relative("../outside.txt"))
        self.assertIsNone(backup._safe_relative("C:/Windows/x.dll"))
        self.assertIsNone(backup._safe_relative("/etc/passwd"))
        self.assertEqual(backup._safe_relative("library/a.pdf"), "library/a.pdf")

    def test_a_later_bad_entry_leaves_the_restore_destination_untouched(self) -> None:
        import hashlib
        import io
        import zipfile

        from apps.engine import backup

        good = b"first restore candidate"
        manifest = {
            "format": 1,
            "files": [
                {
                    "path": "library/good.pdf",
                    "size": len(good),
                    "sha256": hashlib.sha256(good).hexdigest(),
                },
                {
                    "path": "../escape.pdf",
                    "size": 4,
                    "sha256": hashlib.sha256(b"evil").hexdigest(),
                },
            ],
        }
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr(backup.MANIFEST_NAME, __import__("json").dumps(manifest))
            archive.writestr("library/good.pdf", good)
            archive.writestr("../escape.pdf", b"evil")
        buffer.seek(0)
        path = self.dest / "unsafe.caenc"
        self.dest.mkdir(parents=True, exist_ok=True)
        backup._encrypt_stream(buffer, path)
        destination = Path(self._tmp.name) / "restored"
        with self.assertRaises(backup.BackupError):
            backup.restore_backup(path, destination)
        self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
