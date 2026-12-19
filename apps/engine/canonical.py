"""Folder inventory: what is really in the folder, what repeats, what cannot be read.

Every file is identified by its bytes, not its name.  Identical files collapse
to one canonical copy; near-duplicates (a rescan, a re-download, a photograph of
a printout) are grouped by the facts printed on them.  A file in a format the
engine cannot read directly is converted locally where possible and reported
where not.  Originals are never modified or deleted: a converted copy points
back at the original's fingerprint.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path

from apps.engine.classifier import Classification, classify_path
from apps.engine.kinds import IMAGE_SUFFIXES, SPREADSHEET_SUFFIXES, TALLY_SUFFIXES

#: Reading methods, best first.  A file with a real text layer outranks a scan
#: of the same document when one copy has to be chosen.
_READ_RANK = {"native": 3, "office": 2, "ocr": 1, "none": 0}

GSTIN_RE = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b")
#: The label is mandatory: without it the pattern happily reads the word after
#: "Invoice Date" and treats it as the invoice number.
INVOICE_NO_RE = re.compile(
    r"(?:invoice|inv|bill)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9/\-]{2,20})",
    re.I,
)
AMOUNT_RE = re.compile(r"\b\d[\d,]*\.\d{2}\b")

#: Containers the engine has no local reader for.  Named so the report can ask
#: the client for a specific export instead of saying "unsupported".
_KNOWN_UNREADABLE = {
    ".pages": "Apple Pages file — ask the client to export it as PDF",
    ".key": "Apple Keynote file — ask the client to export it as PDF",
    ".numbers": "Apple Numbers file — ask the client to export it as XLSX",
    ".msg": "saved Outlook email — ask the client to save the attachment instead",
    ".eml": "saved email — ask the client to save the attachment instead",
    ".heic": "Apple photo format — ask the client for a JPG or the original PDF",
    ".heif": "Apple photo format — ask the client for a JPG or the original PDF",
    ".7z": "7-Zip archive — ask for a ZIP or the extracted files",
    ".rar": "RAR archive — ask for a ZIP or the extracted files",
}

_TEXT_SUFFIXES = frozenset({".json", ".xml", ".txt", ".csv"})

#: Bounds for one folder analysis.  The file cap matches the import cap in
#: ``dump.MAX_FOLDER_FILES`` so folder health never reads more documents than an
#: import would; the entry/depth caps keep a tree of empty folders or a link loop
#: from turning the scan itself into unbounded work.
MAX_FOLDER_FILES = 400
MAX_SCAN_ENTRIES = 12_000
MAX_SCAN_DEPTH = 64


@dataclass
class FileItem:
    path: Path
    sha256: str
    size: int
    suffix: str
    kind: str
    confidence: float
    read_via: str = "none"
    text: str = ""
    line_count: int = 0
    error: str | None = None
    converted: bool = False
    duplicate_of: str | None = None
    duplicate_reason: str | None = None

    @property
    def usable(self) -> bool:
        return self.error is None

    @property
    def key(self) -> str:
        return str(self.path)

    def quality(self) -> tuple:
        """Canonical-copy ranking.  Bigger is better; see ``_choose_canonical``."""
        return (
            _READ_RANK.get(self.read_via, 0),
            self.line_count,
            self.size,
        )

    def to_dict(self) -> dict:
        return {
            "path": str(self.path),
            "name": self.path.name,
            "sha256": self.sha256,
            "size": self.size,
            "suffix": self.suffix,
            "kind": self.kind,
            "confidence": self.confidence,
            "read_via": self.read_via,
            "line_count": self.line_count,
            "converted": self.converted,
            "duplicate_of": self.duplicate_of,
            "duplicate_reason": self.duplicate_reason,
            "error": self.error,
        }


@dataclass
class FolderPlan:
    items: list[FileItem] = field(default_factory=list)
    #: Symlinks/junctions met while scanning.  Only the path inside the chosen
    #: folder and a plain-language reason are kept; the link target is never
    #: followed or printed.
    linked: list[dict] = field(default_factory=list)
    truncated: bool = False
    limit: int = MAX_FOLDER_FILES
    discovered: int = 0
    scan_truncated: bool = False
    scan_errors: list[str] = field(default_factory=list)

    @property
    def canonical(self) -> list[FileItem]:
        return [item for item in self.items if item.duplicate_of is None and item.usable]

    @property
    def duplicates(self) -> list[FileItem]:
        return [item for item in self.items if item.duplicate_of is not None]

    @property
    def unreadable(self) -> list[FileItem]:
        return [item for item in self.items if not item.usable]

    @property
    def converted(self) -> list[FileItem]:
        return [item for item in self.items if item.converted]

    def by_kind(self) -> dict[str, list[FileItem]]:
        grouped: dict[str, list[FileItem]] = {}
        for item in self.canonical:
            grouped.setdefault(item.kind, []).append(item)
        return grouped

    def warnings(self) -> list[str]:
        notes: list[str] = []
        if self.discovered > len(self.items):
            notes.append(
                f"Found {self.discovered} files; only the first {len(self.items)} were "
                f"analysed (limit {self.limit}). Choose smaller subfolders to cover the rest."
            )
        if self.scan_truncated:
            notes.append(
                "This folder was too large to scan completely, so some folders or files "
                "were not checked. Choose smaller subfolders."
            )
        if self.linked:
            notes.append(
                f"{len(self.linked)} linked item(s) (junction or symbolic link) were not "
                "opened because they can point outside the chosen folder."
            )
        notes.extend(self.scan_errors)
        return notes

    def summary(self) -> dict:
        return {
            "files": len(self.items),
            "usable": len(self.canonical),
            "duplicates": len(self.duplicates),
            "unreadable": len(self.unreadable),
            "converted": len(self.converted),
            "kinds": {kind: len(items) for kind, items in self.by_kind().items()},
            "truncated": self.truncated,
            "limit": self.limit,
            "discovered": self.discovered,
            "scan_truncated": self.scan_truncated,
            "linked": len(self.linked),
        }


def hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_text(path: Path, kind: str) -> tuple[str, str, str | None]:
    """Return (text, read_via, error).  Never raises for a broken file."""
    suffix = path.suffix.lower()
    try:
        if kind == "unknown" and suffix in _KNOWN_UNREADABLE:
            return "", "none", _KNOWN_UNREADABLE[suffix]
        from apps.engine.parsers.office import is_office_path

        if is_office_path(path):
            from apps.engine.parsers.office import read_office_text

            read = read_office_text(path)
            if read.needs_ocr:
                return "", "none", "scanned pages inside an office document"
            if read.error:
                return "", "none", read.error
            return read.text, "office", None
        if suffix in _TEXT_SUFFIXES or suffix in TALLY_SUFFIXES:
            if suffix == ".xlsx":
                raise ValueError("spreadsheet")
            return path.read_text(encoding="utf-8", errors="ignore"), "native", None
        if suffix in SPREADSHEET_SUFFIXES:
            from apps.engine.parsers.sap.tables import read_table_samples

            samples = read_table_samples(path)
            if not samples:
                return "", "none", "spreadsheet could not be read"
            lines = []
            for sheet, matrix in samples:
                if sheet:
                    lines.append(str(sheet))
                for row in matrix:
                    lines.append(" ".join(str(cell) for cell in row if cell not in (None, "")))
            return "\n".join(lines), "native", None
        if suffix in IMAGE_SUFFIXES:
            from apps.engine.ocr import extract_image

            extracted = extract_image(path)
            text = "\n".join(page.text or "" for page in extracted.pages)
            if not text.strip():
                return "", "none", "no text could be recognised in this image"
            return text, "ocr", None
        from apps.engine.pdf_extract import extract_pdf

        extracted = extract_pdf(path)
        text = "\n".join(page.text or "" for page in extracted.pages)
        if text.strip():
            return text, "native" if extracted.engine != "none" else "ocr", None
        return "", "none", "no text layer and no local OCR result"
    except Exception as exc:  # broken file: report it, keep scanning
        return "", "none", f"{type(exc).__name__}: {exc}"


def inspect_file(path: Path) -> FileItem:
    path = Path(path)
    suffix = path.suffix.lower()
    try:
        size = path.stat().st_size
        digest = hash_file(path)
    except OSError as exc:
        return FileItem(
            path=path,
            sha256="",
            size=0,
            suffix=suffix,
            kind="unknown",
            confidence=0.0,
            error=f"file could not be opened: {exc}",
        )

    classification: Classification = classify_path(path)
    converted = suffix in {
        ".doc", ".docx", ".docm", ".rtf", ".odt", ".ods", ".odp",
        ".ppt", ".pptx", ".pptm", ".pps", ".ppsx", ".ppsm", ".pot",
        ".epub", ".xls", ".xlsm", ".xlsb",
    }
    text, read_via, error = _read_text(path, classification.kind)

    if converted and error is None:
        read_via = "office"

    item = FileItem(
        path=path,
        sha256=digest,
        size=size,
        suffix=suffix,
        kind=classification.kind,
        confidence=classification.confidence,
        read_via=read_via,
        text=text,
        line_count=sum(1 for line in text.splitlines() if line.strip()),
        error=error,
    )
    if error is None and classification.kind == "unknown":
        item.error = classification.reason
        item.read_via = "none"
    return item


def _invoice_identity(text: str) -> tuple[str, ...] | None:
    gstins = sorted(set(GSTIN_RE.findall(text.upper())))
    numbers = sorted({match.upper().strip() for match in INVOICE_NO_RE.findall(text)})
    if not numbers:
        return None
    # The money printed on the page is part of the identity: two copies that
    # disagree about the total are not the same document, and collapsing them
    # would hide the disagreement instead of reporting it.
    amounts = sorted({match.replace(",", "") for match in AMOUNT_RE.findall(text)})
    return ("invoice", *(gstins or ["?"]), *numbers, *amounts)


def _words(text: str) -> set[str]:
    cleaned = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return {word for word in cleaned.split() if len(word) > 2}


def _money_tokens(text: str) -> frozenset[str]:
    """Every amount printed on the page, separators removed.

    Two copies that disagree about any money are different documents, even when
    97% of their words match: an edited export must never be dismissed as "the
    same statement, another copy" while one of its rows disappears.
    """

    return frozenset(match.replace(",", "") for match in AMOUNT_RE.findall(text))


def _similar(a: str, b: str, threshold: float) -> bool:
    left, right = _words(a), _words(b)
    if not left or not right:
        return False
    overlap = len(left & right)
    return overlap / len(left | right) >= threshold


def _identity(item: FileItem) -> tuple[str, ...] | None:
    if not item.text:
        return None
    if item.kind in {"invoice", "vendor_statement"}:
        found = _invoice_identity(item.text)
        if found:
            return found
    return None


_COPY_MARKER_RE = re.compile(r"\b(copy|duplicate|backup|old)\b", re.I)


def _copy_penalty(name: str) -> tuple[int, int]:
    """Sort weight for a file's name: (copy markers, then shorter first).

    ``statement.pdf`` and ``statement (1).pdf`` are the same document; the
    download suffix is a reason to prefer the other one, not a virtue.  Without
    this, an alphabetical tie-break handed the keeper title to ``Copy of
    statement.pdf`` or to whatever sorted last.
    """

    stem = Path(name).stem.lower()
    markers = 1 if _COPY_MARKER_RE.search(stem) or re.search(r"\(\d+\)$", stem) else 0
    return (markers, len(stem))


def _choose_canonical(group: list[FileItem]) -> FileItem:
    def rank(item: FileItem) -> tuple:
        return (
            0 if item.usable else 1,  # an unreadable keeper helps nobody
            -item.quality()[0],
            -item.quality()[1],
            -item.quality()[2],
            *_copy_penalty(item.path.name),
            str(item.path).lower(),  # stable, predictable last resort
        )

    return min(group, key=rank)


def _mark_similar(items: list[FileItem], threshold: float = 0.97) -> None:
    """Collapse text-almost-equal copies in place (the near-duplicate pass)."""

    pool = [item for item in items if item.duplicate_of is None and item.usable and item.text]
    for index, item in enumerate(pool):
        if item.duplicate_of:
            continue
        for other in pool[index + 1 :]:
            if other.duplicate_of or other.kind != item.kind:
                continue
            if item.kind == "invoice" and _identity(item) and _identity(other):
                continue
            if _money_tokens(item.text) != _money_tokens(other.text):
                continue
            if _similar(item.text, other.text, threshold):
                keeper = _choose_canonical([item, other])
                loser = other if keeper is item else item
                loser.duplicate_of = str(keeper.path)
                loser.duplicate_reason = (
                    f"almost the same text as {keeper.path.name} (same document, different copy)"
                )
                if loser is item:
                    break


def _is_inside(path: Path, root: Path) -> bool:
    """True only when the resolved path is below the resolved folder root."""
    try:
        child = os.path.normcase(str(path))
        base = os.path.normcase(str(root))
        return os.path.commonpath([child, base]) == base
    except ValueError:
        # Different drives on Windows.
        return False


def _entry_is_reparse(info: os.stat_result) -> bool:
    if os.name != "nt":
        return False
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def _linked_entry(path: Path, reason: str = "linked item (junction or symbolic link) — not opened") -> dict:
    # Only the path as it appears inside the chosen folder is kept.  Never
    # resolve or print the target: it may be outside the folder the user chose.
    return {"path": str(path), "reason": reason}


def plan_folder(paths: list[Path | str], *, max_files: int | None = None) -> FolderPlan:
    """Inventory a folder: read, hash, group duplicates, pick one copy each.

    Directory links, Windows junctions and other reparse points are reported
    but never followed or read.  Every regular file is also checked after
    resolving its real path: a file whose target is outside the chosen folder
    root is skipped the same way.  Reading stops at ``max_files`` documents (or
    ``MAX_FOLDER_FILES``) and the plan records the limit, how many files were
    found, and a warning so callers can stay honest about a partial result.
    """
    plan = FolderPlan()
    limit = MAX_FOLDER_FILES if max_files is None else max(0, int(max_files))
    plan.limit = limit
    candidates: list[Path] = []
    visited_entries = 0

    for raw in paths:
        if plan.scan_truncated:
            break
        path = Path(raw)
        if path.is_dir():
            try:
                root = path.resolve(strict=True)
            except OSError:
                root = path.absolute()
            directory_candidates: list[Path] = []
            stack: list[tuple[Path, int]] = [(path, 0)]
            while stack and not plan.scan_truncated:
                folder, depth = stack.pop()
                if depth > MAX_SCAN_DEPTH:
                    plan.scan_truncated = True
                    continue
                try:
                    with os.scandir(folder) as entries:
                        for entry in entries:
                            if visited_entries >= MAX_SCAN_ENTRIES:
                                plan.scan_truncated = True
                                break
                            visited_entries += 1
                            child = folder / entry.name
                            try:
                                if entry.is_symlink():
                                    plan.linked.append(_linked_entry(child))
                                    continue
                                info = entry.stat(follow_symlinks=False)
                            except OSError:
                                continue
                            if _entry_is_reparse(info):
                                plan.linked.append(_linked_entry(child))
                                continue
                            if stat.S_ISDIR(info.st_mode):
                                if depth + 1 > MAX_SCAN_DEPTH:
                                    plan.scan_truncated = True
                                    continue
                                stack.append((child, depth + 1))
                            elif stat.S_ISREG(info.st_mode):
                                if entry.name.startswith("."):
                                    continue
                                try:
                                    resolved = child.resolve(strict=True)
                                except OSError:
                                    plan.linked.append(
                                        _linked_entry(child, "could not be verified inside the chosen folder — not opened")
                                    )
                                    continue
                                if not _is_inside(resolved, root):
                                    plan.linked.append(
                                        _linked_entry(child, "resolves outside the chosen folder — not opened")
                                    )
                                    continue
                                directory_candidates.append(child)
                except OSError as exc:
                    if folder == path:
                        raise
                    plan.scan_errors.append(
                        f"Could not scan a subfolder inside the chosen folder: {exc}"
                    )
            directory_candidates.sort(key=lambda p: str(p).lower())
            candidates.extend(directory_candidates)
        elif path.is_file():
            try:
                info = os.lstat(path)
            except OSError:
                info = None
            if info is not None and (
                stat.S_ISLNK(info.st_mode)
                or (
                    os.name == "nt"
                    and getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
                )
            ):
                plan.linked.append(_linked_entry(path))
            else:
                candidates.append(path)

    plan.linked.sort(key=lambda entry: entry["path"].lower())
    plan.discovered = len(candidates)
    plan.truncated = plan.scan_truncated or plan.discovered > limit
    for child in candidates[:limit]:
        plan.items.append(inspect_file(child))

    # Exact duplicates: same bytes, whatever the names say.  Only readable
    # copies are collapsed: "this one is a duplicate" is a claim the reader can
    # act on, and no one can act on a duplicate of a file that will not open.
    by_hash: dict[str, list[FileItem]] = {}
    for item in plan.items:
        if item.sha256 and item.usable:
            by_hash.setdefault(item.sha256, []).append(item)
    for group in by_hash.values():
        if len(group) < 2:
            continue
        keeper = _choose_canonical(group)
        for item in group:
            if item is keeper:
                continue
            item.duplicate_of = str(keeper.path)
            item.duplicate_reason = f"identical file content (same fingerprint) as {keeper.path.name}"

    # Near-duplicates: different bytes, same facts on the page.
    remaining = [item for item in plan.items if item.duplicate_of is None and item.usable]
    identities: dict[tuple[str, ...], list[FileItem]] = {}
    for item in remaining:
        key = _identity(item)
        if key:
            identities.setdefault(key, []).append(item)
    for group in identities.values():
        if len(group) < 2:
            continue
        keeper = _choose_canonical(group)
        for item in group:
            if item is keeper:
                continue
            item.duplicate_of = str(keeper.path)
            item.duplicate_reason = (
                f"same invoice identity (tax number, invoice number and amount) as "
                f"{keeper.path.name}; kept the copy with the better text"
            )

    # Text-similarity near-duplicates for kinds with no identity key.
    _mark_similar(plan.items)
    return plan


def report(plan: FolderPlan) -> dict:
    return {
        "summary": plan.summary(),
        "warnings": plan.warnings(),
        "linked": [dict(entry) for entry in plan.linked],
        "duplicates": [
            {
                "path": str(item.path),
                "duplicate_of": item.duplicate_of,
                "reason": item.duplicate_reason,
            }
            for item in plan.duplicates
        ],
        "unreadable": [
            {"path": str(item.path), "reason": item.error} for item in plan.unreadable
        ],
        "converted": [
            {"path": str(item.path), "from": item.suffix, "read_via": item.read_via}
            for item in plan.converted
        ],
        "files": [item.to_dict() for item in plan.items],
    }


def dump_report(plan: FolderPlan, path: Path) -> None:
    path.write_text(json.dumps(report(plan), indent=2), encoding="utf-8")
