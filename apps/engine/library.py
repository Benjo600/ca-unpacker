from __future__ import annotations

import ctypes
import errno
import json
import os
import shutil
import socket
import stat
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

APP_DIR_NAME = "CAUnpacker"
DB_FILENAME = "app.db"
LOCK_FILENAME = "library.lock"

#: What a lock file says it belongs to, so a message can name the program.
LOCK_APP_NAME = "CAUnpacker"

_lock_held = False
#: The handle we hold an exclusive OS lock through, for the life of the process.
_lock_handle = None
_lock_mode = ""
#: Two threads in this process must not race to open the lock file: the loser
#: would see a sharing violation and report "another window" about itself.
_ACQUIRE_LOCK = threading.Lock()


def _windows_pid_alive(pid: int) -> bool:
    """Check a PID without signalling it.

    On Windows ``os.kill(pid, 0)`` is not a harmless existence check: signal 0
    is ``CTRL_C_EVENT``, so CPython tries ``GenerateConsoleCtrlEvent`` and then
    falls back to ``TerminateProcess``. That can kill the process and, when the
    first call leaves a Windows error behind, raise ``SystemError``. Query the
    process handle instead.
    """
    from ctypes import wintypes

    handle = _windows_process_handle(pid)
    if not handle:
        # Access denied still proves the process exists; any other error
        # (notably ERROR_INVALID_PARAMETER for a stale PID) means it does not.
        return ctypes.get_last_error() == 5
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    try:
        return _windows_process_alive(handle)
    finally:
        kernel32.CloseHandle(handle)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        return _windows_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


# ---------------------------------------------------------------------------
# Who is holding the library?
# ---------------------------------------------------------------------------
# A lock that only records a pid cannot be trusted: Windows reuses pids, so a
# crashed run's number can belong to an unrelated program minutes later and
# lock the accountant out of their own books for good. The lock therefore has
# two independent parts:
#
# * an operating-system lock - an exclusive handle on ``library.lock`` (Windows:
#   a write handle shared only for reading; POSIX: ``flock``). The OS drops it
#   the moment the holding process dies, which removes pid reuse as a failure
#   mode entirely;
# * JSON metadata - pid, process start time, executable, machine and folder -
#   used for the message a person reads, and as the authority on filesystems
#   that do not honour the OS primitive (an unusual network share).


def _windows_process_handle(pid: int):
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    process_query_limited_information = 0x1000
    ctypes.set_last_error(0)
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    return handle or None


def _windows_process_alive(handle) -> bool:
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetExitCodeProcess.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.DWORD),
    )
    kernel32.GetExitCodeProcess.restype = wintypes.BOOL
    still_active = 259
    exit_code = wintypes.DWORD()
    if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
        return False
    return exit_code.value == still_active


def _windows_process_start(handle) -> int | None:
    """The process creation time, in 100 ns ticks - comparable across processes."""
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetProcessTimes.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
        ctypes.POINTER(wintypes.FILETIME),
    )
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    created, exited, kernel, user = (wintypes.FILETIME() for _ in range(4))
    if not kernel32.GetProcessTimes(
        handle,
        ctypes.byref(created),
        ctypes.byref(exited),
        ctypes.byref(kernel),
        ctypes.byref(user),
    ):
        return None
    return (created.dwHighDateTime << 32) | created.dwLowDateTime


def _windows_process_image(handle) -> str | None:
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.QueryFullProcessImageNameW.argtypes = (
        wintypes.HANDLE,
        wintypes.DWORD,
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.DWORD),
    )
    kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    buffer = ctypes.create_unicode_buffer(2048)
    size = wintypes.DWORD(len(buffer))
    if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
        return None
    return buffer.value or None


def _windows_process_facts(pid: int) -> dict:
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = _windows_process_handle(pid)
    if not handle:
        # Access denied still proves the process exists; only some other error
        # means the pid is gone. Either way the facts we could not read stay
        # unknown rather than being guessed at.
        denied = ctypes.get_last_error() == 5
        return {"alive": denied, "start": None, "exe": None}
    try:
        return {
            "alive": _windows_process_alive(handle),
            "start": _windows_process_start(handle),
            "exe": _windows_process_image(handle),
        }
    finally:
        kernel32.CloseHandle(handle)


