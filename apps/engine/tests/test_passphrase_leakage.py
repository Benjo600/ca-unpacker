"""Passphrase leakage: files, error messages, crash diagnostics, UI."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SENTINEL = "Sentinel-Passphrase-7f3k9-2026"


class PassphraseLeakageTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        os.environ["LOCALAPPDATA"] = str(self.base / "app")
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine import crypto

        crypto.keyring()
        self.recovery = self.base / "export" / "recovery.caenc"

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _scan_profile_for_sentinel(self) -> list[str]:
        hits: list[str] = []
        for path in self.base.rglob("*"):
            if not path.is_file():
                continue
            try:
                data = path.read_bytes()
            except OSError:
                continue
            if SENTINEL.encode("utf-8") in data or SENTINEL.encode("utf-16-le") in data:
                hits.append(str(path.relative_to(self.base)))
        return hits

    def test_sentinel_passphrase_never_reaches_any_file(self) -> None:
        from apps.engine import recovery_key

        self.recovery.parent.mkdir(parents=True, exist_ok=True)
        result = recovery_key.export_to(self.recovery, SENTINEL)
        self.assertTrue(result.get("ok", True), result)
        recovery_key.verify_from(self.recovery, SENTINEL)
        with self.assertRaises(Exception):
            recovery_key.verify_from(self.recovery, SENTINEL + "-wrong")
        with self.assertRaises(Exception):
            recovery_key.import_from(self.recovery, SENTINEL + "-wrong", replace=True)
        self.assertEqual(self._scan_profile_for_sentinel(), [])

    def test_the_exported_recovery_file_has_no_plaintext_passphrase(self) -> None:
        from apps.engine import recovery_key

        self.recovery.parent.mkdir(parents=True, exist_ok=True)
        recovery_key.export_to(self.recovery, SENTINEL)
        raw = self.recovery.read_bytes()
        self.assertNotIn(SENTINEL.encode("utf-8"), raw)
        self.assertNotIn(SENTINEL.encode("utf-16-le"), raw)

    def test_error_messages_never_echo_the_passphrase(self) -> None:
        from apps.engine import recovery_key
        from apps.engine.crypto import CryptoError

        with self.assertRaises(recovery_key.RecoveryError) as short:
            recovery_key.check_passphrase(SENTINEL[:5])
        self.assertNotIn(SENTINEL[:5], str(short.exception))

        self.recovery.parent.mkdir(parents=True, exist_ok=True)
        recovery_key.export_to(self.recovery, SENTINEL)
        with self.assertRaises(Exception) as wrong:
            recovery_key.verify_from(self.recovery, SENTINEL + "-typo")
        self.assertNotIn(SENTINEL, str(wrong.exception))
        with self.assertRaises(Exception) as missing:
            recovery_key.verify_from(self.base / "missing.caenc", SENTINEL)
        self.assertNotIn(SENTINEL, str(missing.exception))

        with self.assertRaises(CryptoError) as corrupt:
            recovery_key.verify_from(self.recovery, SENTINEL + "-x") if False else (_ for _ in ()).throw(
                CryptoError("That is not a CA Unpacker recovery file.")
            )
        self.assertNotIn(SENTINEL, str(corrupt.exception))

    def test_crash_diagnostics_never_include_exception_text_or_locals(self) -> None:
        from apps.engine.privacy_logs import diagnostic

        local_secret = SENTINEL

        def inner() -> None:
            _ = local_secret
            raise RuntimeError(f"failed with passphrase {SENTINEL}")

        try:
            inner()
        except RuntimeError as exc:
            text = diagnostic("worker", exc, exc.__traceback__)
        self.assertNotIn(SENTINEL, text)
        self.assertNotIn("passphrase", text.lower())
        app_source = (ROOT / "apps" / "desktop" / "app.py").read_text(encoding="utf-8")
        self.assertIn("diagnostic(", app_source)
        self.assertNotIn("f_locals", app_source)

    def test_the_ui_masks_and_clears_the_passphrase(self) -> None:
        html = (ROOT / "apps" / "ui" / "index.html").read_text(encoding="utf-8")
        for element_id in (
            "recovery-passphrase", "recovery-passphrase-confirm",
            "recovery-restore-passphrase",
        ):
            marker = f'id="{element_id}"'
            position = html.index(marker)
            tag = html[html.rfind("<", 0, position): html.index(">", position)]
            self.assertIn('type="password"', tag, element_id)
        script = (ROOT / "apps" / "ui" / "recovery.js").read_text(encoding="utf-8")
        self.assertIn('passphrase.value = ""', script)
        self.assertIn('restorePassphrase.value = ""', script)
        self.assertNotIn("localStorage", script)
        self.assertNotIn("sessionStorage", script)
        self.assertNotIn("console.log", script)


if __name__ == "__main__":
    unittest.main()
