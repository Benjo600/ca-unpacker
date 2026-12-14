"""Encrypted files flow through parsing without changing the parser."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class VaultParseIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.tests.dump_paths import ACME, ensure_sample_dump

        ensure_sample_dump()
        self.invoice = ACME
        self.root = Path(self._tmp.name) / "CAUnpacker"
        self.docs = self.root / "files"
        self.docs.mkdir(parents=True, exist_ok=True)
        self.stored = self.docs / "invoice.pdf"
        self.stored.write_bytes(self.invoice.read_bytes())

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def test_an_encrypted_document_parses_through_the_normal_dispatch(self) -> None:
        from apps.engine import vault, vault_migrate
        from apps.engine import pipeline

        original = self.stored.read_bytes()
        vault_migrate.migrate_file(self.stored, self.root, apply=True)
        self.assertTrue(vault.is_encrypted(self.stored))

        class Stored:
            id = 1
            period_id = None
            original_name = "invoice.pdf"

        with mock.patch.object(pipeline, "get_file_password", return_value=None):
            rows, meta = pipeline._dispatch_stored(Stored(), self.stored, "invoice")
        self.assertTrue(rows, "no rows parsed from the encrypted document")
        self.assertEqual(meta.get("record_count") or len(rows), len(rows))
        # The encrypted file is unchanged by reading it.
        self.assertTrue(vault.is_encrypted(self.stored))
        scratch = Path(self._tmp.name) / "check"
        copy = vault_migrate.restore_file(self.stored, scratch)
        self.assertEqual(copy.read_bytes(), original)

    def test_a_plaintext_document_still_parses_unchanged(self) -> None:
        from apps.engine import pipeline

        class Stored:
            id = 2
            period_id = None
            original_name = "invoice.pdf"

        with mock.patch.object(pipeline, "get_file_password", return_value=None):
            rows, _meta = pipeline._dispatch_stored(Stored(), self.stored, "invoice")
        self.assertTrue(rows)


if __name__ == "__main__":
    unittest.main()
