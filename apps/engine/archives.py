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

Each expansion uses a fresh private temporary directory. Files left behind by
another process or previous run are never accepted as archive members.
"""

from __future__ import annotations

import atexit
import gzip
import os
import re
import stat
import tarfile
import zipfile
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from apps.engine import private_staging

MAX_ARCHIVE_ENTRIES = 200
MAX_MEMBER_BYTES = 100 * 1024 * 1024
MAX_EXPANDED_BYTES = 400 * 1024 * 1024
MAX_ARCHIVE_HEADERS = 2000
MAX_ARCHIVE_INPUT_BYTES = 400 * 1024 * 1024
MAX_ZIP_DIRECTORY_BYTES = 2 * 1024 * 1024
# Include TAR header and padding bytes in the decoded spending budget.
MAX_TAR_STREAM_BYTES = MAX_EXPANDED_BYTES + 8 * 1024 * 1024


class ArchiveLimit(Exception):
    pass


class _BoundedTarStream:
    """Meter data consumed by tarfile, including skipped members and metadata."""

    def __init__(self, stream):
        self.stream = stream
        self.remaining = MAX_TAR_STREAM_BYTES

    def read(self, size):
        chunk = self.stream.read(min(size, self.remaining + 1))
        self.remaining -= len(chunk)
        if self.remaining < 0:
            raise ArchiveLimit("the decoded TAR exceeds its size limit")
        return chunk


def _check_zip_directory(handle):
    # ZipFile eagerly allocates this directory and its file objects in __init__.
    # Its stdlib EOCD reader handles ZIP64 using bounded end-of-file reads.
    end = zipfile._EndRecData(handle)
    if end is None:
        raise zipfile.BadZipFile("no ZIP directory")
    entries = end[zipfile._ECD_ENTRIES_TOTAL]
    directory_size = end[zipfile._ECD_SIZE]
    if entries > MAX_ARCHIVE_HEADERS or not 0 <= directory_size <= MAX_ZIP_DIRECTORY_BYTES:
        raise ArchiveLimit("the ZIP directory exceeds its entry or size limit")
    handle.seek(0)


def validate_zip_metadata(path: Path):
    with path.open("rb") as handle:
        _check_zip_directory(handle)


@contextmanager
def open_bounded_zip(path: Path):
    with path.open("rb") as handle:
        _check_zip_directory(handle)
        with zipfile.ZipFile(handle) as bundle:
            yield bundle


_WINDOWS_DEVICE = re.compile(r"^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])$", re.IGNORECASE)

_ZIP_MAGIC = (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")
_GZIP_MAGIC = b"\x1f\x8b"
_ARCHIVE_SUFFIXES = (".zip", ".tar", ".tgz", ".tar.gz", ".gz")



@dataclass
class Expansion:
    """What one archive produced."""

    archive: Path
    paths: list[Path] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    error: str = ""
    #: Why an otherwise valid archive produced no files: "empty" or "folders".
    empty_kind: str = ""

    @property
    def ok(self) -> bool:
        return not self.error


# A workbook, a Word document, a slide deck and an ODF file are ZIP containers
# too. Expanding one would shred a document into its internal XML parts, so a
# ZIP that carries a document's marker file is treated as a document.
_DOCUMENT_MARKERS = ("[Content_Types].xml", "mimetype", "_rels/.rels")


def _zip_holds_a_document(path: Path) -> bool:
    try:
        with path.open("rb") as handle:
            _check_zip_directory(handle)
            with zipfile.ZipFile(handle) as bundle:
                return any(marker in bundle.NameToInfo for marker in _DOCUMENT_MARKERS)
    except (ArchiveLimit, zipfile.BadZipFile, OSError, RuntimeError):
        return False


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
    return name.endswith(_ARCHIVE_SUFFIXES)


_IGNORED_MEMBER_NAMES = {
    "readme.md": "this is a readme note, not an accounting document",
    "readme.txt": "this is a readme note, not an accounting document",
    "thumbs.db": "this is a Windows thumbnail cache, not a document",
    "desktop.ini": "this is a Windows folder setting, not a document",
}


def _unusable_name_reason(raw: str) -> str:
    """Explain why a member's name cannot be stored, in plain words."""
    name = PurePosixPath(raw.replace("\\", "/")).name.rstrip(" .")
    if not name or name in {".", ".."}:
        return "the name is empty or points at a folder"
    if name.lower() in _IGNORED_MEMBER_NAMES:
        return _IGNORED_MEMBER_NAMES[name.lower()]
    if "__MACOSX" in raw:
        return "it is macOS archive metadata, not a document"
    if _WINDOWS_DEVICE.fullmatch(name.split(".", 1)[0].rstrip(" ")):
        return "it is a name Windows reserves for a device"
    if name.startswith("."):
        return "it is a hidden file"
    if any(ord(c) < 32 or c in '<>:"|?*' for c in name):
        return "its name contains characters Windows cannot store"
    return "its name cannot be stored safely"


