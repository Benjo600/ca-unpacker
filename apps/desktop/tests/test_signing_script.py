"""Contract checks for the reviewed Windows artifact signing helper."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "sign_windows_artifacts.ps1"


def test_signing_helper_requires_fingerprint_timestamp_and_valid_signature() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert "CertificateSha256" in text
    assert "^[0-9A-F]{64}$" in text
    assert "TimestampServer" in text
    assert "timestamp.digicert.com" in text
    assert "Get-AuthenticodeSignature" in text
    assert "SignatureStatus]::Valid" in text
    assert "SignerCertificate" in text
    assert "TimeStamperCertificate" in text
    assert "Get-FileSha256" in text
    assert "Refusing to overwrite an existing signature" in text


def test_signing_helper_never_exports_private_key_or_reads_secret_env() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    for forbidden in (
        "Export-PfxCertificate",
        "Export-Certificate",
        ".PrivateKey",
        "$env:",
        "Get-Content",
    ):
        assert forbidden not in text, forbidden


def test_signing_helper_documents_order_before_manifest_and_installer() -> None:
    text = SCRIPT.read_text(encoding="utf-8")
    assert text.index("build_manifest.py") < text.index("Build the installer")
    assert "CAUnpackerUpdater.exe" in text
    assert "CAUnpacker-Setup.exe" in text
