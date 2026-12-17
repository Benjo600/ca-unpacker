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


def test_smoke_refuses_registered_installations_in_both_registry_views():
    script = _read("scripts/windows_installer_smoke.ps1")
    installer_script = _read("installer/ca-unpacker.iss")
    app_id = next(line.split("=", 1)[1] for line in installer_script.splitlines() if line.startswith("AppId="))
    assert app_id.startswith("{{")  # Inno escapes the opening brace.
    assert f"\\{app_id[1:]}_is1" in script
    assert "[Microsoft.Win32.RegistryHive]::CurrentUser" in script
    assert "[Microsoft.Win32.RegistryHive]::LocalMachine" in script
    assert "[Microsoft.Win32.RegistryView]::Registry32" in script
    assert "[Microsoft.Win32.RegistryView]::Registry64" in script
    assert script.index("$base.OpenSubKey($uninstallKey)") < script.index('-What "Silent install"')


def test_smoke_pins_setup_to_the_same_fresh_folder_it_checks():
    script = _read("scripts/windows_installer_smoke.ps1")
    before_install = script[: script.index('-What "Silent install"')]
    assert before_install.index("GetFullPath($InstallDir)") < before_install.index("Test-Path -LiteralPath $InstallDir")
    assert "'/DIR=\"' + $InstallDir + '\"'" in before_install
    assert '"/CURRENTUSER"' in before_install
    assert '"/NOICONS"' in before_install
    assert "Remove-Item -LiteralPath $InstallDir" not in script


def test_exact_installer_digest_is_checked_before_any_install():
    script = _read("scripts/windows_installer_smoke.ps1")
    installer_path = script.index("Resolve-Path -LiteralPath $InstallerPath")
    digest = script.index("Get-FileHash -LiteralPath $installer -Algorithm SHA256")
    mismatch = script.index("$installerSha256 -ne $ExpectedInstallerSha256")
    refusal = script.index('throw "Installer SHA-256 does not match')
    launch = script.index("Invoke-InstallerProcess -FilePath $installer")
    assert installer_path < digest < mismatch < refusal < launch
    assert r"[ValidatePattern('\A[0-9a-fA-F]{64}\z')]" in script
    assert 'Write-Host "Installer SHA-256: $installerSha256"' in script