def _safe_name(raw: str, used: set[str]) -> str | None:
    """A flat, harmless file name for a member, or None when it is unusable."""

    name = PurePosixPath(raw.replace("\\", "/")).name.rstrip(" .")
    if not name or name in {".", ".."}:
        return None
    if name.startswith(".") or any(ord(c) < 32 or c in '<>:"|?*' for c in name):
        return None
    if _WINDOWS_DEVICE.fullmatch(name.split(".", 1)[0].rstrip(" ")):
        return None
    if name.lower() in _IGNORED_MEMBER_NAMES or "__MACOSX" in raw:
        return None
    if name.lower().endswith(_ARCHIVE_SUFFIXES):
        return f"~nested~{name}"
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
    created = False
    try:
        with destination.open("xb") as out:
            created = True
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
        if created:
            destination.unlink(missing_ok=True)
        if isinstance(exc, ArchiveLimit):
            raise
        return str(exc) or exc.__class__.__name__
    return ""


def _zip_snapshot(handle) -> str:
    file_stat = os.fstat(handle.fileno())
    return f"{file_stat.st_dev}:{file_stat.st_ino}:{file_stat.st_size}:{file_stat.st_mtime_ns}:{file_stat.st_ctime_ns}"


def _zip_member(info, used: set[str]) -> tuple[str | None, str]:
    if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16):
        return None, ""
    name = _safe_name(info.filename, used)
    if name is None:
        return None, _unusable_name_reason(info.filename)
    if name.startswith("~nested~"):
        return None, "archives inside archives are not expanded"
    if info.file_size > MAX_MEMBER_BYTES:
        return None, "larger than 100 MB"
    if info.flag_bits & 0x1:
        return None, "password-protected member"
    return name, ""


def zip_members(path: Path) -> dict:
    """List usable member names, without opening any compressed member."""
    try:
        with path.open("rb") as handle:
            stamp = _zip_snapshot(handle)
            if os.fstat(handle.fileno()).st_size > MAX_ARCHIVE_INPUT_BYTES:
                raise ArchiveLimit("the archive is larger than 400 MB")
            _check_zip_directory(handle)
            with zipfile.ZipFile(handle) as bundle:
                if any(marker in bundle.NameToInfo for marker in _DOCUMENT_MARKERS):
                    raise ArchiveLimit("this file is an Office document, not a ZIP bundle")
                used: set[str] = set()
                members = []
                for index, info in enumerate(bundle.infolist()):
                    name, _ = _zip_member(info, used)
                    if name is not None:
                        members.append({"index": index, "name": info.filename, "size": info.file_size})
                if _zip_snapshot(handle) != stamp:
                    raise ArchiveLimit("the archive changed; choose it again")
    except (ArchiveLimit, zipfile.BadZipFile, OSError, RuntimeError) as exc:
        raise ValueError("Could not list ZIP files. Choose a readable ZIP within the import limits.") from exc
    return {"members": members, "snapshot": stamp, "max_selected": MAX_ARCHIVE_ENTRIES}


