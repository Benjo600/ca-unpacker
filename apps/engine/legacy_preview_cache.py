"""Conservative cleanup of regenerated legacy preview files by stored file ID."""
from __future__ import annotations

import re
import stat
from collections.abc import Iterable

from apps.engine.library import get_library_path

_CACHE_NAME = re.compile(
    r"(?:([1-9][0-9]*)_(?:p[1-9][0-9]*|img)_[0-9a-f]{16}\.(?:jpg|png)|"
    r"\.([1-9][0-9]*)_(?:p[1-9][0-9]*|img)_[0-9a-f]{16}\.[0-9a-f]{8}\.tmp)"
)


def _regular(info, *, directory: bool) -> bool:
    check = stat.S_ISDIR if directory else stat.S_ISREG
    return check(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def purge_previews(file_ids: Iterable[int]) -> None:
    """Remove only known derivative files. Never clean backups, exports or logs."""
    owned = {str(file_id) for file_id in file_ids}
    if not owned:
        return
    library = get_library_path()
    root = library / "cache"
    try:
        if not all(_regular(path.lstat(), directory=True) for path in (library, root)):
            return
    except OSError:
        return
    for folder in (root / "previews", root / "crops"):
        try:
            if not _regular(folder.lstat(), directory=True):
                continue
            for path in folder.iterdir():
                matched = _CACHE_NAME.fullmatch(path.name)
                if not matched or (matched.group(1) or matched.group(2)) not in owned:
                    continue
                try:
                    if _regular(path.lstat(), directory=False):
                        path.unlink()
                except OSError:
                    continue
        except OSError:
            continue

def prune_old_previews(days: int, *, now: float | None = None) -> int:
    """Delete rendered previews older than the retention window.

    Previews are regenerable derivatives of client documents. They were removed
    only when their source file was removed, so a closed period left page images
    on disk indefinitely. Returns the number removed.
    """
    import time

    try:
        window = max(1, int(days))
    except (TypeError, ValueError):
        window = 30
    cutoff = (now if now is not None else time.time()) - window * 86400
    library = get_library_path()
    root = library / "cache"
    removed = 0
    try:
        if not all(_regular(path.lstat(), directory=True) for path in (library, root)):
            return 0
    except OSError:
        return 0
    for folder in (root / "previews", root / "crops"):
        try:
            if not _regular(folder.lstat(), directory=True):
                continue
        except OSError:
            continue
        for path in folder.iterdir():
            try:
                info = path.lstat()
                if not _regular(info, directory=False) or info.st_mtime >= cutoff:
                    continue
                path.unlink()
                removed += 1
            except OSError:
                continue
    return removed
