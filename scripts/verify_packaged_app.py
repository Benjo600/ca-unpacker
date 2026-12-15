"""Verify a built or installed CA Unpacker Windows package end to end.

The check runs the packaged executable in its hidden ``--packaged-smoke-test``
mode against synthetic documents in a disposable library. It never opens the
signed-in user's real library, never signs anything and never publishes.

Modes:
  * default: verify ``--exe`` / ``--root`` in place (for example dist\\CAUnpacker).
  * ``--installer PATH``: silently install into a disposable folder, verify the
    installed tree, then uninstall. This is candidate testing, not signed-release
    approval; Authenticode and publisher checks remain separate release gates.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from apps.engine import integrity  # noqa: E402
from apps.engine.packaged_smoke import FIXTURE_NAMES  # noqa: E402
from apps.version import APP_VERSION  # noqa: E402


class VerificationError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_bundle_manifest(root: Path, *, trusted_keys=None) -> dict:
    """Check the integrity manifest even while signing is not provisioned."""
    root = Path(root).resolve()
    manifest_path = root / "integrity" / "manifest.json"
    if not manifest_path.is_file():
        raise VerificationError("The bundle has no integrity manifest.")
    status = integrity.verify_installation(
        root,
        trusted_keys=trusted_keys,
        app_version=APP_VERSION,
        min_mandatory=integrity.MIN_MANDATORY_ENTRIES,
    )
    signed = bool(trusted_keys if trusted_keys is not None else integrity.TRUSTED_MANIFEST_KEYS)
    if signed:
        if not status.ok:
            raise VerificationError(
                f"Signed integrity verification failed: {status.status} ({status.detail})"
            )
        return {
            "status": status.status,
            "signed": True,
            "checked_files": status.checked_files,
        }

    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise VerificationError("The integrity manifest is not valid JSON.") from None
    manifest, entries, error = integrity._validate_manifest(
        payload, min_mandatory=integrity.MIN_MANDATORY_ENTRIES
    )
    if error:
        raise VerificationError(f"The integrity manifest is invalid: {error}")
    if manifest.get("app_version") != APP_VERSION:
        raise VerificationError(
            f"The manifest version {manifest.get('app_version')} does not match app {APP_VERSION}."
        )
    checked = 0
    for entry in entries:
        relative = entry["path"]
        path = integrity._inside(root, relative)
        if path is None or integrity._is_reparse_point(path):
            raise VerificationError(f"Protected file is missing or linked: {relative}")
        try:
            info = path.stat()
        except OSError:
            raise VerificationError(f"Protected file is missing: {relative}") from None
        if not info.st_mode or info.st_size != entry["size"]:
            raise VerificationError(f"Protected file has the wrong size: {relative}")
        if integrity.sha256_file(path) != entry["sha256"]:
            raise VerificationError(f"Protected file hash differs: {relative}")
        checked += 1
    return {
        "status": "manifest_ok_unsigned",
        "signed": False,
        "checked_files": checked,
        "note": "Signing trust anchor is not provisioned; this is not release approval.",
    }


def _fixture_dir(workdir: Path) -> Path:
    from apps.engine.tests.dump_paths import (  # noqa: PLC0415
        ACME,
        GSTR_2B,
        HDFC,
        TALLY_XML,
        ensure_sample_dump,
    )

    ensure_sample_dump()
    sources = {
        "Tax_Invoice_Acme.pdf": ACME,
        "GSTR-2B_July.json": GSTR_2B,
        "HDFC_Statement_Jul2026.pdf": HDFC,
        "Tally_Daybook.xml": TALLY_XML,
    }
    target = workdir / "fixtures"
    target.mkdir(parents=True, exist_ok=True)
    for name in FIXTURE_NAMES:
        source = sources[name]
        if not source.is_file():
            raise VerificationError(f"Synthetic fixture is missing: {name}")
        shutil.copy2(source, target / name)
    return target


def verify_exe(root: Path, workdir: Path, *, timeout: float = 300.0) -> dict:
    root = Path(root).resolve()
    exe = root / "CAUnpacker.exe"
    if not exe.is_file():
        raise VerificationError(f"Packaged executable not found: {exe}")
    manifest = verify_bundle_manifest(Path(root))
    fixtures = _fixture_dir(workdir)
    before_hashes = {name: _sha256(fixtures / name) for name in FIXTURE_NAMES}
    report_path = workdir / "packaged-smoke-report.json"
    started = time.monotonic()
    completed = subprocess.run(
        [str(exe), "--packaged-smoke-test", str(fixtures), str(report_path)],
        cwd=str(workdir),
        capture_output=True,
        timeout=timeout,
    )
    elapsed = round(time.monotonic() - started, 2)
    if not report_path.is_file():
        raise VerificationError(
            f"The packaged smoke test wrote no report (exit {completed.returncode})."
        )
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise VerificationError("The packaged smoke report is not valid JSON.") from None
    if not report.get("ok"):
        raise VerificationError(
            f"The packaged smoke test failed: {report.get('error') or 'unknown error'}"
        )
    if completed.returncode != 0:
        raise VerificationError(
            f"The packaged executable exited {completed.returncode} despite a passing report."
        )
    if not report.get("frozen"):
        raise VerificationError("The smoke report did not come from the packaged executable.")
    required_steps = (
        "import",
        "encrypted_import",
        "encrypted_catalogue",
        "parse",
        "pack",
        "reconciliation",
        "preview",
        "encrypted_snapshot",
        "backup_created",
        "recovery",
        "parse_after_recovery",
        "recovered_backup",
        "no_staging_leftovers",
    )
    missing = [name for name in required_steps if name not in (report.get("steps") or {})]
    if missing:
        raise VerificationError("The packaged smoke report is missing steps: " + ", ".join(missing))
    after_hashes = {name: _sha256(fixtures / name) for name in FIXTURE_NAMES}
    if before_hashes != after_hashes:
        raise VerificationError("The packaged test modified a source fixture.")
    if report.get("fixtures") != after_hashes:
        raise VerificationError("The packaged test recorded different fixture hashes.")
    return {
        "exe": str(exe),
        "exe_sha256": _sha256(exe),
        "exe_bytes": exe.stat().st_size,
        "exit_code": completed.returncode,
        "duration_seconds": elapsed,
        "manifest": manifest,
        "report": report,
    }


def install_and_verify(installer: Path, workdir: Path, *, timeout: float = 300.0) -> dict:
    installer = Path(installer).resolve()
    if not installer.is_file():
        raise VerificationError(f"Installer not found: {installer}")
    install_dir = workdir / "installed"
    log_path = workdir / "install.log"
    started = time.monotonic()
    install = subprocess.run(
        [
            str(installer),
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
            "/CURRENTUSER",
            "/NOICONS",
            f"/DIR={install_dir}",
            f"/LOG={log_path}",
        ],
        capture_output=True,
        timeout=timeout,
    )
    if install.returncode != 0:
        raise VerificationError(f"The installer exited {install.returncode}.")
    exe = install_dir / "CAUnpacker.exe"
    if not exe.is_file():
        raise VerificationError("The installer did not place CAUnpacker.exe in the chosen folder.")
    result = {
        "installer": str(installer),
        "installer_sha256": _sha256(installer),
        "installer_bytes": installer.stat().st_size,
        "install_dir": str(install_dir),
        "install_seconds": round(time.monotonic() - started, 2),
    }
    try:
        result["verification"] = verify_exe(install_dir, workdir / "verify", timeout=timeout)
        uninstaller = install_dir / "unins000.exe"
        if uninstaller.is_file():
            removed = subprocess.run(
                [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                capture_output=True,
                timeout=120,
            )
            result["uninstall_exit_code"] = removed.returncode
    finally:
        # Never leave an installed test copy behind if verification failed early.
        if install_dir.exists():
            uninstaller = install_dir / "unins000.exe"
            if uninstaller.is_file():
                try:
                    subprocess.run(
                        [str(uninstaller), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                        capture_output=True,
                        timeout=120,
                    )
                except Exception:
                    pass
    result["uninstalled"] = not install_dir.exists() or not (install_dir / "CAUnpacker.exe").exists()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", default=str(REPO / "dist" / "CAUnpacker" / "CAUnpacker.exe"))
    parser.add_argument("--root", default="")
    parser.add_argument("--installer", default="")
    parser.add_argument("--output", default="")
    parser.add_argument("--timeout", type=float, default=300.0)
    args = parser.parse_args(argv)

    workdir = Path(tempfile.mkdtemp(prefix="caunpacker-verify-"))
    started = time.monotonic()
    try:
        if args.installer:
            result = install_and_verify(Path(args.installer), workdir, timeout=args.timeout)
            result["mode"] = "installer"
        else:
            exe = Path(args.exe)
            root = Path(args.root) if args.root else exe.parent
            result = {
                "mode": "bundle",
                "verification": verify_exe(root, workdir / "verify", timeout=args.timeout),
            }
        result["ok"] = True
        result["verified_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        result["total_duration_seconds"] = round(time.monotonic() - started, 2)
    except Exception as exc:
        result = {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "verified_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "total_duration_seconds": round(time.monotonic() - started, 2),
        }
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    text = json.dumps(result, indent=2, sort_keys=True)
    if args.output:
        target = Path(args.output)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
