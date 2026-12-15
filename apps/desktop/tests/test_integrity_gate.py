"""The startup integrity gate must stop a tampered install and allow a clean one."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from apps.desktop import integrity_gate
from apps.engine import integrity


class GateTree(unittest.TestCase):
    """Shared fixture: a two-file install with a real signed manifest."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "CAUnpacker.exe").write_bytes(b"MZ program")
        (self.root / "_internal").mkdir()
        (self.root / "_internal" / "module.pyc").write_bytes(b"code")
        self.seed = os.urandom(32).hex()
        self.keys = {"k": integrity.public_key_hex(self.seed)}
        self.manifest = integrity.build_manifest(
            self.root, app_version="0.11.0", key_id="k"
        )
        integrity.write_manifest(self.root, self.manifest, private_key_hex=self.seed)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def check(self, **kwargs):
        kwargs.setdefault("frozen", True)
        kwargs.setdefault("root", self.root)
        kwargs.setdefault("app_version", "0.11.0")
        kwargs.setdefault("trusted_keys", self.keys)
        kwargs.setdefault("min_mandatory", 1)
        return integrity_gate.check_startup_integrity(**kwargs)


class StartupGateTests(GateTree):
    def test_development_run_is_not_verified_but_continues(self) -> None:
        result = self.check(frozen=False)
        self.assertTrue(result.ok)
        self.assertEqual(result.status, "development")
        self.assertFalse(result.blocked)

    def test_clean_install_continues(self) -> None:
        result = self.check()
        self.assertTrue(result.ok, result)
        self.assertFalse(result.blocked)

    def test_tampered_install_is_blocked_with_advice(self) -> None:
        (self.root / "_internal" / "module.pyc").write_bytes(b"tampered")
        result = self.check()
        self.assertTrue(result.blocked)
        message = integrity_gate.blocking_message(result)
        self.assertIn("could not verify", message.lower())
        self.assertIn("install the approved", message.lower())
        self.assertIn("_internal/module.pyc", message)
        self.assertNotIn(str(self.root), message)

    def test_missing_manifest_blocks(self) -> None:
        integrity.default_manifest_path(self.root).unlink()
        self.assertTrue(self.check().blocked)

    def test_unprovisioned_signing_does_not_lock_anyone_out(self) -> None:
        result = self.check(trusted_keys={})
        self.assertEqual(result.status, integrity.UNCONFIGURED)
        self.assertFalse(result.blocked)

    def test_version_change_blocks_until_a_matching_build_is_installed(self) -> None:
        result = self.check(app_version="0.12.0")
        self.assertEqual(result.status, integrity.VERSION_MISMATCH)
        self.assertTrue(result.blocked)


class BackgroundGateTests(GateTree):
    """Processing must wait for the background result, not race it."""

    def setUp(self) -> None:
        super().setUp()
        integrity_gate.reset_for_tests()

    def tearDown(self) -> None:
        integrity_gate.reset_for_tests()
        super().tearDown()

    def start(self, **kwargs) -> None:
        kwargs.setdefault("frozen", True)
        kwargs.setdefault("root", self.root)
        kwargs.setdefault("app_version", "0.11.0")
        kwargs.setdefault("trusted_keys", self.keys)
        kwargs.setdefault("min_mandatory", 1)
        integrity_gate.start_background_check(**kwargs)

    def test_processing_is_allowed_after_a_clean_background_check(self) -> None:
        self.start()
        result = integrity_gate.wait_ready(10)
        self.assertIsNotNone(result)
        self.assertTrue(result.ok, result)
        self.assertEqual(integrity_gate.verification_refusal(1), "")

    def test_processing_is_refused_after_a_failed_background_check(self) -> None:
        (self.root / "_internal" / "module.pyc").write_bytes(b"tampered")
        self.start()
        self.assertTrue(integrity_gate.wait_ready(10).blocked)
        message = integrity_gate.verification_refusal(10)
        self.assertIn("could not verify", message.lower())
        self.assertIn("install the approved", message.lower())

    def test_a_refusal_before_completion_says_it_is_still_checking(self) -> None:
        import time
        from unittest import mock

        def slow_check(**kwargs):
            time.sleep(0.5)
            return integrity.IntegrityResult(ok=True, status=integrity.OK)

        with mock.patch.object(integrity_gate, "check_startup_integrity", slow_check):
            integrity_gate.start_background_check()
            self.assertEqual(
                integrity_gate.verification_refusal(0),
                integrity_gate.STILL_CHECKING,
            )
            self.assertEqual(integrity_gate.verification_refusal(10), "")

    def test_a_clean_tree_is_never_reported_as_still_checking(self) -> None:
        self.start()
        self.assertTrue(integrity_gate.wait_ready(10).ok)
        self.assertEqual(integrity_gate.verification_refusal(1), "")


class RuntimeRecheckTests(GateTree):
    def setUp(self) -> None:
        super().setUp()
        integrity_gate.reset_for_tests()

    def tearDown(self) -> None:
        integrity_gate.reset_for_tests()
        super().tearDown()

    def _recheck(self, *, force: bool = False) -> str:
        return integrity_gate.recheck_runtime(
            force=force,
            frozen=True,
            root=self.root,
            app_version="0.11.0",
            trusted_keys=self.keys,
            min_mandatory=1,
        )

    def test_recheck_detects_a_file_changed_after_a_clean_startup(self) -> None:
        self.assertTrue(self.check().ok)
        (self.root / "_internal" / "module.pyc").write_bytes(b"changed later")
        self.assertIn("could not verify", self._recheck().lower())

    def test_forced_recheck_catches_tampering_after_the_first_session_check(self) -> None:
        self.assertTrue(self.check().ok)
        self.assertEqual(self._recheck(), "")
        (self.root / "_internal" / "module.pyc").write_bytes(b"tampered before update")
        self.assertIn("could not verify", self._recheck(force=True).lower())

    def test_development_recheck_does_not_block(self) -> None:
        self.assertEqual(
            integrity_gate.recheck_runtime(
                frozen=False, force=True, root=self.root, app_version="0.11.0"
            ),
            "",
        )


if __name__ == "__main__":
    unittest.main()
