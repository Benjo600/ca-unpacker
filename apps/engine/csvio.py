"""Reading text exports that were written on a Windows machine.

A CA's Tally or Zoho export is rarely plain UTF-8. It is Unicode with a BOM, or
it is a Windows code page. Two readers used to disagree about this: the SAP
reader tried three encodings and guessed the delimiter, while the Zoho reader
opened UTF-8 with a comma and gave up on anything else. Same file, two answers.

This module is the single place that decides:

* **encoding** — UTF-16 when the file starts with its byte-order mark, otherwise
  UTF-8 (with or without BOM), then Windows-1252. UTF-16 is never guessed
  without a BOM, because doing so turns a code-page file into hangul.
* **delimiter** — comma, semicolon, tab or pipe, by which one appears most often
  in the first lines,
* and whether a file decoded at all, because a file that cannot be decoded must
  be refused rather than filled with replacement characters.

Strict mode is the default: ``decode`` returns ``None`` when no encoding fits,
which is the caller's signal to report the file instead of parsing junk.
"""

from __future__ import annotations

from pathlib import Path

UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")
FALLBACK_ENCODINGS = ("utf-8-sig", "cp1252")
DELIMITERS = (",", ";", "\t", "|")


def _candidates(head: bytes) -> tuple[str, ...]:
    if head.startswith(UTF16_BOMS):
        return ("utf-16",)
    return FALLBACK_ENCODINGS


def decode(path: Path, *, strict: bool = True) -> str | None:
    """Text from a file, or None when nothing decodes it (strict mode)."""

    path = Path(path)
    try:
        with path.open("rb") as handle:
            head = handle.read(4)
    except OSError:
        return None
    for encoding in _candidates(head):
        try:
            return path.read_text(encoding=encoding)
        except (UnicodeError, UnicodeDecodeError):
            continue
        except OSError:
            return None
    if strict:
        return None
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def encoding_of(path: Path) -> str:
    """The name of the encoding that decoded the file, for the citation."""

    path = Path(path)
    try:
        with path.open("rb") as handle:
            head = handle.read(4)
    except OSError:
        return ""
    for encoding in _candidates(head):
        try:
            path.read_text(encoding=encoding)
            return encoding
        except (UnicodeError, UnicodeDecodeError):
            continue
        except OSError:
            break
    return ""


def choose_delimiter(text: str) -> str:
    """The delimiter a table most likely uses: comma, semicolon, tab or pipe."""

    sample_lines = text.splitlines()[:8]
    best = ","
    best_count = 0
    for delimiter in DELIMITERS:
        count = sum(line.count(delimiter) for line in sample_lines)
        if count > best_count:
            best, best_count = delimiter, count
    return best
