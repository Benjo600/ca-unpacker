"""Packaged verification harness: manifest checks and safe refusal."""

from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine import integrity, packaged_smoke  # noqa: E402
from apps.version import APP_VERSION  # noqa: E402


def _load_script():
    path = ROOT / "scripts" / "verify_packaged_app.py"
    spec = importlib.util.spec_from_file_location("verify_packaged_app", path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class PackagedSmokeTests(unittest.TestCase):
    def test_missing_fixtures_fail_closed_without_touching_a_real_library(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            fixtures = base / "fixtures"
            fixtures.mkdir()
            report_path = base / "report.json"
            report = packaged_smoke.run(fixtures, report_path)
            self.assertFalse(report["ok"])
            self.assertIn("Missing synthetic fixture", report["error"])
            self.assertEqual(report["library_root_was_disposable"], True)
            self.assertTrue(report_path.is_file())

    def test_only_two_paths_are_accepted(self) -> None:
        self.assertEqual(packaged_smoke.main([]), 2)
        self.assertEqual(packaged_smoke.main(["only-one"]), 2)


class ManifestVerificationTests(unittest.TestCase):
    def _bundle(self, root: Path) -> None:
        (root / "CAUnpacker.exe").write_bytes(b"exe bytes")
        (root / "data.txt").write_bytes(b"payload")
        manifest = integrity.build_manifest(
            root, app_version=APP_VERSION, key_id="unprovisioned"
        )
        directory = root / integrity.MANIFEST_DIR
        directory.mkdir(parents=True, exist_ok=True)
        (directory / integrity.MANIFEST_NAME).write_bytes(
            integrity.canonical_manifest_bytes(manifest)
        )

    def test_unsigned_manifest_is_checked_file_by_file_when_signing_is_unprovisioned(self) -> None:
        module = _load_script()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            root.mkdir()
            self._bundle(root)
            with mock.patch.object(integrity, "MIN_MANDATORY_ENTRIES", 1):
                result = module.verify_bundle_manifest(root, trusted_keys={})
            self.assertTrue(result["signed"] is False)
            self.assertEqual(result["status"], "manifest_ok_unsigned")
            self.assertGreaterEqual(result["checked_files"], 2)

            (root / "data.txt").write_bytes(b"tampered")
            with mock.patch.object(integrity, "MIN_MANDATORY_ENTRIES", 1):
                with self.assertRaises(module.VerificationError):
                    module.verify_bundle_manifest(root, trusted_keys={})

    def test_missing_manifest_is_refused(self) -> None:
        module = _load_script()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(module.VerificationError):
                module.verify_bundle_manifest(Path(tmp), trusted_keys={})


if __name__ == "__main__":
    unittest.main()