def _proc_process_facts(pid: int) -> dict:
    """Linux/BSD best effort: start ticks and the executable from /proc."""
    base = Path("/proc") / str(pid)
    try:
        text = (base / "stat").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {"alive": False, "start": None, "exe": None}
    start: int | None = None
    # The command name is parenthesised and may itself contain ')', so count
    # fields from the last ')' instead of splitting the whole line.
    tail = text.rsplit(")", 1)[-1].split()
    if len(tail) > 19:
        try:
            start = int(tail[19])
        except ValueError:
            start = None
    try:
        exe = os.readlink(base / "exe")
    except OSError:
        exe = None
    return {"alive": True, "start": start, "exe": exe}


def _process_facts(pid: int) -> dict:
    """What can be learnt about a process without signalling it."""
    if pid <= 0:
        return {"alive": False, "start": None, "exe": None}
    if os.name == "nt":
        return _windows_process_facts(pid)
    return _proc_process_facts(pid)


def _same_executable(left: str | None, right: str | None) -> bool | None:
    """True/False when both names are known, None when they cannot be compared."""
    if not left or not right:
        return None
    return Path(left).name.casefold() == Path(right).name.casefold()


def _own_facts() -> dict:
    facts = _process_facts(os.getpid())
    if not facts.get("exe"):
        facts["exe"] = os.path.abspath(sys.executable or "") or None
    return facts


# ---------------------------------------------------------------------------
# The OS lock
# ---------------------------------------------------------------------------


def _open_windows_lock(path: Path):
    """An exclusive write handle that other processes may only read.

    A second writer is refused by Windows itself, and the handle is closed by
    the kernel when this process exits - including a crash or a power cut - so
    no stale file can keep the next launch out.
    """
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = (
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    )
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL

    generic_read = 0x80000000
    generic_write = 0x40000000
    share_read = 0x00000001
    share_delete = 0x00000004
    open_always = 4
    file_attribute_normal = 0x80
    invalid_handle = ctypes.c_void_p(-1).value

    ctypes.set_last_error(0)
    raw = kernel32.CreateFileW(
        str(path),
        generic_read | generic_write,
        share_read | share_delete,
        None,
        open_always,
        file_attribute_normal,
        None,
    )
    if not raw or raw == invalid_handle:
        error = ctypes.get_last_error()
        if error in (32, 33):  # ERROR_SHARING_VIOLATION / ERROR_LOCK_VIOLATION
            return None, "busy"
        if error == 5:  # ERROR_ACCESS_DENIED
            return None, "denied"
        return None, "unsupported"
    try:
        import msvcrt

        fd = msvcrt.open_osfhandle(raw, os.O_RDWR)
    except OSError:
        kernel32.CloseHandle(wintypes.HANDLE(raw))
        return None, "unsupported"
    return os.fdopen(fd, "r+b", buffering=0), "locked"


def _open_posix_lock(path: Path):
    import fcntl

    try:
        handle = open(path, "a+b")
    except OSError:
        return None, "denied"
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        if exc.errno in {errno.EACCES, errno.EAGAIN, getattr(errno, "EWOULDBLOCK", errno.EAGAIN)}:
            return None, "busy"
        return None, "unsupported"
    return handle, "locked"


def _open_and_lock(path: Path):
    """Try to take the library lock. Returns ``(handle, state)``.

    ``state`` is ``"locked"`` (we own it), ``"busy"`` (a live process holds it),
    ``"denied"`` (the folder cannot be written to) or ``"unsupported"`` (this
    filesystem does not honour the OS primitive, so the metadata decides).
    """
    if os.name == "nt":
        return _open_windows_lock(path)
    return _open_posix_lock(path)


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------


def _read_lock_metadata(path: Path) -> dict:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return {}
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_lock_metadata(handle, payload: dict) -> None:
    blob = json.dumps(payload, indent=2).encode("utf-8")
    handle.seek(0)
    handle.write(blob)
    handle.truncate()
    try:
        handle.flush()
        os.fsync(handle.fileno())
    except (OSError, ValueError):  # a lock is still a lock without fsync
        pass


def _metadata_for(mode: str) -> dict:
    mine = _own_facts()
    exe = mine.get("exe") or ""
    return {
        "app": LOCK_APP_NAME,
        "pid": os.getpid(),
        "start": mine.get("start"),
        "exe": exe,
        "command": Path(exe).name if exe else "",
        "machine": socket.gethostname(),
        "library": str(get_library_path()),
        "acquired_at": datetime.now().strftime("%d-%m-%Y %H:%M"),
        "os_lock": mode,
    }


