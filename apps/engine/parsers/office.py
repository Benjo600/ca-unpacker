"""Read office documents locally through Firecrawl's AnyDoc reader.

AnyDoc converts Word, PowerPoint, Excel (including legacy .xls), OpenDocument,
RTF, EPUB, CSV and text-bearing PDFs to Markdown in one call, in-process, with
no model downloads and no network access. We call it without the ``ocr``
option on purpose: a scanned page must fail here rather than upload the client
document to a hosted service.

The converted Markdown is turned into the same ``ExtractedPdf`` shape the PDF
and OCR readers produce, so the existing bank and invoice parsers keep working
unchanged.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from apps.engine.pdf_extract import ExtractedPdf, ExtractedTable, LineBox, PageText, WordBox

#: Formats AnyDoc reads in-process. Kept here so intake, the classifier and the
#: parsers all agree on one list.
OFFICE_SUFFIXES = frozenset(
    {
        ".doc",
        ".docx",
        ".docm",
        ".rtf",
        ".odt",
        ".ods",
        ".odp",
        ".ppt",
        ".pptx",
        ".pptm",
        ".pps",
        ".ppsx",
        ".ppsm",
        ".pot",
        ".epub",
        ".xls",
        ".xlsx",
        ".xlsm",
        ".xlsb",
        ".csv",
    }
)

_CHAR_WIDTH = 6.0
_LINE_HEIGHT = 12.0
_TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
_TABLE_RULE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")


@dataclass
class OfficeText:
    """Outcome of reading one office file."""

    markdown: str = ""
    text: str = ""
    document_format: str | None = None
    error: str | None = None
    needs_ocr: bool = False
    ocr_pages: list[int] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None and not self.needs_ocr and bool(self.markdown.strip())


def is_office_path(path: Path | str) -> bool:
    return Path(path).suffix.lower() in OFFICE_SUFFIXES


def anydoc_available() -> bool:
    try:
        import anydoc  # noqa: F401
    except Exception:
        return False
    return True


def _fail_message(exc: Exception) -> tuple[str, bool, list[int]]:
    """Translate an AnyDoc error into (message, needs_ocr, pages)."""
    name = type(exc).__name__
    if name == "NeedsOcrError":
        pages = list(getattr(exc, "pages", []) or [])
        return (
            "This document is a scan with no text layer. Recognise it as an image instead.",
            True,
            pages,
        )
    if name == "EncryptedError":
        return ("This document is password-protected. Remove the password and re-import it.", False, [])
    if name == "MalformedError":
        return ("This document is damaged or not a real office file.", False, [])
    if name == "MissingPartError":
        return ("This document is missing a part the reader needs.", False, [])
    if name == "ResourceLimitError":
        return ("This document is too large or too deeply nested to read safely.", False, [])
    return (f"This document could not be read ({name}).", False, [])


def read_office_text(path: Path | str) -> OfficeText:
    """Convert one office document to Markdown. Never touches the network."""
    source = Path(path)
    try:
        import anydoc
    except Exception:
        return OfficeText(error="The office-document reader is not installed.")

    try:
        document_format = None
        try:
            detected = anydoc.format_from_path(source)
            document_format = getattr(detected, "value", None) or (
                str(detected) if detected is not None else None
            )
        except Exception:
            document_format = None
        markdown = anydoc.to_markdown(str(source))
    except Exception as exc:  # AnyDoc raises typed errors; keep them honest
        message, needs_ocr, pages = _fail_message(exc)
        return OfficeText(
            document_format=document_format,
            error=None if needs_ocr else message,
            needs_ocr=needs_ocr,
            ocr_pages=pages,
        )
    return OfficeText(
        markdown=markdown or "",
        text=_plain_text(markdown or ""),
        document_format=document_format,
    )


def _plain_text(markdown: str) -> str:
    """Markdown flattening for keyword detection, not for parsing."""
    lines = []
    for raw in markdown.splitlines():
        line = raw.strip()
        if not line or _TABLE_RULE.match(line):
            continue
        if _TABLE_ROW.match(line):
            cells = _cells(line)
            lines.append(" ".join(cell for cell in cells if cell))
            continue
        lines.append(line)
    return "\n".join(lines)


def _cells(line: str) -> list[str]:
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|"):
        stripped = stripped[:-1]
    return [cell.strip() for cell in stripped.split("|")]


def _tables(markdown: str, page: int) -> list[ExtractedTable]:
    tables: list[ExtractedTable] = []
    grid: list[list[str | None]] = []
    for raw in markdown.splitlines():
        if _TABLE_ROW.match(raw):
            if _TABLE_RULE.match(raw):
                continue
            grid.append([cell or None for cell in _cells(raw)])
            continue
        if grid:
            if len(grid) >= 2:
                tables.append(ExtractedTable(page=page, grid=grid, engine="anydoc"))
            grid = []
    if len(grid) >= 2:
        tables.append(ExtractedTable(page=page, grid=grid, engine="anydoc"))
    return tables


def extract_office(path: Path | str) -> ExtractedPdf:
    """Build the shared extraction shape from an office document.

    Lines carry synthetic geometry: one row per Markdown line, top to bottom.
    AnyDoc does not report coordinates, so nothing here can be used as proof of
    page position — the parsers only need a stable reading order.
    """
    read = read_office_text(path)
    if read.error:
        raise ValueError(read.error)
    if read.needs_ocr:
        raise ValueError(
            "This document is a scan with no text layer. Import it as an image so "
            "the local recogniser can read it."
        )

    lines: list[LineBox] = []
    words: list[WordBox] = []
    y = 0.0
    for raw in read.markdown.splitlines():
        text = raw.strip()
        if not text or _TABLE_RULE.match(text):
            continue
        if _TABLE_ROW.match(text):
            text = "  ".join(cell for cell in _cells(text) if cell)
            if not text:
                continue
        width = max(len(text) * _CHAR_WIDTH, _CHAR_WIDTH)
        lines.append(
            LineBox(page=1, text=text, x=0.0, y=y, width=width, height=_LINE_HEIGHT)
        )
        x = 0.0
        for token in text.split():
            token_width = max(len(token) * _CHAR_WIDTH, _CHAR_WIDTH)
            words.append(
                WordBox(
                    page=1,
                    text=token,
                    x=x,
                    y=y,
                    width=token_width,
                    height=_LINE_HEIGHT,
                )
            )
            x += token_width + _CHAR_WIDTH
        y += _LINE_HEIGHT

    page_text = read.text or read.markdown
    return ExtractedPdf(
        pdf_type="text_based",
        page_count=1,
        pages=[PageText(page=1, text=page_text)],
        lines=lines,
        words=words,
        tables=_tables(read.markdown, 1),
        engine="anydoc",
        page_methods={1: "anydoc"},
    )
