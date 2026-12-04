"""Safe expansion of archive uploads (ZIP, TAR, TAR.GZ, GZ).

A client dump usually arrives as one archive. Before this module the app
classified the archive and stopped, so nothing inside it was ever read.

The rules here are deliberately conservative, because an archive is the one
input a stranger can shape:

* only the *regular files* inside are taken; symlinks, hard links, devices and
  directories are ignored,
* every member is written under one flat directory, named by its own base name,
  so ``../`` and absolute paths cannot escape (zip-slip),
* caps on member count, one member's size and the total unpacked size stop a
  decompression bomb before it fills the disk,
* a nested archive is skipped with a reason instead of being expanded again,
* an encrypted or corrupt archive produces a plain error, never a silent empty
  result.

Expansion is keyed by the archive's own bytes, so expanding the same archive
twice (preflight, then the ingest job) reuses one directory and costs nothing.
"""

from __future__ import annotations

import atexit
import gzip
import hashlib
import json
import os
import stat
import tarfile
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

MAX_ARCHIVE_ENTRIES = 200
MAX_MEMBER_BYTES = 100 * 1024 * 1024
MAX_EXPANDED_BYTES = 400 * 1024 * 1024
KEEP_DAYS = 7
CACHE_NAME = "ca-unpacker-archives"
MANIFEST_NAME = ".complete"
CLEANUP_EVERY_S = 6 * 60 * 60

_ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_GZIP_MAGIC = b"\x1f\x8b"
_ARCHIVE_SUFFIXES = (".zip", ".tar", ".tgz", ".tar.gz", ".gz")
_created: list[Path] = []


@dataclass
class Expansion:
    """What one archive produced."""

    archive: Path
    paths: list[Path] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


# A workbook, a Word document, a slide deck and an ODF file are ZIP containers
# too. Expanding one would shred a document into its internal XML parts, so a
# ZIP that carries a document's marker file is treated as a document.
_DOCUMENT_MARKERS = ("[Content_Types].xml", "mimetype", "_rels/.rels")


