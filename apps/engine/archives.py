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
import re
import stat
import tarfile
import tempfile
import zipfile
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

MAX_ARCHIVE_ENTRIES = 200
MAX_MEMBER_BYTES = 100 * 1024 * 1024
MAX_EXPANDED_BYTES = 400 * 1024 * 1024
MAX_ARCHIVE_HEADERS = 2000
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


def _safe_name(raw: str, used: set[str]) -> str | None:
    """A flat, harmless file name for a member, or None when it is unusable."""

    name = PurePosixPath(raw.replace("\\", "/")).name.rstrip(" .")
    if not name or name in {".", ".."}:
        return None
    if name.startswith(".") or any(ord(c) < 32 or c in '<>:"|?*' for c in name):
        return None
    if _WINDOWS_DEVICE.fullmatch(name.split(".", 1)[0].rstrip(" ")):
        return None
    if name.lower() in {"readme.md", "readme.txt", "thumbs.db", "desktop.ini"}:
        return None
    if "__MACOSX" in raw:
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
        return str(exc) or exc.__class__.__name__
    return ""


def _expand_zip(archive: Path, destination: Path) -> Expansion:
    result = Expansion(archive)
    running = [0]
    used: set[str] = set()
    try:
        with zipfile.ZipFile(archive) as bundle:
            for index, info in enumerate(bundle.infolist()):
                if index >= MAX_ARCHIVE_HEADERS:
                    result.skipped.append("archive has too many entries")
                    break
                if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16):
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
            for index, member in enumerate(bundle):
                if index >= MAX_ARCHIVE_HEADERS:
                    result.skipped.append("archive has too many entries")
                    break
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
    stem = _safe_name(stem, set())
    if stem is None:
        result.error = "the archive has no usable file name inside it"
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


def expand(archive: Path, *, staging_stack: ExitStack | None = None) -> Expansion:
    """Expand one archive into a newly created temporary directory."""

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

    try:
        staging = tempfile.TemporaryDirectory(prefix="ca-unpacker-archive-")
    except OSError:
        return Expansion(archive, error="could not create a temporary archive folder")
    destination = Path(staging.name)
    if kind == "zip":
        result = _expand_zip(archive, destination)
    elif kind == "tar":
        result = _expand_tar(archive, destination)
    else:
        result = _expand_gzip(archive, destination)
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
    check_cancel=None, staging: ExitStack | None = None,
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

    for path in paths:
        if check_cancel is not None:
            check_cancel()
        if not is_archive(path):
            add(path)
            continue
        try:
            result = expand(path, staging_stack=staging)
        except OSError:
            result = Expansion(path, error="the archive became unavailable during import")
        reports.append({
            "archive": Path(path).name,
            "files": len(result.paths),
            "skipped": result.skipped,
            "error": result.error,
        })
        if result.ok:
            for member in result.paths:
                add(member)
        else:
            add(path)
    return flattened, reports
