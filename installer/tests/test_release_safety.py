"""Static guardrails: the ordinary build entry points never publish binaries."""
from pathlib import Path
import importlib.util
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


class ReleaseSafetyTests(unittest.TestCase):
    def test_ci_has_no_publishing_token_or_artifact_upload(self):
        workflow = (ROOT / ".github/workflows/build-installer.yml").read_text()
        for marker in (
            "contents: write", "GH_TOKEN", "gh release", "upload-artifact",
            "git push", "bundle_tesseract", "cleanup-tag",
        ):
            self.assertNotIn(marker, workflow)
        self.assertIn("Get-FileHash", workflow)
        self.assertIn("Candidate was not uploaded", workflow)

    def test_local_build_does_not_copy_candidate_to_public_site(self):
        batch = (ROOT / "build_installer.bat").read_text().lower()
        self.assertNotIn("ca-unpacker-landing", batch)
        self.assertNotIn("bundle_tesseract", batch)
        self.assertIn("unsigned candidate", batch)

    def test_landing_has_no_automatic_installer_target(self):
        landing = ROOT / "designs/ca-unpacker-landing"
        page = (landing / "index.html").read_text()
        self.assertIn("Verified Windows download pending", page)
        self.assertNotIn('href="/CAUnpacker-Setup.exe"', page)
        self.assertNotIn('src="latest-build.js"', page)
        self.assertNotIn("releases/latest", (landing / "_redirects").read_text())

    def test_optional_bundler_does_not_check_caller_writable_profile(self):
        spec = importlib.util.spec_from_file_location(
            "candidate_ocr", ROOT / "installer/bundle_tesseract.py"
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with patch.object(module.Path, "is_file", autospec=True, return_value=False) as check:
            self.assertEqual(module.main(), 0)
        self.assertEqual(len(check.call_args_list), 1)
        self.assertIn(r"C:\Program Files\Tesseract-OCR", str(check.call_args.args[0]))