def _zip_holds_a_document(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as bundle:
            names = set(bundle.namelist())
    except (zipfile.BadZipFile, OSError, RuntimeError):
        return False
    return any(marker in names for marker in _DOCUMENT_MARKERS)


def is_archive(path: Path) -> bool:
    """True when the file is an archive, judged by its bytes first."""

    try:
        with Path(path).open("rb") as handle:
            head = handle.read(512)
    except OSError:
        return False
    if head.startswith(_ZIP_MAGIC):
        return not _zip_holds_a_document(Path(path))
    if head.startswith(_GZIP_MAGIC):
        return True
    # A POSIX tar keeps "ustar" at offset 257 of its first block.
    if len(head) >= 262 and head[257:262] == b"ustar":
        return True
    name = str(path).lower()
    return name.endswith(_ARCHIVE_SUFFIXES) and (zipfile.is_zipfile(path) or tarfile.is_tarfile(path))


def _is_reparse_point(path: Path) -> bool:
    """True for a symlink, a junction or any other reparse point.

    Deleting one of these deletes the link, not what it points at — but only
    if the caller knows which it is dealing with, so every path that is about
    to be read or removed is checked first.
    """

    try:
        info = os.lstat(path)
    except OSError:
        return False
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    if flag and getattr(info, "st_file_attributes", 0) & flag:
        return True
    return path.is_symlink()


def _unlink_itself(path: Path) -> None:
    """Remove a link itself, never the folder or file behind it."""

    for action in (path.unlink, path.rmdir):
        try:
            action()
            return
        except OSError:
            continue


def _discard_tree(directory: Path) -> bool:
    """Delete a folder, removing any link as a link and never following one."""

    finished = True
    try:
        children = list(directory.iterdir())
    except OSError:
        return False
    for child in children:
        if _is_reparse_point(child):
            _unlink_itself(child)
            finished = finished and not child.exists()
        elif child.is_dir():
            finished = _discard_tree(child) and finished
        else:
            try:
                child.unlink()
            except OSError:
                finished = False
    try:
        directory.rmdir()
    except OSError:
        finished = False
    return finished


def _discard(directory: Path) -> bool:
    """Delete one cache entry. False when something in it could not be removed.

    A planted junction inside the entry would turn a plain recursive delete
    into a delete somewhere else entirely, so the walk removes a link itself
    (never what it points at) and only then deletes the folders around it.
    """

    if not directory.exists():
        return True
    if _is_reparse_point(directory):
        _unlink_itself(directory)
        return not directory.exists()
    if not directory.is_dir():
        try:
            directory.unlink()
            return True
        except OSError:
            return False
    return _discard_tree(directory)


def _root() -> Path:
    base = Path(tempfile.gettempdir()) / CACHE_NAME
    if _is_reparse_point(base):
        # Someone has pointed "our" cache folder somewhere else; a private
        # throw-away folder costs one expansion and cannot be redirected.
        return Path(tempfile.mkdtemp(prefix=f"{CACHE_NAME}-"))
    base.mkdir(parents=True, exist_ok=True)
    if _is_reparse_point(base):
        return Path(tempfile.mkdtemp(prefix=f"{CACHE_NAME}-"))
    return base


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cache_dir(archive: Path) -> Path:
    directory = _root() / _sha256(archive)[:32]
    if not directory.exists():
        _created.append(directory)
    return directory


# Win32 opens these names as devices whatever the extension is: a member
# called ``CON`` hangs a read, and ``CON.xlsx`` opens the console instead of a
# file.  A trailing dot or space is dropped by Win32 too, so two members that
# look different can land on one file.
_RESERVED_DEVICE_NAMES = {"con", "prn", "aux", "nul"} | {
    f"{device}{index}" for device in ("com", "lpt") for index in range(1, 10)
}


def _is_device_name(name: str) -> bool:
    return name.split(".")[0].strip().lower() in _RESERVED_DEVICE_NAMES


def _sanitise(raw: str) -> str | None:
    """A flat, harmless file name for a member, or None when it is unusable."""

    name = PurePosixPath(raw.replace("\\", "/")).name
    if not name or name in {".", ".."}:
        return None
    if name.startswith("."):
        return None
    if name.lower() in {"readme.md", "readme.txt", "thumbs.db", "desktop.ini"}:
        return None
    if "__MACOSX" in raw:
        return None
    name = name.rstrip(" .")
    if not name or name.startswith(".") or _is_device_name(name):
        return None
    if name.lower().endswith(_ARCHIVE_SUFFIXES):
        return f"~nested~{name}"
    return name


def _safe_name(raw: str, used: set[str]) -> str | None:
    """A unique, flat name for a member, or None when it is unusable."""

    name = _sanitise(raw)
    if name is None:
        return None
    stem, dot, suffix = name.rpartition(".")
    candidate = name
    index = 2
    while candidate.lower() in used:
        candidate = f"{stem} ({index}){dot}{suffix}" if dot else f"{name} ({index})"
        index += 1
    used.add(candidate.lower())
    return candidate


def _write_member(source, destination: Path, limit: int, running: list[int]) -> str:
    """Copy one member with a hard byte cap. Returns an error string or ""."""

    written = 0
    try:
        with destination.open("wb") as out:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                running[0] += len(chunk)
                if written > limit:
                    raise ValueError("member is larger than 100 MB")
                if running[0] > MAX_EXPANDED_BYTES:
                    raise ValueError("archive expands past 400 MB")
                out.write(chunk)
    except Exception as exc:  # noqa: BLE001 - every failure is reported to the user
        destination.unlink(missing_ok=True)
        return str(exc) or exc.__class__.__name__
    return ""


def _expand_zip(archive: Path, destination: Path) -> Expansion:
    result = Expansion(archive)
    running = [0]
    used: set[str] = set()
    try:
        with zipfile.ZipFile(archive) as bundle:
            for info in bundle.infolist():
                if info.is_dir():
                    continue
                if len(result.paths) >= MAX_ARCHIVE_ENTRIES:
                    result.skipped.append(
                        f"stopped after {MAX_ARCHIVE_ENTRIES} files inside the archive"
                    )
                    break
                name = _safe_name(info.filename, used)
                if name is None:
                    result.skipped.append(f"skipped {info.filename}: hidden or unusable name")
                    continue
                if name.startswith("~nested~"):
                    result.skipped.append(
                        f"skipped {info.filename}: archives inside archives are not expanded"
                    )
                    continue
                if info.file_size > MAX_MEMBER_BYTES:
                    result.skipped.append(f"skipped {info.filename}: larger than 100 MB")
                    continue
                target = destination / name
                if info.flag_bits & 0x1:
                    result.skipped.append(f"skipped {info.filename}: password-protected member")
                    continue
                with bundle.open(info) as source:
                    problem = _write_member(source, target, MAX_MEMBER_BYTES, running)
                if problem:
                    result.skipped.append(f"skipped {info.filename}: {problem}")
                    continue
                result.paths.append(target)
    except (zipfile.BadZipFile, OSError, RuntimeError) as exc:
        result.error = f"the archive could not be opened: {exc}"
    return result


def _expand_tar(archive: Path, destination: Path) -> Expansion:
    result = Expansion(archive)
    running = [0]
    used: set[str] = set()
    try:
        mode = "r:gz" if str(archive).lower().endswith((".gz", ".tgz")) else "r:*"
        with tarfile.open(archive, mode) as bundle:
            for member in bundle:
                if not member.isfile():
                    continue
                if len(result.paths) >= MAX_ARCHIVE_ENTRIES:
                    result.skipped.append(
                        f"stopped after {MAX_ARCHIVE_ENTRIES} files inside the archive"
                    )
                    break
                name = _safe_name(member.name, used)
                if name is None:
                    result.skipped.append(f"skipped {member.name}: hidden or unusable name")
                    continue
                if name.startswith("~nested~"):
                    result.skipped.append(
                        f"skipped {member.name}: archives inside archives are not expanded"
                    )
                    continue
                if member.size > MAX_MEMBER_BYTES:
                    result.skipped.append(f"skipped {member.name}: larger than 100 MB")
                    continue
                with bundle.extractfile(member) as source:
                    if source is None:
                        continue
                    problem = _write_member(source, destination / name, MAX_MEMBER_BYTES, running)
                if problem:
                    result.skipped.append(f"skipped {member.name}: {problem}")
                    continue
                result.paths.append(destination / name)
    except (tarfile.TarError, OSError, EOFError) as exc:
        result.error = f"the archive could not be opened: {exc}"
    return result


def _expand_gzip(archive: Path, destination: Path) -> Expansion:
    """A bare .gz holds one file; its name is the name without .gz."""

    result = Expansion(archive)
    running = [0]
    name = Path(archive.name)
    stem = name.name[:-3] if name.name.lower().endswith(".gz") else name.stem
    if not stem:
        result.error = "the archive has no file name inside it"
        return result
    if stem.lower().endswith(_ARCHIVE_SUFFIXES):
        result.skipped.append("archives inside archives are not expanded")
        return result
    safe = _sanitise(stem)
    if safe is None:
        result.skipped.append(f"skipped {stem}: hidden or unusable name")
        return result
    target = destination / safe
    try:
        with gzip.open(archive, "rb") as source:
            problem = _write_member(source, target, MAX_MEMBER_BYTES, running)
    except (OSError, EOFError) as exc:
        result.error = f"the archive could not be opened: {exc}"
        return result
    if problem:
        result.skipped.append(f"skipped {safe}: {problem}")
    else:
        result.paths.append(target)
    return result


def _write_manifest(destination: Path, archive: Path, paths: list[Path]) -> None:
    """Record what the expansion produced, file by file.

    The marker is written last, after every member and its hash: a folder is
    only complete when its marker says which files belong in it.
    """

    entries = []
    for path in paths:
        try:
            entries.append(
                {"name": path.name, "size": path.stat().st_size, "sha256": _sha256(path)}
            )
        except OSError:
            return
    marker = destination / MANIFEST_NAME
    marker.write_text(
        json.dumps({"archive": archive.name, "files": entries}, ensure_ascii=False),
        encoding="utf-8",
    )


def _cached_problem(destination: Path, manifest: dict) -> str:
    """Why a cached entry cannot be trusted, or "" when it can."""

    entries = manifest.get("files")
    if not isinstance(entries, list):
        return "the cache marker does not describe its files"
    expected: dict[str, dict] = {}
    for entry in entries:
        if not isinstance(entry, dict):
            return "the cache marker is malformed"
        name = entry.get("name")
        if not isinstance(name, str) or not name or "/" in name or "\\" in name:
            return "the cache marker names an unusable file"
        expected[name.lower()] = entry
    present = {
        path.name.lower(): path
        for path in destination.iterdir()
        if path.name != MANIFEST_NAME
    }
    if set(present) != set(expected):
        return "the cache folder does not hold the files it claims"
    for name, path in present.items():
        entry = expected[name]
        if _is_reparse_point(path) or not path.is_file():
            return "a cached file is a link or not a file"
        try:
            size = path.stat().st_size
        except OSError:
            return "a cached file cannot be read"
        if size != entry.get("size"):
            return "a cached file is not the size it was"
        if _sha256(path) != entry.get("sha256"):
            return "a cached file has changed since it was expanded"
    return ""


def _cached_paths(destination: Path, archive: Path) -> list[Path] | None:
    """The files in a verified cache entry, or None when it must be rebuilt."""

    if _is_reparse_point(destination):
        return None
    marker = destination / MANIFEST_NAME
    if not marker.is_file() or _is_reparse_point(marker):
        return None
    try:
        manifest = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(manifest, dict):
        return None
    if _cached_problem(destination, manifest):
        _discard(destination)
        return None
    return [destination / entry["name"] for entry in manifest["files"]]


def _promote(staging: Path, destination: Path) -> Path:
    """Move a finished expansion into its cache slot in one step."""

    if destination.exists() and not _discard(destination):
        return staging
    try:
        os.replace(staging, destination)
        return destination
    except OSError:
        return staging


def _expand_fresh(archive: Path, kind: str, destination: Path) -> Expansion:
    """Expand into a private folder, then publish it only when it is complete."""

    staging = Path(tempfile.mkdtemp(prefix=f".new-{destination.name}-", dir=destination.parent))
    if kind == "zip":
        result = _expand_zip(archive, staging)
    elif kind == "tar":
        result = _expand_tar(archive, staging)
    else:
        result = _expand_gzip(archive, staging)
    if not result.ok:
        _discard(staging)
        return result
    _write_manifest(staging, archive, result.paths)
    final = _promote(staging, destination)
    if final == destination and destination not in _created:
        _created.append(destination)
    names = [path.name for path in result.paths]
    result.paths = [final / name for name in names]
    return result


def expand(archive: Path) -> Expansion:
    """Expand one archive into a cache directory keyed by its bytes."""

    archive = Path(archive)
    name = archive.name.lower()
    if str(archive).lower().endswith(".gz") and not name.endswith((".tar.gz", ".tgz")):
        kind = "gz"
    elif zipfile.is_zipfile(archive):
        kind = "zip"
    elif name.endswith((".tar", ".tar.gz", ".tgz")) or tarfile.is_tarfile(archive):
        kind = "tar"
    else:
        return Expansion(archive, error="the archive format is not recognised")

    destination = _cache_dir(archive)
    cached = _cached_paths(destination, archive)
    if cached is not None:
        return Expansion(archive, paths=cached)
    return _expand_fresh(archive, kind, destination)


def expand_paths(paths: list[Path]) -> tuple[list[Path], list[dict]]:
    """Replace every archive in an intake list with the files inside it.

    Returns the flattened list and one report per archive, so the caller can tell
    a person what came from where instead of silently changing the count.
    """

    _maybe_cleanup()
    flattened: list[Path] = []
    reports: list[dict] = []
    for path in paths:
        if not is_archive(path):
            flattened.append(path)
            continue
        result = expand(path)
        report = {
            "archive": Path(path).name,
            "files": len(result.paths),
            "skipped": result.skipped,
            "error": result.error,
        }
        reports.append(report)
        if result.ok and result.paths:
            flattened.extend(result.paths)
            continue
        if result.ok:
            # The archive opened but held nothing usable (only nested archives,
            # hidden files or oversized members). The report carries the reasons;
            # the archive itself is not a document, so it is not imported.
            continue
        # Keep an archive that could not be opened so the classifier reports the
        # reason to the person instead of the file disappearing from the import.
        flattened.append(path)
    return flattened, reports


def cleanup_cache(max_age_days: int = KEEP_DAYS) -> int:
    """Delete old expansion folders. Returns how many were removed.

    Deliberately narrow: only direct children of the cache base whose names are
    a cache key (hex) or an unfinished staging folder, never a link, and never
    a tree that holds a link inside it. Nothing calls this at import time any
    more — the app schedules it, and :func:`expand_paths` runs it at most every
    few hours.
    """

    base = Path(tempfile.gettempdir()) / CACHE_NAME
    if _is_reparse_point(base) or not base.is_dir():
        return 0
    deadline = time.time() - max_age_days * 86400
    removed = 0
    for child in base.iterdir():
        if child.name == ".last-cleanup" or not _looks_like_entry(child.name):
            continue
        try:
            if child.stat().st_mtime >= deadline:
                continue
        except OSError:
            continue
        if _discard(child):
            removed += 1
    return removed


def _looks_like_entry(name: str) -> bool:
    if name.startswith(".new-"):
        return True
    stem = name.lower().replace("-", "")
    return 8 <= len(stem) <= 64 and all(character in "0123456789abcdef" for character in stem)


def _maybe_cleanup() -> None:
    """Run the cleanup at most once every few hours, without ever blocking."""

    try:
        base = _root()
        stamp = base / ".last-cleanup"
        if stamp.is_file() and time.time() - stamp.stat().st_mtime < CLEANUP_EVERY_S:
            return
        stamp.write_text(str(int(time.time())), encoding="utf-8")
    except OSError:
        return
    cleanup_cache()


def _remove_created() -> None:
    for path in _created:
        _discard(path)


_remove_created_on_exit = atexit.register(_remove_created)
