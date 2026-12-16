"""Release-security wiring contracts.

These guard the decisions that are easy to undo by accident: the integrity gate
must stay wired into startup, the build must always write a manifest, the
installer must copy it last, and CI must keep scanning dependencies with pinned
actions. They read source as text on purpose; they do not run a build.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


class StartupGateContractTests(unittest.TestCase):
    def test_startup_starts_the_check_before_any_engine_work(self) -> None:
        source = _read("apps/desktop/app.py")
        main = source[source.index("def main() -> None:"):]
        gate = main.index("start_background_check()")
        library = main.index("init_library()")
        self.assertLess(
            gate, library,
            "integrity verification must be started before the library is opened",
        )

    def test_document_work_waits_for_the_result(self) -> None:
        source = _read("apps/desktop/app.py")
        api = source[source.index("class DesktopApi:"):]
        self.assertIn("verification_refusal()", source)
        for method in ("start_dump", "run_reconciliation", "start_recon_run",
                       "restore_pack_version"):
            body = api[api.index(f"def {method}("):]
            body = body[: body.index("\n    def ", 1)]
            self.assertIn("self._integrity_refusal()", body, method)

    def test_gate_is_only_skipped_for_development_runs(self) -> None:
        source = _read("apps/desktop/integrity_gate.py")
        self.assertIn("if not frozen:", source)
        self.assertNotIn("os.environ", source, "no environment bypass for the gate")

    def test_frozen_entry_routes_packaged_modes_before_importing_the_window(self) -> None:
        source = _read("apps/desktop/frozen_entry.py")
        worker = source.index('"--parse-worker"')
        smoke = source.index('"--packaged-smoke-test"')
        window_import = source.index("from apps.desktop.app import main")
        self.assertLess(worker, window_import)
        self.assertLess(smoke, window_import)
        self.assertIn("from apps.engine.parse_worker import main as worker_main", source)
        self.assertIn("from apps.engine.packaged_smoke import main as smoke_main", source)


class BuildContractTests(unittest.TestCase):
    def test_build_always_writes_an_integrity_manifest(self) -> None:
        script = _read("build_installer.bat").lower()
        self.assertIn("scripts\\build_manifest.py", script)
        self.assertLess(
            script.index("copy /y \"dist\\caunpackerupdater.exe\""),
            script.index("scripts\\build_manifest.py"),
            "the manifest must be written after every program file is in place",
        )

    def test_ci_windows_build_writes_the_integrity_manifest_before_installer(self) -> None:
        workflow = _read(".github/workflows/build-installer.yml")
        self.assertIn("scripts/build_manifest.py", workflow)
        self.assertLess(
            workflow.index("Copy-Item dist\\CAUnpackerUpdater.exe"),
            workflow.index("scripts/build_manifest.py"),
            "CI must write the manifest after every program file is in place",
        )
        self.assertLess(
            workflow.index("scripts/build_manifest.py"),
            workflow.index("installer\\ca-unpacker.iss"),
            "CI must write the manifest before Inno Setup packages it",
        )

    def test_manifest_script_refuses_unsigned_once_a_key_is_pinned(self) -> None:
        script = _read("scripts/build_manifest.py")
        self.assertIn("if not key_hex and integrity.TRUSTED_MANIFEST_KEYS:", script)
        self.assertIn("Refusing to build an unsigned manifest", script)

    def test_installer_copies_the_manifest_last(self) -> None:
        iss = _read("installer/ca-unpacker.iss")
        bundle = iss.index('Source: "..\\dist\\CAUnpacker\\*"')
        manifest = iss.index('Source: "..\\dist\\CAUnpacker\\integrity\\*"')
        self.assertLess(bundle, manifest)
        self.assertIn('DestDir: "{app}\\integrity"', iss)


class SupplyChainContractTests(unittest.TestCase):
    def test_security_workflow_audits_both_dependency_sets(self) -> None:
        workflow = _read(".github/workflows/security.yml")
        self.assertIn("pip_audit -r requirements.txt", workflow)
        self.assertIn("pip_audit -r requirements-build.txt", workflow)
        self.assertIn("npm audit --omit=dev", workflow)
        self.assertIn("schedule:", workflow)

    def test_workflow_actions_are_pinned_to_commits(self) -> None:
        workflow = _read(".github/workflows/security.yml")
        used = re.findall(r"uses:\s*(\S+)", workflow)
        self.assertTrue(used)
        for reference in used:
            self.assertRegex(
                reference, r"^[^@]+@[0-9a-f]{40}$",
                f"unpinned action: {reference}",
            )

    def test_dependabot_covers_python_web_and_actions(self) -> None:
        config = _read(".github/dependabot.yml")
        for ecosystem in ("pip", "npm", "github-actions"):
            self.assertIn(f"package-ecosystem: {ecosystem}", config)

    def test_no_service_role_key_is_trackable(self) -> None:
        import base64
        import json

        config = json.loads(_read("apps/config.json"))
        self.assertNotIn("service_role", json.dumps(config).lower())
        token = config.get("supabase_anon_key", "")
        payload = token.split(".")[1] if token.count(".") == 2 else ""
        padded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
        self.assertEqual(
            claims.get("role"), "anon",
            "the shipped key must be the public anon key, never a service key",
        )
        # .env.example legitimately names the variable with an empty placeholder;
        # it must never carry a real key value.
        example = _read(".env.example")
        self.assertNotRegex(example.lower(), r"supabase_service_role_key=\s*ey")


if __name__ == "__main__":
    unittest.main()
