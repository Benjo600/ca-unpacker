"""Contract tests for the Windows installer smoke test wiring."""

from __future__ import annotations

from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_workflow_runs_installer_smoke_after_build_receipt_in_build_job():
    workflow = _read(".github/workflows/build-installer.yml")
    build_job = workflow.index("\n  build:")
    receipt = workflow.index('python installer/build_receipt.py --version "$env:CI_VERSION"')
    smoke = workflow.index("scripts/windows_installer_smoke.ps1")
    assert build_job < receipt < smoke
    step = workflow[workflow.rfind("- name:", 0, smoke):smoke]
    assert "shell: pwsh" in step


def test_smoke_script_installs_checks_and_uninstalls_silently():
    script = _read("scripts/windows_installer_smoke.ps1")
    for token in (
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
        "CAUnpacker.exe",
        "CAUnpackerUpdater.exe",
        r"integrity\manifest.json",
        "--parse-worker",
        "unins000.exe",
        "LOCALAPPDATA",
    ):
        assert token in script, token
    assert "Start-Process" in script
    assert "ConvertFrom-Json" in script


def test_smoke_test_does_not_request_admin_or_upload_artifacts():
    script = _read("scripts/windows_installer_smoke.ps1")
    workflow = _read(".github/workflows/build-installer.yml")
    assert "RunAs" not in script
    assert "upload-artifact" not in workflow