def _holder_is_live_app(meta: dict) -> bool:
    """True only when the metadata describes a live process that is this app.

    A pid on its own is not identity: the recorded start time and executable
    must still match what the pid is now. A mismatch is a reused pid, which is
    exactly the case that used to lock a CA out after a crash.
    """
    try:
        pid = int(meta.get("pid") or 0)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    facts = _process_facts(pid)
    if not facts.get("alive"):
        return False
    recorded_start = meta.get("start")
    if recorded_start is not None and facts.get("start") is not None:
        try:
            if int(recorded_start) != int(facts["start"]):
                return False  # same number, different process
        except (TypeError, ValueError):
            return False
    ours = _same_executable(str(meta.get("exe") or ""), _own_facts().get("exe"))
    if ours is False:
        return False  # a different program owns the number now
    return True


def _lock_message(meta: dict, root: Path, live_app: bool, state: str) -> ValueError:
    """A refusal a person can act on, and one that is true.

    It names the folder, the machine and the holder when that is known, and it
    never claims a window is open unless a live CA Unpacker really holds it.
    """
    folder = str(root)
    if state == "denied":
        return ValueError(
            f"CA Unpacker cannot write to its library folder: {folder}. "
            "Check the folder's permissions (or choose another export folder), then start again."
        )
    if live_app:
        where = str(meta.get("machine") or "this computer")
        when = str(meta.get("acquired_at") or "").strip()
        pid = meta.get("pid")
        detail = f"{where}"
        if when:
            detail += f", opened {when}"
        if pid:
            detail += f", process {pid}"
        return ValueError(
            f"Another CA Unpacker window is already using this folder: {folder} ({detail}). "
            "Only one window can write at a time. Close that window, then start this one again."
        )
    holder = str(meta.get("command") or meta.get("exe") or "").strip()
    if holder:
        return ValueError(
            f"Another program ({Path(holder).name}) has CA Unpacker's folder open: {folder}. "
            "Close it, then start CA Unpacker again."
        )
    return ValueError(
        f"CA Unpacker's folder is in use by another window or program: {folder}. "
        "Close anything using that folder, then start this one again."
    )


def acquire_library_lock() -> None:
    """One writer at a time for a shared library folder (second PC / second window).

    The OS handle is the authority: if it cannot be taken, a live process holds
    the folder and the metadata says which one. If it can be taken, any lock
    file that is still lying around belongs to a run that is gone - a crash, a
    power cut, or a pid that has since been reused - and is reclaimed here.
    Nothing outside ``library.lock`` is ever read, moved or deleted.
    """
    global _lock_held, _lock_handle, _lock_mode
    with _ACQUIRE_LOCK:
        if _lock_held:
            return
        root = init_library()
        path = root / LOCK_FILENAME

        handle, state = _open_and_lock(path)
        if state != "locked":
            meta = _read_lock_metadata(path)
            live_app = _holder_is_live_app(meta)
            if state == "unsupported" and not live_app:
                # No OS primitive on this filesystem: the metadata is all there
                # is. A dead pid, a changed start time or another program's name
                # means the previous holder is gone, so the folder is reclaimed.
                try:
                    path.write_text(
                        json.dumps(_metadata_for("metadata-only"), indent=2), encoding="utf-8"
                    )
                except OSError as exc:
                    raise _lock_message(meta, root, live_app, "denied") from exc
                _lock_handle = None
                _lock_mode = "metadata-only"
                _lock_held = True
                return
            raise _lock_message(meta, root, live_app, state)

        _lock_mode = "windows-handle" if os.name == "nt" else "flock"
        try:
            _write_lock_metadata(handle, _metadata_for(_lock_mode))
        except OSError:
            # The lock itself is already held; metadata only feeds the message.
            pass
        _lock_handle = handle
        _lock_held = True


def release_library_lock() -> None:
    global _lock_held, _lock_handle, _lock_mode
    with _ACQUIRE_LOCK:
        handle, _lock_handle = _lock_handle, None
        held, _lock_held = _lock_held, False
        mode, _lock_mode = _lock_mode, ""
        if handle is None:
            if not held:
                return
            # A metadata-only lock from a filesystem without OS locking.
            path = get_library_path() / LOCK_FILENAME
            try:
                data = _read_lock_metadata(path)
                if int(data.get("pid") or 0) == os.getpid():
                    path.unlink(missing_ok=True)
            except (OSError, TypeError, ValueError):
                pass
            return
        try:
            # Remove the name while the handle is still exclusive: a process
            # that arrives after this sees a fresh file, never a half-released
            # one.
            (get_library_path() / LOCK_FILENAME).unlink(missing_ok=True)
        except OSError:
            pass
        try:
            handle.close()
        except OSError:
            pass


