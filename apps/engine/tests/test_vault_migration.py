"""Proof of the live-encryption migration on disposable data.

No customer library is touched: every test builds a throwaway library under a
temporary LOCALAPPDATA and uses the repository's synthetic test documents.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TEST_DUMP = ROOT / "test-dump"


def _documents(limit: int = 8) -> list[Path]:
    found: list[Path] = []
    for folder in ("03-invoices", "01-banks-digital", "04-gst-json"):
        base = TEST_DUMP / folder
        if base.is_dir():
            found.extend(sorted(p for p in base.iterdir() if p.is_file())[:4])
    return found[:limit]


class VaultMigrationProof(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine import library
        from apps.engine.db import reset_engine

        reset_engine()
        self.root = library.get_library_path()
        self.docs = self.root / "files"
        self.docs.mkdir(parents=True, exist_ok=True)
        self.paths: list[Path] = []
        self.sources = _documents()
        self.assertTrue(self.sources, "no synthetic documents available")
        for index, source in enumerate(self.sources):
            target = self.docs / f"doc-{index}{source.suffix}"
            shutil.copy2(source, target)
            self.paths.append(target)
        self.db = self.root / "app.db"
        self._seed_database()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _seed_database(self) -> None:
        conn = sqlite3.connect(self.db)
        conn.executescript(
            """
            CREATE TABLE clients (id INTEGER PRIMARY KEY, name TEXT, gstin TEXT);
            CREATE TABLE files (id INTEGER PRIMARY KEY, storage_key TEXT, size INTEGER);
            CREATE TABLE extracted_rows (id INTEGER PRIMARY KEY, payload_json TEXT);
            """
        )
        conn.execute("INSERT INTO clients VALUES (1, 'Acme Traders', '29AABCR9603R1ZM')")
        conn.execute("INSERT INTO clients VALUES (2, 'Mehta Exports', NULL)")
        for index in range(5):
            conn.execute(
                "INSERT INTO extracted_rows VALUES (?, ?)",
                (index + 1, '{"amount": %d, "narration": "NEFT \\u20b9"}' % (index * 100)),
            )
        for index, source in enumerate(self.sources):
            conn.execute(
                "INSERT INTO files VALUES (?, ?, ?)",
                (index + 1, f"files/doc-{index}{source.suffix}", source.stat().st_size),
            )
        conn.commit()
        conn.close()

    def test_a_file_round_trips_and_the_original_disappears_only_after_verify(self) -> None:
        from apps.engine import vault, vault_migrate

        target = self.paths[0]
        original = target.read_bytes()
        entry = vault_migrate.migrate_file(target, self.root, apply=True)
        self.assertEqual(entry["state"], "verified")
        self.assertTrue(vault.is_encrypted(target))
        self.assertNotIn(b"%PDF", target.read_bytes()[:8])
        scratch = Path(self._tmp.name) / "scratch"
        copy = vault_migrate.restore_file(target, scratch)
        self.assertEqual(copy.read_bytes(), original)

    def test_a_failed_verification_leaves_the_original_untouched(self) -> None:
        from apps.engine import vault, vault_migrate

        target = self.paths[1]
        original = target.read_bytes()
        original_verify = vault.decrypt_file
        vault.decrypt_file = lambda *a, **k: (_ for _ in ()).throw(
            vault.VaultError("simulated verification failure")
        )
        try:
            with self.assertRaises(vault.VaultError):
                vault_migrate.migrate_file(target, self.root, apply=True)
        finally:
            vault.decrypt_file = original_verify
        self.assertEqual(target.read_bytes(), original)
        self.assertFalse(vault.is_encrypted(target))

    def test_an_interrupted_run_resumes(self) -> None:
        from apps.engine import vault, vault_migrate

        target = self.paths[2]
        leftover = target.with_name(target.name + ".enc-tmp")
        leftover.write_bytes(b"half written")
        vault_migrate.migrate_file(target, self.root, apply=True)
        self.assertTrue(vault.is_encrypted(target))
        self.assertFalse(leftover.exists())

    def test_an_encrypted_file_is_verified_on_resume(self) -> None:
        from apps.engine import vault_migrate

        target = self.paths[3]
        vault_migrate.migrate_file(target, self.root, apply=True)
        again = vault_migrate.migrate_file(target, self.root, apply=True)
        self.assertEqual(again["state"], "verified")

    def test_a_different_key_cannot_open_the_file(self) -> None:
        from apps.engine import crypto, vault, vault_migrate

        target = self.paths[4]
        vault_migrate.migrate_file(target, self.root, apply=True)
        crypto._key_path().unlink()
        crypto.keyring()
        with self.assertRaises(vault.VaultError):
            vault.decrypt_file(
                target, Path(self._tmp.name) / "never.bin"
            )

    def test_recovery_export_is_verified_without_writing(self) -> None:
        from apps.engine import crypto

        blob = crypto.export_recovery("a long disposable passphrase")
        before = crypto.keyring()
        result = crypto.verify_recovery("a long disposable passphrase", blob)
        self.assertEqual(result["current"], before["current"])
        self.assertEqual(crypto.keyring(), before)
        with self.assertRaises(crypto.CryptoError):
            crypto.verify_recovery("wrong passphrase entirely", blob)

    def test_database_migration_has_parity_and_keeps_the_plaintext_backup(self) -> None:
        from apps.engine import vault_migrate

        report = vault_migrate.migrate_database(self.db, apply=True)
        self.assertEqual(report["tables"], 3)
        self.assertEqual(report["rows"], 2 + 5 + len(self.sources))
        self.assertTrue((self.root / "app.db.premaintenance").is_file())
        conn = sqlite3.connect(self.db)
        try:
            with self.assertRaises(sqlite3.DatabaseError):
                conn.execute("SELECT COUNT(*) FROM clients").fetchone()
        finally:
            conn.close()
        self.assertTrue(vault_migrate.cleanup_plaintext(self.db))
        self.assertFalse((self.root / "app.db.premaintenance").exists())

    def test_cleanup_is_refused_without_a_journal_record(self) -> None:
        from apps.engine import vault_migrate

        with self.assertRaises(vault_migrate.MigrationError):
            vault_migrate.cleanup_plaintext(self.db)

    def test_encrypting_a_batch_measuring_time(self) -> None:
        from apps.engine import vault_migrate

        started = time.monotonic()
        for path in sorted(self.docs.iterdir()):
            vault_migrate.migrate_file(path, self.root, apply=True)
        elapsed = time.monotonic() - started
        total = sum(path.stat().st_size for path in self.sources)
        print(
            f"\nphase5 perf: {len(self.sources)} documents, "
            f"{total / 1e6:.2f} MB encrypted+verified in {elapsed:.2f}s "
            f"({len(self.sources) / elapsed:.1f} docs/s)"
        )
        self.assertLess(elapsed, 60)

    def test_a_large_document_round_trips(self) -> None:
        from apps.engine import vault

        big = self.root / "files" / "large.bin"
        big.write_bytes(os.urandom(20 * 1024 * 1024))
        started = time.monotonic()
        info = vault.encrypt_file(big, big.with_suffix(".enc"))
        out = Path(self._tmp.name) / "large.out"
        vault.decrypt_file(big.with_suffix(".enc"), out)
        elapsed = time.monotonic() - started
        print(f"phase5 perf: 20 MB round trip {elapsed:.2f}s")
        self.assertEqual(out.read_bytes(), big.read_bytes())
        self.assertLess(elapsed, 30)


if __name__ == "__main__":
    unittest.main()