def _expand_zip(archive: Path, destination: Path, check_cancel=None, selection=None) -> Expansion:
    result = Expansion(archive)
    running = [0]
    used: set[str] = set()
    directories = 0
    try:
        with ExitStack() as readers:
            handle = readers.enter_context(archive.open("rb"))
            _check_zip_directory(handle)
            bundle = readers.enter_context(zipfile.ZipFile(handle))
            if selection and _zip_snapshot(handle) != selection["snapshot"]:
                raise ValueError("The ZIP changed after you chose its files. Choose it again. No files were imported.")
            selected = set(selection["members"]) if selection else None
            found = set()
            entries = bundle.infolist()
            for index, info in enumerate(entries):
                if check_cancel is not None:
                    check_cancel()
                if index >= MAX_ARCHIVE_HEADERS:
                    result.skipped.append("archive has too many entries")
                    break
                if selected is not None and index not in selected:
                    continue
                if info.is_dir():
                    directories += 1
                    continue
                if stat.S_ISLNK(info.external_attr >> 16):
                    result.skipped.append(
                        f"skipped {info.filename}: it is a linked entry, not a regular file"
                    )
                    continue
                if len(result.paths) >= MAX_ARCHIVE_ENTRIES:
                    result.skipped.append(
                        f"stopped after {MAX_ARCHIVE_ENTRIES} files inside the archive"
                    )
                    break
                name, problem = _zip_member(info, used)
                if name is None:
                    if problem:
                        result.skipped.append(f"skipped {info.filename}: {problem}")
                    continue
                found.add(index)
                target = destination / name
                with bundle.open(info) as source:
                    problem = _write_member(source, target, MAX_MEMBER_BYTES, running)
                if problem:
                    result.skipped.append(f"skipped {info.filename}: {problem}")
                    continue
                result.paths.append(target)
            if selection and (
                found != selected or len(result.paths) != len(selected)
                or _zip_snapshot(handle) != selection["snapshot"]
            ):
                raise ValueError("Could not read the selected ZIP files. Choose the ZIP again. No files were imported.")
            if not result.paths and not result.skipped:
                result.empty_kind = "folders" if directories else "empty"
    except (ArchiveLimit, zipfile.BadZipFile, OSError, RuntimeError) as exc:
        result.error = f"the archive could not be opened: {exc}"
    return result


def _expand_tar(archive: Path, destination: Path, check_cancel=None, *, compressed=False) -> Expansion:
    result = Expansion(archive)
    running = [0]
    used: set[str] = set()
    directories = 0
    try:
        with ExitStack() as readers:
            stream = readers.enter_context(gzip.open(archive, "rb") if compressed else archive.open("rb"))
            bundle = readers.enter_context(tarfile.open(fileobj=_BoundedTarStream(stream), mode="r|"))
            for index, member in enumerate(bundle):
                if check_cancel is not None:
                    check_cancel()
                if index >= MAX_ARCHIVE_HEADERS:
                    result.skipped.append("archive has too many entries")
                    break
                if member.isdir():
                    directories += 1
                    continue
                if not member.isfile():
                    continue
                if len(result.paths) >= MAX_ARCHIVE_ENTRIES:
                    result.skipped.append(
                        f"stopped after {MAX_ARCHIVE_ENTRIES} files inside the archive"
                    )
                    break
                name = _safe_name(member.name, used)
                if name is None:
                    result.skipped.append(
                        f"skipped {member.name}: {_unusable_name_reason(member.name)}"
                    )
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
            if not result.paths and not result.skipped:
                result.empty_kind = "folders" if directories else "empty"
    except (ArchiveLimit, tarfile.TarError, OSError, EOFError) as exc:
        result.error = f"the archive could not be opened: {exc}"
    return result


def _expand_gzip(archive: Path, destination: Path) -> Expansion:
    """A bare .gz holds one file; its name is the name without .gz."""

    result = Expansion(archive)
    running = [0]
    name = Path(archive.name)
    stem = name.name[:-3] if name.name.lower().endswith(".gz") else name.stem
    stem = _safe_name(stem, set())
    if stem is None:
        result.skipped.append("skipped a file whose name Windows cannot store")
        return result
    if stem.startswith("~nested~"):
        result.skipped.append("archives inside archives are not expanded")
        return result
    target = destination / stem
    try:
        with gzip.open(archive, "rb") as source:
            problem = _write_member(source, target, MAX_MEMBER_BYTES, running)
    except (OSError, EOFError) as exc:
        result.error = f"the archive could not be opened: {exc}"
        return result
    if problem:
        result.skipped.append(f"skipped {stem}: {problem}")
    else:
        result.paths.append(target)
    return result


