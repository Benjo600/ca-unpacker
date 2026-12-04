"""Small external helper that installs a verified update after the app closes.

The app copies this helper into the version-specific update folder and starts
it with the current process id, the verified installer, and the installed app
path. The helper waits for the app to exit, re-checks the installer's size and
SHA-256 immediately before running it, installs silently, and reopens the app.

Nothing here talks to the network, and the helper refuses to run any installer
outside `%LOCALAPPDATA%\\CAUnpacker\\updates`.
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import re
import os
import subprocess
import sys
import time
from pathlib import Path
from ctypes import wintypes

UPDATE_FLAGS = (
    "/VERYSILENT",
    "/SUPPRESSMSGBOXES",
    "/NORESTART",
    "/CLOSEAPPLICATIONS",
)
OK_EXIT_CODES = frozenset({0, 3010})
DEFAULT_PARENT_TIMEOUT = 180.0
_CHUNK = 1024 * 1024
# Set in reviewed source before enabling self-update. These are SHA-256
# fingerprints of the DER publisher certificates, never private keys.
TRUSTED_PUBLISHER_CERTIFICATES: frozenset[str] = frozenset()
_VERSION = re.compile(r"[0-9]+(?:\.[0-9]+){2}")


class UpdaterError(RuntimeError):
    pass


def update_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        base = str(Path.home() / "AppData" / "Local")
    return (Path(base) / "CAUnpacker" / "updates").resolve()


def validate_installer_path(raw_path: str, expected_version: str = "") -> Path:
    """The installer must live under the update root and match the version."""
    path = Path(str(raw_path)).resolve()
    root = update_root()
    if path != root and root not in path.parents:
        raise UpdaterError("The installer is outside the update folder.")
    if path.suffix.lower() != ".exe":
        raise UpdaterError("The installer must be an .exe file.")
    if not path.is_file():
        raise UpdaterError("The installer file is missing.")
    if expected_version and expected_version not in path.name:
        raise UpdaterError("The installer does not match the expected version.")
    return path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_installer(
    path: Path, expected_size: int, expected_sha256: str
) -> None:
    if not path.is_file():
        raise UpdaterError("The installer file is missing.")
    size = path.stat().st_size
    if int(expected_size) <= 0 or size != int(expected_size):
        raise UpdaterError(
            f"The installer size is {size} bytes, expected {int(expected_size)}."
        )
    digest = sha256_file(path)
    expected = str(expected_sha256 or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or not hmac.compare_digest(digest, expected):
        raise UpdaterError("The installer fingerprint does not match.")


def verify_publisher(path: Path) -> None:
    """Fail closed unless Windows validates a pinned publisher's signature."""
    if not TRUSTED_PUBLISHER_CERTIFICATES:
        raise UpdaterError("Automatic installation is disabled until a release signing certificate is configured.")
    if sys.platform != "win32":
        raise UpdaterError("Installer signatures can only be verified on Windows.")
    import ctypes

    windows = ctypes.create_unicode_buffer(32768)
    length = ctypes.windll.kernel32.GetSystemWindowsDirectoryW(windows, len(windows))
    if not 0 < length < len(windows):
        raise UpdaterError("Could not locate Windows signature verification.")
    powershell = Path(windows.value) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # The path is data, not PowerShell source. Exit codes alone are insufficient
    # because the cert must match our independently provisioned trust anchor.
    script = (
        "$ErrorActionPreference = 'Stop'; "
        "$sig = Microsoft.PowerShell.Security\\Get-AuthenticodeSignature "
        "-LiteralPath $env:CAUNPACKER_VERIFY_INSTALLER; "
        "if ($sig.Status -ne 'Valid' -or -not $sig.SignerCertificate) { exit 1 }; "
        "$sha = [System.Security.Cryptography.SHA256]::Create(); "
        "[System.BitConverter]::ToString($sha.ComputeHash($sig.SignerCertificate.RawData)).Replace('-', '')"
    )
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-Command", script],
            env={**os.environ,
                 "PSModulePath": str(powershell.parent / "Modules"),
                 "CAUNPACKER_VERIFY_INSTALLER": str(path.resolve())},
            cwd=str(powershell.parent),
            capture_output=True, text=True, check=False, timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise UpdaterError("Could not verify the installer publisher.") from exc
    if result.returncode or result.stdout.strip().lower() not in TRUSTED_PUBLISHER_CERTIFICATES:
        raise UpdaterError("The installer does not have a valid signature from the trusted CA Unpacker publisher.")


