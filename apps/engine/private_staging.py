"""App-owned transient storage for files that must be materialized briefly."""
from __future__ import annotations

import os
import re
import shutil
import stat
import tempfile
import time

from apps.engine.library import _pid_alive, get_library_path

_PURPOSES = frozenset({"archive", "raster", "workbook", "parse"})
_DIRECTORY = re.compile(r"(?:archive|raster|workbook|parse)-([1-9][0-9]{0,9})-[a-z0-9_]{8}")
_STALE_SECONDS = 300


def _is_local_directory(info: os.stat_result) -> bool:
    return stat.S_ISDIR(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _root(*, create: bool):
    library = get_library_path()
    root = library / ".private-staging-v1"
    if create:
        library.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not _is_local_directory(library.lstat()):
        raise OSError("The private staging library must be a real directory.")
    if create:
        root.mkdir(exist_ok=True, mode=0o700)
    if not _is_local_directory(root.lstat()):
        raise OSError("The private staging root must be a real directory.")
    return root


def TemporaryDirectory(purpose: str) -> tempfile.TemporaryDirectory:
    if purpose not in _PURPOSES:
        raise ValueError("Invalid private staging purpose.")
    return tempfile.TemporaryDirectory(
        prefix=f"{purpose}-{os.getpid()}-", dir=_root(create=True),
    )


def cleanup_stale() -> None:
    """Remove only old app staging directories whose owning PID is dead."""
    try:
        root = _root(create=False)
        directories = root.iterdir()
        cutoff = time.time() - _STALE_SECONDS
        for directory in directories:
            matched = _DIRECTORY.fullmatch(directory.name)
            if matched is None:
                continue
            try:
                info = directory.lstat()
                if not _is_local_directory(info) or info.st_mtime >= cutoff:
                    continue
                pid = int(matched.group(1))
                if pid > 0xFFFFFFFF or _pid_alive(pid):
                    continue
                # On supported platforms rmtree does not traverse symlinks;
                # on modern Windows it also never descends into junctions.
                shutil.rmtree(directory)
            except (OSError, OverflowError):
                continue
    except OSError:
        pass