def expand(archive: Path, *, staging_stack: ExitStack | None = None, check_cancel=None, selection=None) -> Expansion:
    """Expand one archive into a newly created temporary directory."""

    archive = Path(archive)
    name = archive.name.lower()
    if archive.stat().st_size > MAX_ARCHIVE_INPUT_BYTES:
        return Expansion(archive, error="the archive is larger than 400 MB")
    with archive.open("rb") as source:
        head = source.read(512)
    compressed = head.startswith(_GZIP_MAGIC)
    if head.startswith(_ZIP_MAGIC) or (not compressed and zipfile.is_zipfile(archive)):
        kind = "zip"
    elif compressed and not name.endswith((".tar.gz", ".tgz")):
        if name.endswith(".gz"):
            kind = "gz"
        else:
            try:
                with gzip.open(archive, "rb") as source:
                    tar_head = source.read(512)
            except (OSError, EOFError) as exc:
                return Expansion(archive, error=f"the archive could not be opened: {exc}")
            kind = "tar" if tar_head[257:262] == b"ustar" else "gz"
    elif name.endswith((".tar", ".tar.gz", ".tgz")) or head[257:262] == b"ustar":
        kind = "tar"
    else:
        return Expansion(archive, error="the archive format is not recognised")

    if selection and kind != "zip":
        raise ValueError("The ZIP changed after you chose its files. Choose it again.")

    try:
        staging = private_staging.TemporaryDirectory("archive")
    except OSError:
        return Expansion(archive, error="could not create a temporary archive folder")
    destination = Path(staging.name)
    try:
        if kind == "zip":
            result = _expand_zip(archive, destination, check_cancel, selection)
        elif kind == "tar":
            result = _expand_tar(archive, destination, check_cancel, compressed=compressed)
        else:
            result = _expand_gzip(archive, destination)
    except BaseException:
        staging.cleanup()
        raise
    if result.ok and result.paths:
        # Consumers need these paths beyond this call. Only this process's
        # directories are cleaned up; never sweep a predictable shared root.
        if staging_stack is None:
            atexit.register(staging.cleanup)
        else:
            staging_stack.callback(staging.cleanup)
    else:
        staging.cleanup()
    return result


def expand_paths(
    paths: list[Path], *, max_files: int | None = None, max_bytes: int | None = None,
    check_cancel=None, staging: ExitStack | None = None, selections: dict | None = None,
) -> tuple[list[Path], list[dict]]:
    """Replace every archive in an intake list with the files inside it.

    Returns the flattened list and one report per archive, so the caller can tell
    a person what came from where instead of silently changing the count.
    """

    flattened: list[Path] = []
    reports: list[dict] = []
    total = 0

    def add(path: Path):
        nonlocal total
        if max_files is not None and len(flattened) >= max_files:
            raise ValueError(
                f"This selection holds more than {max_files} documents once its archives "
                "are opened. Add them in smaller batches. No files were imported."
            )
        if max_bytes is not None:
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            # Let intake report an oversized individual source as a file warning.
            if size <= MAX_MEMBER_BYTES:
                total += size
            if total > max_bytes:
                limit = max_bytes // (1024 * 1024)
                raise ValueError(f"This batch exceeds {limit} MiB. Choose a smaller batch. No files were imported.")
        flattened.append(path)

    pending = dict(selections or {})
    for path in paths:
        key = os.path.normcase(os.path.abspath(path))
        selection = pending.pop(key, None)
        if check_cancel is not None:
            check_cancel()
        if selection is None and not is_archive(path):
            add(path)
            continue
        try:
            result = expand(path, staging_stack=staging, check_cancel=check_cancel, selection=selection)
        except OSError:
            result = Expansion(path, error="the archive became unavailable during import")
        if selection and not result.ok:
            raise ValueError("Could not open the selected ZIP. Choose it again. No files were imported.")
        retained = False
        if result.ok:
            # An archive whose every member was refused (a device name, a
            # nested archive) contributes nothing: handing the archive itself
            # to intake would only file it as an unknown binary.
            for member in result.paths:
                add(member)
        elif result.skipped:
            pass
        else:
            add(path)
            retained = True
        reports.append({
            "archive": Path(path).name,
            "files": len(result.paths),
            "skipped": result.skipped,
            "error": result.error,
            "empty_kind": result.empty_kind if result.ok and not result.paths else "",
            "retained": retained,
        })
    if pending:
        raise ValueError("A selected ZIP is no longer available. Choose it again. No files were imported.")
    return flattened, reports
