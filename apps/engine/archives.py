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
import shutil
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

MAX_ARCHIVE_ENTRIES = 200
MAX_MEMBER_BYTES = 100 * 1024 * 1024
MAX_EXPANDED_BYTES = 400 * 1024 * 1024
KEEP_DAYS = 7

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


def _root() -> Path:
    base = Path(tempfile.gettempdir()) / "ca-unpacker-archives"
    base.mkdir(parents=True, exist_ok=True)
    return base


def _cache_dir(archive: Path) -> Path:
    digest = hashlib.sha256()
    with archive.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    directory = _root() / digest.hexdigest()[:16]
    if not directory.exists():
        _created.append(directory)
    return directory


def _safe_name(raw: str, used: set[str]) -> str | None:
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
    marker = destination / ".complete"
    if marker.exists():
        paths = sorted(
            path for path in destination.iterdir() if path.is_file() and path.name != ".complete"
        )
        return Expansion(archive, paths=paths)

    destination.mkdir(parents=True, exist_ok=True)
    if kind == "zip":
        result = _expand_zip(archive, destination)
    elif kind == "tar":
        result = _expand_tar(archive, destination)
    else:
        result = _expand_gzip(archive, destination)
    if result.ok:
        marker.write_text(f"{archive.name}\n", encoding="utf-8")
    return result


def expand_paths(paths: list[Path]) -> tuple[list[Path], list[dict]]:
    """Replace every archive in an intake list with the files inside it.

    Returns the flattened list and one report per archive, so the caller can tell
    a person what came from where instead of silently changing the count.
    """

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


def _cleanup_cache(max_age_days: int = KEEP_DAYS) -> None:
    import time

    base = Path(tempfile.gettempdir()) / "ca-unpacker-archives"
    if not base.is_dir():
        return
    deadline = time.time() - max_age_days * 86400
    for child in base.iterdir():
        try:
            if child.is_dir() and child.stat().st_mtime < deadline:
                shutil.rmtree(child, ignore_errors=True)
        except OSError:
            continue


_cleanup_cache()
atexit.register(lambda: [shutil.rmtree(path, ignore_errors=True) for path in _created])
