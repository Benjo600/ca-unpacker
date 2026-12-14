"""Encrypted pack snapshots: round trip, failures, legacy compatibility."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class SnapshotEncryptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine
        from apps.engine.library import init_library

        reset_engine()
        init_library()
        self.pack = Path(self._tmp.name) / "exports" / "Acme Jul 2026"
        self.pack.mkdir(parents=True)
        (self.pack / "Purchase_Register.xlsx").write_bytes(b"PK\x03\x04 workbook")
        (self.pack / "Needs_Review.xlsx").write_bytes(b"PK\x03\x04 review")
        (self.pack / "cover.txt").write_text("Acme Traders 29AABCR9603R1ZM", encoding="utf-8")

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _snapshot(self, encrypt: bool = True) -> dict:
        from apps.engine import safety

        record = safety.snapshot(self.pack, reason="test", encrypt=encrypt)
        self.assertIsNotNone(record)
        return record

    def _folder(self, record: dict) -> Path:
        from apps.engine import safety

        return safety.snapshots_root() / record["id"]

    def test_content_and_manifest_are_encrypted(self) -> None:
        from apps.engine import safety

        record = self._snapshot()
        folder = self._folder(record)
        self.assertTrue(safety.snapshot_is_encrypted(record["id"]))
        marker = (folder / "format.json").read_text(encoding="utf-8")
        self.assertIn("vault-v1", marker)
        self.assertFalse((folder / "manifest.json").exists())
        self.assertTrue((folder / "manifest.json.vault").exists())
        for item in (folder / "content").rglob("*"):
            if item.is_file():
                self.assertNotIn(b"PK\x03\x04", item.read_bytes()[:4])
        self.assertNotIn(b"Acme Traders", (folder / "content" / "cover.txt").read_bytes())

    def test_restore_round_trip_verifies_hashes(self) -> None:
        from apps.engine import safety

        record = self._snapshot()
        moved = Path(self._tmp.name) / "live"
        result = safety.restore_snapshot(record["id"], moved)
        self.assertTrue(result["encrypted"])
        self.assertEqual(result["warning"], "")
        self.assertEqual((moved / "cover.txt").read_text(encoding="utf-8"),
                         "Acme Traders 29AABCR9603R1ZM")
        self.assertEqual((moved / "Purchase_Register.xlsx").read_bytes()[:4], b"PK\x03\x04")

    def test_rotation_keeps_old_snapshots_restorable(self) -> None:
        from apps.engine import crypto, safety

        record = self._snapshot()
        crypto.rotate()
        moved = Path(self._tmp.name) / "live2"
        safety.restore_snapshot(record["id"], moved)
        self.assertTrue((moved / "cover.txt").is_file())

    def test_a_wrong_key_refuses_and_leaves_the_target_untouched(self) -> None:
        from apps.engine import crypto, safety

        record = self._snapshot()
        live = Path(self._tmp.name) / "live3"
        live.mkdir()
        (live / "keep.txt").write_text("existing pack", encoding="utf-8")
        crypto._key_path().unlink()
        crypto.keyring()
        with self.assertRaises(Exception):
            safety.restore_snapshot(record["id"], live)
        self.assertEqual((live / "keep.txt").read_text(encoding="utf-8"), "existing pack")

    def test_corrupted_snapshot_is_refused_before_the_swap(self) -> None:
        from apps.engine import safety

        record = self._snapshot()
        folder = self._folder(record)
        target = folder / "content" / "cover.txt"
        data = bytearray(target.read_bytes())
        data[-3] ^= 0xFF
        target.write_bytes(bytes(data))
        live = Path(self._tmp.name) / "live4"
        live.mkdir()
        (live / "keep.txt").write_text("existing pack", encoding="utf-8")
        with self.assertRaises(Exception):
            safety.restore_snapshot(record["id"], live)
        self.assertEqual((live / "keep.txt").read_text(encoding="utf-8"), "existing pack")

    def test_a_legacy_snapshot_still_restores_with_a_warning(self) -> None:
        from apps.engine import safety

        record = self._snapshot(encrypt=False)
        self.assertFalse(safety.snapshot_is_encrypted(record["id"]))
        # Stored plaintext, and left untouched by restore.
        folder = self._folder(record)
        before = (folder / "content" / "cover.txt").read_bytes()
        live = Path(self._tmp.name) / "live5"
        result = safety.restore_snapshot(record["id"], live)
        self.assertFalse(result["encrypted"])
        self.assertIn("unencrypted", result["warning"])
        self.assertTrue((live / "cover.txt").is_file())
        self.assertEqual((folder / "content" / "cover.txt").read_bytes(), before)

    def test_no_staging_folder_survives_a_restore(self) -> None:
        from apps.engine import safety

        record = self._snapshot()
        root = Path(self._tmp.name) / "CAUnpacker" / ".private-staging-v1"
        before = {p.name for p in root.iterdir()} if root.is_dir() else set()
        safety.restore_snapshot(record["id"], Path(self._tmp.name) / "live6")
        after = {p.name for p in root.iterdir()} if root.is_dir() else set()
        self.assertEqual(after, before)


if __name__ == "__main__":
    unittest.main()
