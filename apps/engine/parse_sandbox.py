"""Run one document parse in a throwaway child process.

The parent keeps a hard wall-clock limit, a result-size limit, a private working
directory and (on Windows) a job-object memory cap. The child receives no login
token, no library path beyond ``LOCALAPPDATA``, and a working directory that is
deleted afterwards. A crash, a hang or an oversized result becomes one failed
document, not a failed import.

Limits of this control, stated plainly: a parse can still read any file the
Windows user can read. This contains malformed and hostile documents; it does
not sandbox the operating system account.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_TIMEOUT_SECONDS = 180.0
DEFAULT_MEMORY_MB = 1536
MAX_RESULT_BYTES = 32 * 1024 * 1024

# Environment keys a parser legitimately needs on Windows. Everything else —
# tokens, secrets, API keys, the auth URL — is withheld.
_ENV_ALLOWED = (
    "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "PATH", "PATHEXT", "COMSPEC",
    "LOCALAPPDATA", "USERPROFILE", "APPDATA", "HOMEDRIVE", "HOMEPATH",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "TEMP", "TMP",
    "PYTHONIOENCODING", "PYTHONUTF8", "PYTHONHASHSEED",
)


class ParseSandboxError(ValueError):
    """A parse that the sandbox refused or could not complete."""


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def isolation_enabled() -> bool:
    """Isolated parsing is on for installed builds, opt-in for source runs."""
    if is_frozen():
        return True
    raw = os.environ.get("CA_UNPACKER_ISOLATE_PARSERS", "").strip().lower()
    return raw in {"1", "on", "true", "yes"}


def worker_command() -> list[str]:
    if is_frozen():
        # The installed app re-executes itself in worker mode.
        return [sys.executable, "--parse-worker"]
    return [sys.executable, "-m", "apps.engine.parse_worker"]


def _child_env(workdir: Path) -> dict[str, str]:
    env = {key: os.environ[key] for key in _ENV_ALLOWED if key in os.environ}
    env["TEMP"] = str(workdir)
    env["TMP"] = str(workdir)
    if not is_frozen():
        root = str(Path(__file__).resolve().parents[2])
        env["PYTHONPATH"] = root + (
            os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
        )
        # Test-only fault injection. Installed builds never forward it.
        hook = os.environ.get("CA_UNPACKER_PARSE_WORKER_TEST")
        if hook:
            env["CA_UNPACKER_PARSE_WORKER_TEST"] = hook
    return env


def _apply_windows_memory_cap(handle: int, memory_mb: int):
    """Best effort: a job object kills the child on close and caps its memory."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class IoCounters(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong),
            ]

        class BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimits),
                ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None
        info = ExtendedLimits()
        # JOB_OBJECT_LIMIT_PROCESS_MEMORY | JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        info.BasicLimitInformation.LimitFlags = 0x00000100 | 0x00002000
        info.ProcessMemoryLimit = int(memory_mb) * 1024 * 1024
        kernel32.SetInformationJobObject(
            wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)
        )
        if not kernel32.AssignProcessToJobObject(wintypes.HANDLE(job),
                                                 wintypes.HANDLE(handle)):
            kernel32.CloseHandle(job)
            return None
        return job
    except Exception:
        return None


def isolated_dispatch(
    path: Path,
    kind: str,
    filename: str,
    client_id: int | None = None,
    password: str | None = None,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    memory_mb: int = DEFAULT_MEMORY_MB,
) -> tuple[list[dict], dict]:
    """Parse one document in a child process and return its rows and metadata."""
    source = Path(path)
    if not source.is_file():
        raise ParseSandboxError("The file is no longer on disk.")

    from apps.engine import private_staging
    from apps.engine.auth import encrypt_for_storage

    # The worker request carries the document password. Keep it inside the
    # app-private staging area (not system temp) and store the password sealed,
    # so a crash or an abandoned folder leaves no readable password behind.
    sealed = encrypt_for_storage(password) if password else ""
    staging = private_staging.TemporaryDirectory("parse")
    workdir = Path(staging.name)
    request_path = workdir / "request.json"
    result_path = workdir / "result.json"
    try:
        request = {
            "path": str(source),
            "kind": str(kind),
            "filename": str(filename),
            "client_id": client_id,
            "password_sealed": sealed,
            "workdir": str(workdir / "work"),
        }
        request_path.write_text(json.dumps(request), encoding="utf-8")
        command = worker_command() + [str(request_path), str(result_path)]
        child = subprocess.Popen(
            command,
            cwd=str(workdir),
            env=_child_env(workdir),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        job = None
        if sys.platform == "win32":
            job = _apply_windows_memory_cap(int(child._handle), memory_mb)
        try:
            try:
                _, errors = child.communicate(timeout=max(1.0, float(timeout)))
            except subprocess.TimeoutExpired:
                child.kill()
                child.communicate()
                raise ParseSandboxError(
                    "This document took too long to read and was set aside."
                ) from None
        finally:
            if job is not None:
                try:
                    import ctypes

                    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(job))
                except Exception:
                    pass

        if not result_path.is_file():
            detail = (errors or b"")[-300:].decode("utf-8", "replace").strip()
            raise ParseSandboxError(
                "The document reader stopped unexpectedly"
                + (f": {detail}" if detail else ".")
            )
        if result_path.stat().st_size > MAX_RESULT_BYTES:
            raise ParseSandboxError(
                "This document produced too much data to read safely."
            )
        try:
            payload = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ParseSandboxError(
                "The document reader returned something unreadable."
            ) from None
        if not isinstance(payload, dict) or not payload.get("ok"):
            raise ParseSandboxError(
                str(payload.get("error") if isinstance(payload, dict) else "")
                or "The document could not be read."
            )
        rows = payload.get("rows")
        meta = payload.get("meta")
        if not isinstance(rows, list) or not isinstance(meta, dict):
            raise ParseSandboxError("The document reader returned an unexpected shape.")
        return rows, meta
    finally:
        import shutil

        shutil.rmtree(workdir, ignore_errors=True)


__all__ = [
    "DEFAULT_MEMORY_MB",
    "DEFAULT_TIMEOUT_SECONDS",
    "MAX_RESULT_BYTES",
    "ParseSandboxError",
    "isolation_enabled",
    "isolated_dispatch",
    "worker_command",
]
