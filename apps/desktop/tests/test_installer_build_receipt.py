"""Exercise the unsigned candidate audit receipt via its actual CLI."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "installer" / "build_receipt.py"


def run_receipt(tmp_path, candidate_bytes, *extra):
    compiler = tmp_path / "Inno compiler.exe"
    compiler.write_bytes(b"compiler fixture")
    candidate = tmp_path / "candidate.exe"
    candidate.write_bytes(candidate_bytes)
    return subprocess.run(
        [
            sys.executable, str(SCRIPT), "--version", "0.11.0",
            "--compiler", str(compiler), "--candidate", str(candidate), *extra,
        ],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )


def test_local_and_ci_modes_emit_same_content(tmp_path):
    data = b"fake unsigned candidate"
    local_output = tmp_path / "receipt.json"
    local = run_receipt(tmp_path, data, "--output", str(local_output))
    ci = run_receipt(tmp_path, data)
    assert local.returncode == 0, local.stderr
    assert ci.returncode == 0, ci.stderr
    assert local.stdout == ""
    receipt = json.loads(local_output.read_text(encoding="utf-8"))
    assert receipt == json.loads(ci.stdout)
    assert receipt["candidate"] == {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    assert receipt["inno_compiler"]["sha256"] == hashlib.sha256(b"compiler fixture").hexdigest()
    assert receipt["python"]["version"]
    assert receipt["python"]["bits"] in (32, 64)
    assert "requirements-build.txt" in receipt["recipe_files"]
    assert str(tmp_path) not in ci.stdout


def test_no_receipt_for_empty_candidate(tmp_path):
    output = tmp_path / "receipt.json"
    result = run_receipt(tmp_path, b"", "--output", str(output))
    assert result.returncode != 0
    assert "Expected nonempty file: candidate.exe" in result.stderr
    assert not output.exists()


def test_both_windows_entry_points_use_shared_receipt():
    batch = (ROOT / "build_installer.bat").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/build-installer.yml").read_text(encoding="utf-8")
    assert batch.index('installer\\build_receipt.py') > batch.index('"%ISCC%" /DAppVersion')
    assert 'steps.inno.outputs.compiler' in workflow
    assert 'python installer/build_receipt.py --version "$env:CI_VERSION"' in workflow


def test_windows_build_entry_points_pin_deterministic_inputs():
    batch = (ROOT / "build_installer.bat").read_text(encoding="utf-8")
    workflow = (ROOT / ".github/workflows/build-installer.yml").read_text(encoding="utf-8")
    iss = (ROOT / "installer" / "ca-unpacker.iss").read_text(encoding="utf-8")
    assert 'set "PYTHONHASHSEED=0"' in batch
    assert 'SOURCE_DATE_EPOCH' in batch
    assert 'git -C "%~dp0." log -1 --format^=%%ct' in batch
    assert batch.index("PYTHONHASHSEED=0") < batch.index("PyInstaller --noconfirm")
    assert "PYTHONHASHSEED=0" in workflow
    assert "SOURCE_DATE_EPOCH=$epoch" in workflow
    assert "git show -s --format=%ct" in workflow
    assert workflow.index("Pin deterministic build inputs") < workflow.index("Build CAUnpacker.exe")
    assert "TimeStampsInUTC=yes" in iss
    assert iss.count("notimestamp") == 2
    assert all(
        name in (ROOT / "installer" / "build_receipt.py").read_text(encoding="utf-8")
        for name in ("build_installer.bat", ".github/workflows/build-installer.yml")
    )
