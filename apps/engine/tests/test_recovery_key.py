"""Recovery-key export, check and restore on a disposable library."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from apps.engine import crypto, recovery_key
from apps.engine.db import reset_engine
from apps.engine.library import get_library_path
from apps.engine.settings import load_settings


class RecoveryKeyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        reset_engine()
        self.folder = Path(self._tmp.name) / "saved"
        self.folder.mkdir()
        self.passphrase = "a long disposable passphrase"

    def tearDown(self) -> None:
        reset_engine()
        self._tmp.cleanup()

    def _export(self, name: str = "recovery.carecovery") -> Path:
        path = self.folder / name
        result = recovery_key.export_to(path, self.passphrase)
        self.assertTrue(result["path"])
        return path

    def test_status_before_any_export(self) -> None:
        status = recovery_key.status()
        self.assertTrue(status["keyring_ok"])
        self.assertEqual(status["keys"], 1)
        self.assertEqual(status["exported_at"], "")
        self.assertTrue(status["needs_export"])

    def test_export_writes_a_verified_file_and_records_it(self) -> None:
        path = self._export()
        self.assertTrue(path.is_file())
        blob = path.read_bytes()
        self.assertTrue(blob.startswith(crypto.MAGIC))
        opened = crypto.open_recovery(self.passphrase, blob)
        self.assertIn(crypto.keyring()["current"], opened["keys"])

        status = recovery_key.status()
        self.assertTrue(status["exported_at"])
        self.assertEqual(Path(status["exported_to"]), path)
        self.assertTrue(status["export_present"])
        self.assertFalse(status["needs_export"])
        self.assertNotIn(self.passphrase, path.read_text(encoding="latin-1"))

    def test_a_short_passphrase_is_refused_before_writing(self) -> None:
        path = self.folder / "short.carecovery"
        with self.assertRaises(recovery_key.RecoveryError):
            recovery_key.export_to(path, "short")
        self.assertFalse(path.exists())

    def test_export_inside_the_library_is_called_out(self) -> None:
        root = get_library_path()
        root.mkdir(parents=True, exist_ok=True)
        result = recovery_key.export_to(root / "inside.carecovery", self.passphrase)
        self.assertTrue(result["warnings"])
        self.assertIn("library folder", " ".join(result["warnings"]))

    def test_wrong_passphrase_writes_nothing_and_is_refused(self) -> None:
        recovery = crypto.export_recovery(self.passphrase)
        path = self.folder / "export.carecovery"
        path.write_bytes(recovery)
        with self.assertRaises(crypto.CryptoError):
            recovery_key.verify_from(path, "wrong passphrase entirely")
        with self.assertRaises(crypto.CryptoError):
            recovery_key.import_from(path, "wrong passphrase entirely")

    def test_tampered_and_oversized_files_are_refused(self) -> None:
        path = self.folder / "tampered.carecovery"
        recovery = crypto.export_recovery(self.passphrase)
        # The encrypted suffix is random; replacing it with a fixed byte can be a no-op.
        path.write_bytes(recovery[:-1] + bytes([recovery[-1] ^ 1]))
        with self.assertRaises(crypto.CryptoError):
            recovery_key.verify_from(path, self.passphrase)

        big = self.folder / "big.carecovery"
        big.write_bytes(b"x" * (recovery_key.MAX_RECOVERY_BYTES + 1))
        with self.assertRaises(recovery_key.RecoveryError):
            recovery_key.verify_from(big, self.passphrase)

    def test_an_unreadable_keyring_is_replaced_by_a_restore(self) -> None:
        blob = crypto.encrypt(b"recoverable document")
        path = self._export()
        crypto._key_path().write_text("not a keyring on this profile", encoding="utf-8")

        status = recovery_key.status()
        self.assertFalse(status["keyring_ok"])
        self.assertTrue(status["error"])

        checked = recovery_key.verify_from(path, self.passphrase)
        self.assertFalse(checked["local_keyring_readable"])

        result = recovery_key.import_from(path, self.passphrase)
        self.assertTrue(result["replaced"])
        self.assertEqual(crypto.decrypt(blob), b"recoverable document")
        self.assertTrue(recovery_key.status()["restored_at"])

    def test_a_different_library_requires_an_explicit_replace(self) -> None:
        blob = crypto.encrypt(b"old library document")
        path = self._export()
        crypto._key_path().unlink()
        crypto.keyring()  # a fresh, unrelated keyring

        checked = recovery_key.verify_from(path, self.passphrase)
        self.assertTrue(checked["needs_replace"])
        self.assertFalse(checked["same_library"])
        with self.assertRaises(crypto.CryptoError):
            recovery_key.import_from(path, self.passphrase)
        with self.assertRaises(crypto.CryptoError):
            crypto.decrypt(blob)

        result = recovery_key.import_from(path, self.passphrase, replace=True)
        self.assertTrue(result["replaced"])
        self.assertEqual(crypto.decrypt(blob), b"old library document")

    def test_a_newer_local_key_survives_an_older_restore(self) -> None:
        old = crypto.encrypt(b"before rotation")
        path = self._export()
        rotated = crypto.rotate()
        new = crypto.encrypt(b"after rotation")

        checked = recovery_key.verify_from(path, self.passphrase)
        self.assertFalse(checked["needs_replace"])
        result = recovery_key.import_from(path, self.passphrase)
        self.assertTrue(result["merged"])
        self.assertFalse(result["replaced"])
        self.assertEqual(set(result["keys"]), {"k1", rotated["current"]})
        self.assertEqual(crypto.decrypt(old), b"before rotation")
        self.assertEqual(crypto.decrypt(new), b"after rotation")
        self.assertEqual(load_settings().get("recovery_key_restored_at") is not None, True)

    def test_a_missing_or_empty_file_is_refused(self) -> None:
        with self.assertRaises(recovery_key.RecoveryError):
            recovery_key.verify_from("", self.passphrase)
        empty = self.folder / "empty.carecovery"
        empty.write_bytes(b"")
        with self.assertRaises(recovery_key.RecoveryError):
            recovery_key.verify_from(empty, self.passphrase)

    def test_missing_keyring_on_encrypted_library_is_not_recreated_by_status(self) -> None:
        from apps.engine import vault

        recovery = self._export()
        root = get_library_path()
        (root / "files").mkdir(parents=True, exist_ok=True)
        (root / "files" / "enc.pdf").write_bytes(vault.MAGIC + b"ciphertext")
        crypto._key_path().unlink(missing_ok=True)

        status = recovery_key.status()
        self.assertFalse(status["keyring_ok"])
        self.assertIn("missing", status["error"].lower())
        self.assertFalse(crypto._key_path().exists(), "status created a fresh keyring")

        restored = recovery_key.import_from(recovery, self.passphrase)
        self.assertTrue(restored["replaced"])
        self.assertTrue(recovery_key.status()["keyring_ok"])

    def test_missing_keyring_is_detected_from_an_encrypted_snapshot_only(
        self,
    ) -> None:
        recovery = self._export()
        root = get_library_path()
        snapshot = root / "safety" / "snapshots" / "20260101T000000-aaaaaaaa"
        snapshot.mkdir(parents=True, exist_ok=True)
        (snapshot / "format.json").write_text(
            '{"format": "vault-v1", "id": "20260101T000000-aaaaaaaa"}',
            encoding="utf-8",
        )
        crypto._key_path().unlink(missing_ok=True)

        status = recovery_key.status()
        self.assertFalse(status["keyring_ok"])
        self.assertIn("missing", status["error"].lower())
        self.assertFalse(crypto._key_path().exists())
        self.assertTrue(recovery_key.import_from(recovery, self.passphrase)["replaced"])


if __name__ == "__main__":
    unittest.main()