def get_library_path() -> Path:
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / APP_DIR_NAME
    return Path.home() / "AppData" / "Local" / APP_DIR_NAME


def get_db_path() -> Path:
    return get_library_path() / DB_FILENAME


def init_library() -> Path:
    root = get_library_path()
    root.mkdir(parents=True, exist_ok=True)
    (root / "files").mkdir(exist_ok=True)
    (root / "packs").mkdir(exist_ok=True)
    return root


def files_root() -> Path:
    return init_library() / "files"


def packs_root() -> Path:
    return init_library() / "packs"


def resolve_storage_key(storage_key: str) -> Path:
    """Resolve only a regular source inside this workspace's files root."""
    if not isinstance(storage_key, str) or "\x00" in storage_key:
        raise ValueError("Invalid source storage key.")
    parts = storage_key.replace("\\", "/").split("/")
    if any(not part or part in {".", ".."} or ":" in part or part.endswith((" ", "."))
           for part in parts):
        raise ValueError("Invalid source storage key.")
    path = get_library_path() / "files"
    for index, component in enumerate((None, *parts)):
        if component is not None:
            path = path / component
        try:
            info = path.lstat()
        except FileNotFoundError:
            continue
        if (stat.S_ISLNK(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("Linked source locations are not allowed.")
        if index < len(parts) and not stat.S_ISDIR(info.st_mode):
            raise ValueError("Invalid source directory.")
        if index == len(parts) and not stat.S_ISREG(info.st_mode):
            raise ValueError("Invalid source file.")
    return path


def _overwrite_regular_file(path: Path, info: os.stat_result | None = None) -> None:
    try:
        info = info or path.lstat()
    except OSError:
        return
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        return
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_size <= 0:
        return
    chunk = b"\x00" * (1024 * 1024)
    try:
        with open(path, "r+b") as handle:
            remaining = info.st_size
            while remaining > 0:
                part = chunk[: min(len(chunk), remaining)]
                handle.write(part)
                remaining -= len(part)
            handle.flush()
            os.fsync(handle.fileno())
    except OSError:
        return


def _overwrite_regular_files(root: Path) -> None:
    """Best-effort overwrite of ordinary files before deleting the library.

    This is not a guarantee on SSDs, copy-on-write filesystems or snapshots;
    BitLocker and device disposal remain the real controls. Linked/reparse
    paths and unreadable files are skipped so wiping cannot damage anything
    outside the library.
    """
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            entries = list(folder.iterdir())
        except OSError:
            continue
        for path in entries:
            try:
                info = path.lstat()
            except OSError:
                continue
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                continue
            if stat.S_ISLNK(info.st_mode):
                continue
            if stat.S_ISDIR(info.st_mode):
                stack.append(path)
                continue
            if stat.S_ISREG(info.st_mode):
                _overwrite_regular_file(path, info)


def secure_unlink(path: str | Path) -> None:
    """Best-effort zero-overwrite then unlink for one regular file."""
    target = Path(path)
    try:
        info = target.lstat()
    except FileNotFoundError:
        return
    if not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ) and stat.S_ISREG(info.st_mode):
        _overwrite_regular_file(target, info)
    target.unlink(missing_ok=True)


def secure_delete_tree(path: str | Path) -> None:
    """Best-effort zero-overwrite and remove a directory tree."""
    target = Path(path)
    if not target.exists():
        return
    if target.is_dir():
        _overwrite_regular_files(target)
        shutil.rmtree(target, ignore_errors=True)
    else:
        try:
            secure_unlink(target)
        except OSError:
            pass


def delete_library_folder() -> None:
    root = get_library_path()
    if not root.exists():
        return
    _overwrite_regular_files(root)
    last_error: OSError | None = None
    for _ in range(10):
        try:
            shutil.rmtree(root)
            return
        except OSError as exc:
            last_error = exc
            time.sleep(0.12)
    if last_error:
        raise last_error