def installer_command(installer: Path) -> list[str]:
    return [str(installer), *UPDATE_FLAGS]


def wait_for_parent(pid: int, timeout_seconds: float = DEFAULT_PARENT_TIMEOUT) -> None:
    """Wait until the desktop process with *pid* has exited."""
    if int(pid) <= 0:
        raise UpdaterError("The parent process id is missing.")
    deadline = time.monotonic() + max(1.0, float(timeout_seconds))
    if sys.platform == "win32":
        import ctypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        synchronize = 0x00100000
        handle = kernel32.OpenProcess(synchronize, False, int(pid))
        if not handle:
            if ctypes.get_last_error() == 87:  # No such process.
                return
            raise UpdaterError("Could not verify that CA Unpacker closed.")
        try:
            remaining = max(0, min(0xFFFFFFFE, int((deadline - time.monotonic()) * 1000)))
            if kernel32.WaitForSingleObject(handle, remaining) != 0:
                raise UpdaterError("The app did not close in time; the update was not installed.")
        finally:
            kernel32.CloseHandle(handle)
        return
    while time.monotonic() < deadline:
        try:
            os.kill(int(pid), 0)
        except OSError:
            return
        time.sleep(0.25)
    raise UpdaterError("The app did not close in time; the update was not installed.")


def run_installer(installer: Path, runner=subprocess.run) -> int:
    completed = runner(
        installer_command(installer),
        check=False,
        capture_output=True,
        text=True,
    )
    code = int(getattr(completed, "returncode", 1))
    if code not in OK_EXIT_CODES:
        raise UpdaterError(f"The installer stopped with code {code}.")
    return code


def launch_app(app_exe: Path) -> None:
    if not app_exe.is_file():
        raise UpdaterError("The installed app was not found after the update.")
    subprocess.Popen([str(app_exe)], cwd=str(app_exe.parent))


def write_log(folder: Path, message: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    log = folder / "updater.log"
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(f"{stamp} {message}\n")
    return log


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Install a verified CA Unpacker update.")
    parser.add_argument("--installer", required=True)
    parser.add_argument("--parent-pid", required=True, type=int)
    parser.add_argument("--app-exe", required=True)
    parser.add_argument("--expected-version", required=True)
    parser.add_argument("--expected-size", required=True, type=int)
    parser.add_argument("--expected-sha256", required=True)
    parser.add_argument("--parent-timeout", type=float, default=DEFAULT_PARENT_TIMEOUT)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if not _VERSION.fullmatch(args.expected_version) or len(args.expected_version) > 64:
        return 3
    try:
        installer = validate_installer_path(args.installer, args.expected_version)
        verify_installer(installer, args.expected_size, args.expected_sha256)
    except UpdaterError as exc:
        write_log(update_root() / args.expected_version, f"refused: {exc}")
        return 3

    log_folder = installer.parent
    write_log(log_folder, f"starting update to {args.expected_version}")
    try:
        wait_for_parent(args.parent_pid, args.parent_timeout)
        verify_installer(installer, args.expected_size, args.expected_sha256)
        verify_publisher(installer)
        run_installer(installer)
    except UpdaterError as exc:
        write_log(log_folder, f"update failed: {exc}")
        return 2
    except OSError as exc:
        write_log(log_folder, f"update failed: {exc}")
        return 2

    write_log(log_folder, "installer finished; reopening the app")
    try:
        launch_app(Path(args.app_exe).resolve())
    except (OSError, UpdaterError) as exc:
        write_log(log_folder, f"could not reopen the app: {exc}")
        return 4
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
