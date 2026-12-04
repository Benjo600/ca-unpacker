from __future__ import annotations

import contextvars
import copy
import hashlib
import logging
import re
import threading
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from apps.engine.parse_budget import checkpoint

_log = logging.getLogger(__name__)


@dataclass
class PageText:
    page: int
    text: str
    needs_ocr: bool = False


@dataclass
class LineBox:
    page: int
    text: str
    x: float
    y: float
    width: float
    height: float


@dataclass
class WordBox:
    page: int
    text: str
    x: float
    y: float
    width: float
    height: float
    # Recognition confidence 0..1 when the word came from an OCR engine.
    # ``None`` for native text-layer words.  Evidence only — never a gate.
    confidence: float | None = None


@dataclass
class ExtractedTable:
    page: int
    grid: list[list[str | None]]
    bbox: str | None = None
    engine: str = "pdfplumber"


@dataclass
class ExtractedPdf:
    pdf_type: str
    page_count: int
    pages: list[PageText] = field(default_factory=list)
    lines: list[LineBox] = field(default_factory=list)
    words: list[WordBox] = field(default_factory=list)
    tables: list[ExtractedTable] = field(default_factory=list)
    engine: str = "none"
    # Per-page extraction method, e.g. {3: "ocr:rapidocr"}.  Pages absent from
    # the map came from the native text layer.  Additive metadata.
    page_methods: dict[int, str] = field(default_factory=dict)
    # Non-fatal extraction notes (e.g. "page 4 could not be OCR read").
    warnings: list[str] = field(default_factory=list)
    # Set only for standalone image ingestion; native and scanned PDF paths are unchanged.
    image_review_code: str | None = None


_active_password: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "caunpacker_pdf_password", default=None
)

# Extraction cache: classification and parsing both call extract_pdf for the
# same file within seconds.  Re-running three engines twice doubles the cost
# of every import, so results are reused (keyed on path + size + mtime +
# password fingerprint).  The cap is tuned for the smallest machine the app
# runs on: 32 entries covers a whole folder of statements, and a 32 MB
# estimated-byte ceiling keeps a hundred-page scan from crowding out memory
# (this app shares a 7 GB PC with everything else).  It is bounded by an
# estimated byte cost as well as a count, because a 120-page scan is not the
# same object as a one-page invoice.  Callers receive a deep copy because
# parsers legitimately mutate the result during per-page merging.
_CACHE_LOCK = threading.Lock()
_CACHE: "OrderedDict[tuple, ExtractedPdf]" = OrderedDict()
_CACHE_SIZES: "OrderedDict[tuple, int]" = OrderedDict()
_CACHE_MAX = 32
_CACHE_MAX_BYTES = 32 * 1024 * 1024
_CACHE_PAGE_LIMIT = 120
_CACHE_PAGE_BYTES = 2048
_CACHE_BOX_BYTES = 200
_cached_bytes = 0


def _cache_fingerprint(path: Path, password: str | None) -> tuple | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    password_key = hashlib.sha256((password or "").encode("utf-8", "ignore")).hexdigest()[:16]
    return (str(path.resolve()).lower(), stat.st_size, stat.st_mtime_ns, password_key)


def _cache_get(key: tuple | None) -> ExtractedPdf | None:
    if key is None:
        return None
    with _CACHE_LOCK:
        stored = _CACHE.get(key)
        if stored is None:
            return None
        _CACHE.move_to_end(key)
    return copy.deepcopy(stored)


def _cache_cost(extracted: ExtractedPdf) -> int:
    """Rough bytes a cached result occupies, so the cap tracks real memory."""

    cost = _CACHE_PAGE_BYTES * max(1, extracted.page_count)
    cost += _CACHE_BOX_BYTES * (len(extracted.lines) + len(extracted.words))
    for table in extracted.tables:
        cost += _CACHE_BOX_BYTES * sum(len(row) for row in table.grid)
    return cost


def _cache_put(key: tuple | None, extracted: ExtractedPdf) -> None:
    global _cached_bytes
    if key is None or extracted.page_count > _CACHE_PAGE_LIMIT:
        return
    cost = _cache_cost(extracted)
    with _CACHE_LOCK:
        _CACHE[key] = copy.deepcopy(extracted)
        _CACHE.move_to_end(key)
        previous = _CACHE_SIZES.pop(key, 0)
        _CACHE_SIZES[key] = cost
        _cached_bytes += cost - previous
        while _CACHE and (len(_CACHE) > _CACHE_MAX or _cached_bytes > _CACHE_MAX_BYTES):
            old_key, _ = _CACHE.popitem(last=False)
            _cached_bytes -= _CACHE_SIZES.pop(old_key, 0)


@contextmanager
def using_password(password: str | None):
    token = _active_password.set(password)
    try:
        yield
    finally:
        _active_password.reset(token)


def current_pdf_password() -> str | None:
    return _resolve_password(None)


def extract_pdf(path: Path, password: str | None = None) -> ExtractedPdf:
    """Local extract only. Uses Firecrawl pdf-inspector on this PC, never uploads."""
    path = Path(path)
    secret = _resolve_password(password)
    cache_key = _cache_fingerprint(path, secret)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    encrypted, blocked, page_count = _check_password(path, secret)
    if blocked:
        return ExtractedPdf(pdf_type="encrypted", page_count=page_count, engine="pypdf")
    extracted = _extract_from_document(path, secret, encrypted=encrypted)
    from apps.engine.outcomes import has_incomplete_page_coverage

    if not has_incomplete_page_coverage({"warnings": extracted.warnings}):
        _cache_put(cache_key, extracted)
    return extracted


def _extract_from_document(work: Path, secret: str | None, *, encrypted: bool) -> ExtractedPdf:
    mupdf = _extract_with_pymupdf(work, secret)
    # The inspector accepts only a filename and has no password argument.
    # Never materialize an unlocked file just to use this optional fallback.
    inspector = None if encrypted else _extract_with_inspector(work)
    plumber = _extract_with_pdfplumber(work, secret)

    extracted = mupdf if (mupdf is not None and not _almost_no_lines(mupdf)) else inspector
    if extracted is None or _almost_no_lines(extracted):
        if plumber is not None:
            extracted = plumber
        elif mupdf is not None:
            extracted = mupdf

    for candidate in (mupdf, plumber):
        if candidate is not None and extracted is not None:
            if not extracted.tables and candidate.tables:
                extracted.tables = candidate.tables
            # The inspector's item boxes are deliberately kept for its own
            # parser; replacing them with token boxes makes line-order
            # parsers misread columns.  Tables are still merged above.
            if extracted.engine != "pdf-inspector" and len(candidate.words) > len(extracted.words):
                extracted.words = candidate.words
                if not extracted.lines or len(candidate.lines) > len(extracted.lines):
                    extracted.lines = candidate.lines

    if extracted is None:
        extracted = _extract_with_pypdf(work, secret)
    extracted = _normalize_extracted(extracted)

    # Hybrid per-page routing: OCR only the pages whose native text layer
    # is unusable, and never let an OCR pass overwrite better native
    # extraction on a page that already has usable text.
    return _apply_ocr_to_pages(extracted, work, secret)


def _resolve_password(password: str | None) -> str | None:
    if password is None:
        password = _active_password.get()
    if password is None:
        return None
    text = str(password)
    return text or None


def _check_password(path: Path, password: str | None) -> tuple[bool, bool, int]:
    """Return (encrypted, password still required, detected page count)."""
    try:
        from pypdf import PdfReader

        with path.open("rb") as handle:
            reader = PdfReader(handle, strict=False)
            if not reader.is_encrypted:
                return False, False, 0
            try:
                unlocked = bool(password and reader.decrypt(password))
            except Exception:
                unlocked = False
            return True, not unlocked, _reader_page_count(reader)
    except Exception:
        return False, False, 0


def _reader_page_count(reader) -> int:
    try:
        return len(reader.pages)
    except Exception:
        return 0


_MIN_NATIVE_PAGE_CHARS = 10


def _page_needs_ocr(page: PageText, pdf_type: str) -> bool:
    """A page needs OCR only when its native text layer is unusable."""
    if page is None:
        return False
    if len((page.text or "").strip()) >= _MIN_NATIVE_PAGE_CHARS:
        # Usable native text on this page — OCR would only degrade it.
        return False
    if pdf_type in {"scanned", "image_based", "mixed"}:
        return True
    return bool(page.needs_ocr)


def _apply_ocr_to_pages(extracted: ExtractedPdf, work: Path, secret: str | None) -> ExtractedPdf:
    """OCR only the pages that need it and merge results per page.

    Mixed searchable/scanned PDFs keep their precise text-layer coordinates on
    searchable pages and get OCR boxes only where the text layer is empty.
    Scanned-only documents still end up fully OCR'd, as before.
    """
    if extracted.pdf_type == "encrypted":
        return extracted
    pages_needing_ocr = [
        page.page for page in extracted.pages if _page_needs_ocr(page, extracted.pdf_type)
    ]
    if not pages_needing_ocr:
        return extracted

    from apps.engine.ocr import ocr_pdf_pages

    ocr = ocr_pdf_pages(work, pages_needing_ocr, password=secret)
    from apps.engine.outcomes import INCOMPLETE_PAGE_WARNING

    recovered = _successful_ocr_pages(ocr)
    missing = sorted(set(pages_needing_ocr) - recovered)
    if missing:
        sample = ", ".join(str(page) for page in missing[:12])
        suffix = " and more" if len(missing) > 12 else ""
        extracted.warnings.append(f"{INCOMPLETE_PAGE_WARNING} page(s) {sample}{suffix}.")
    return _merge_ocr_pages(extracted, ocr)


def _successful_ocr_pages(ocr: ExtractedPdf) -> set[int]:
    return {item.page for item in ocr.lines if item.text.strip()} | {
        item.page for item in ocr.words if item.text.strip()
    }


def _merge_ocr_pages(extracted: ExtractedPdf, ocr: ExtractedPdf) -> ExtractedPdf:
    ocr_pages = _successful_ocr_pages(ocr)
    if not ocr_pages:
        # An empty OCR pass must never blank out whatever native content the
        # document already had — keep the native extraction and note it.
        for warning in ocr.warnings or []:
            if warning not in extracted.warnings:
                extracted.warnings.append(warning)
        if ocr.warnings:
            extracted.warnings.append(
                "OCR could not read some pages; native text kept where present"
            )
        return extracted

    ocr_norm = _normalize_extracted(ocr)
    original_page_count = len(extracted.pages)
    extracted.pages = [page for page in extracted.pages if page.page not in ocr_pages]
    extracted.pages.extend(page for page in ocr_norm.pages if page.page in ocr_pages)
    extracted.lines = [line for line in extracted.lines if line.page not in ocr_pages]
    extracted.lines.extend(ocr_norm.lines)
    extracted.words = [word for word in extracted.words if word.page not in ocr_pages]
    extracted.words.extend(ocr_norm.words)
    # Keep native tables (they only exist where the text layer worked) and add
    # whatever the OCR pass found on its own pages.
    native_tables = [table for table in extracted.tables if table.page not in ocr_pages]
    extracted.tables = native_tables + [table for table in ocr_norm.tables if table.page in ocr_pages]
    for entries in (extracted.pages, extracted.lines, extracted.words, extracted.tables):
        entries.sort(key=lambda item: item.page)
    extracted.page_methods.update({
        page: method for page, method in ocr_norm.page_methods.items() if page in ocr_pages
    })
    for warning in ocr_norm.warnings or []:
        if warning not in extracted.warnings:
            extracted.warnings.append(warning)
    if ocr_pages:
        if ocr_pages >= set(range(1, original_page_count + 1)):
            extracted.pdf_type = "scanned"
        else:
            extracted.pdf_type = "mixed"
        extracted.engine = f"{extracted.engine}+ocr" if "+ocr" not in extracted.engine else extracted.engine
    return extracted


def _almost_no_lines(extracted: ExtractedPdf) -> bool:
    return sum(1 for line in extracted.lines if line.text.strip()) < 2


def _normalize_extracted(extracted: ExtractedPdf) -> ExtractedPdf:
    for line in extracted.lines:
        if line.page <= 0:
            line.page += 1
    for word in extracted.words:
        if word.page <= 0:
            word.page += 1
    for page in extracted.pages:
        if page.page <= 0:
            page.page += 1
    for table in extracted.tables:
        if table.page <= 0:
            table.page += 1
    return extracted


def _parse_markdown_tables(page: int, text: str) -> list[ExtractedTable]:
    tables: list[ExtractedTable] = []
    if not text or "|" not in text:
        return tables
    lines = text.splitlines()
    current_grid: list[list[str | None]] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2:
            inner = stripped[1:-1]
            cells = [c.strip() for c in inner.split("|")]
            if all(re.match(r"^:?-+:?$", c) for c in cells if c):
                continue
            row = [(c if c else None) for c in cells]
            current_grid.append(row)
        else:
            if len(current_grid) >= 2:
                tables.append(ExtractedTable(page=page, grid=current_grid, engine="pdf-inspector"))
            current_grid = []
    if len(current_grid) >= 2:
        tables.append(ExtractedTable(page=page, grid=current_grid, engine="pdf-inspector"))
    return tables


def _extract_with_pymupdf(path: Path, password: str | None = None) -> ExtractedPdf | None:
    try:
        import pymupdf
    except ImportError:
        return None
    try:
        doc = pymupdf.open(str(path))
    except Exception:
        return None

    pages: list[PageText] = []
    words: list[WordBox] = []
    tables: list[ExtractedTable] = []
    try:
        if doc.needs_pass and not (password and doc.authenticate(password)):
            return None
        checkpoint(len(doc))
        for index, page in enumerate(doc, start=1):
            checkpoint(index)
            text = page.get_text() or ""
            height = float(page.rect.height)
            width = float(page.rect.width)
            bbox_str = f"0.0,0.0,{width:.1f},{height:.1f}" if (width and height) else None
            pages.append(PageText(page=index, text=text, needs_ocr=len(text.strip()) < 10))
            try:
                raw_words = page.get_text("words") or []
            except Exception:
                raw_words = []
            for item in raw_words:
                token = str(item[4] or "").strip()
                if not token:
                    continue
                x0 = float(item[0])
                y0 = float(item[1])
                x1 = float(item[2])
                y1 = float(item[3])
                y = height - y1 if height else y0
                words.append(
                    WordBox(
                        page=index,
                        text=token,
                        x=x0,
                        y=y,
                        width=max(x1 - x0, 0.0),
                        height=max(y1 - y0, 0.0),
                    )
                )
            try:
                found_tabs = page.find_tables()
                for tab in found_tabs:
                    grid = tab.extract()
                    if grid and len(grid) >= 2:
                        cleaned_grid = [
                            [(str(cell).strip() if cell is not None and str(cell).strip() else None) for cell in row]
                            for row in grid
                        ]
                        if any(any(c for c in row if c) for row in cleaned_grid):
                            tables.append(ExtractedTable(page=index, grid=cleaned_grid, bbox=bbox_str, engine="pymupdf"))
            except Exception as exc:
                # A page whose tables fail to parse silently loses every row on
                # that page, so keep a trace before carrying on with the rest.
                _log.warning(
                    "pymupdf table extraction failed on page %s (%s)",
                    index,
                    type(exc).__name__,
                )
    finally:
        try:
            doc.close()
        except Exception:
            pass

    if not pages:
        return None
    lines = _lines_from_words(words)
    has_text = any((page.text or "").strip() for page in pages) or bool(words)
    return ExtractedPdf(
        pdf_type="text_based" if has_text else "image_based",
        page_count=len(pages),
        pages=pages,
        lines=lines,
        words=words,
        tables=tables,
        engine="pymupdf",
    )


def _extract_with_inspector(path: Path) -> ExtractedPdf | None:
    try:
        import pdf_inspector
    except ImportError:
        return None
    try:
        result = pdf_inspector.process_pdf(str(path))
        pages_md = pdf_inspector.extract_pages_markdown(str(path))
        items = pdf_inspector.extract_text_with_positions(str(path))
    except Exception:
        return None

    pages: list[PageText] = []
    tables: list[ExtractedTable] = []
    for page in pages_md.pages:
        page_no = int(page.page) + 1
        md_text = page.markdown or ""
        pages.append(
            PageText(
                page=page_no,
                text=md_text,
                needs_ocr=bool(page.needs_ocr),
            )
        )
        tables.extend(_parse_markdown_tables(page_no, md_text))
    if not pages and result.markdown:
        pages.append(PageText(page=1, text=result.markdown))
        tables.extend(_parse_markdown_tables(1, result.markdown))

    return ExtractedPdf(
        pdf_type=getattr(result, "pdf_type", "text_based") or "text_based",
        page_count=int(getattr(result, "page_count", len(pages)) or len(pages)),
        pages=pages,
        lines=_group_items(items),
        words=_words_from_items(items),
        tables=tables,
        engine="pdf-inspector",
    )


def _words_from_items(items) -> list[WordBox]:
    words: list[WordBox] = []
    if not items:
        return words
    for item in items:
        text = (getattr(item, "text", "") or "").strip()
        if not text:
            continue
        try:
            words.append(
                WordBox(
                    page=int(item.page),
                    text=text,
                    x=float(item.x),
                    y=float(item.y),
                    width=float(item.width),
                    height=float(item.height),
                )
            )
        except (TypeError, ValueError):
            continue
    return words


_PLUMBER_TABLE_SETTINGS = (
    {
        "vertical_strategy": "lines",
        "horizontal_strategy": "lines",
    },
    {
        "vertical_strategy": "text",
        "horizontal_strategy": "text",
        "snap_tolerance": 4,
        "join_tolerance": 4,
        "text_x_tolerance": 3,
        "text_y_tolerance": 3,
    },
)


def _extract_with_pdfplumber(path: Path, password: str | None = None) -> ExtractedPdf | None:
    try:
        import pdfplumber
    except ImportError:
        return None
    try:
        with pdfplumber.open(str(path), password=password or "") as pdf:
            pages: list[PageText] = []
            words: list[WordBox] = []
            tables: list[ExtractedTable] = []
            checkpoint(len(pdf.pages))
            for index, page in enumerate(pdf.pages, start=1):
                checkpoint(index)
                try:
                    text = page.extract_text() or ""
                except Exception:
                    text = ""
                pages.append(PageText(page=index, text=text))
                height = float(page.height or 0)
                width = float(page.width or 0)
                bbox_str = f"0.0,0.0,{width:.1f},{height:.1f}" if (width and height) else None
                try:
                    raw_words = page.extract_words() or []
                except Exception:
                    raw_words = []
                for raw in raw_words:
                    token = (raw.get("text") or "").strip()
                    if not token:
                        continue
                    x0 = float(raw.get("x0") or 0)
                    x1 = float(raw.get("x1") or x0)
                    top = float(raw.get("top") or 0)
                    bottom = float(raw.get("bottom") or top)
                    word_height = max(bottom - top, 0.0)
                    y = height - bottom if height else top
                    words.append(
                        WordBox(
                            page=index,
                            text=token,
                            x=x0,
                            y=y,
                            width=max(x1 - x0, 0.0),
                            height=word_height,
                        )
                    )
                found_page_tables = []
                for settings in _PLUMBER_TABLE_SETTINGS:
                    try:
                        raw_t = page.extract_tables(table_settings=settings) or []
                    except Exception:
                        raw_t = []
                    usable = [t for t in raw_t if t and len(t) >= 2]
                    if usable:
                        found_page_tables = usable
                        break
                if not found_page_tables:
                    try:
                        raw_t = page.extract_tables() or []
                        usable = [t for t in raw_t if t and len(t) >= 2]
                        if usable:
                            found_page_tables = usable
                    except Exception as exc:
                        _log.warning(
                            "pdfplumber table extraction failed on page %s (%s)",
                            index,
                            type(exc).__name__,
                        )
                for t in found_page_tables:
                    cleaned_grid = [
                        [(str(cell).strip() if cell is not None and str(cell).strip() else None) for cell in row]
                        for row in t
                    ]
                    if any(any(c for c in row if c) for row in cleaned_grid):
                        tables.append(ExtractedTable(page=index, grid=cleaned_grid, bbox=bbox_str, engine="pdfplumber"))
    except Exception:
        return None
    if not pages:
        return None
    lines = _lines_from_words(words)
    has_text = any((page.text or "").strip() for page in pages) or bool(words)
    return ExtractedPdf(
        pdf_type="text_based" if has_text else "image_based",
        page_count=len(pages),
        pages=pages,
        lines=lines,
        words=words,
        tables=tables,
        engine="pdfplumber",
    )


def _lines_from_words(words: list[WordBox]) -> list[LineBox]:
    if not words:
        return []
    by_page: dict[int, list[WordBox]] = {}
    for word in words:
        by_page.setdefault(word.page, []).append(word)
    lines: list[LineBox] = []
    for page, page_words in by_page.items():
        ordered = sorted(page_words, key=lambda item: (-(item.y + item.height / 2.0), item.x))
        bands: list[list[WordBox]] = []
        for word in ordered:
            placed = False
            for band in bands:
                if abs(word.y - band[0].y) <= max(3.0, max(word.height, band[0].height) * 0.5):
                    band.append(word)
                    placed = True
                    break
            if not placed:
                bands.append([word])
        for band in bands:
            band.sort(key=lambda item: item.x)
            text = " ".join(item.text for item in band if item.text.strip())
            xs = [item.x for item in band]
            ys = [item.y for item in band]
            rights = [item.x + item.width for item in band]
            tops = [item.y + item.height for item in band]
            lines.append(
                LineBox(
                    page=page,
                    text=text,
                    x=min(xs),
                    y=min(ys),
                    width=max(rights) - min(xs),
                    height=max(tops) - min(ys),
                )
            )
    return lines


def _group_items(items) -> list[LineBox]:
    if not items:
        return []
    by_page: dict[int, list] = {}
    for item in items:
        text = (item.text or "").strip()
        if not text:
            continue
        by_page.setdefault(int(item.page), []).append(item)

    lines: list[LineBox] = []
    for page, page_items in by_page.items():
        page_items.sort(key=lambda item: (-float(item.y), float(item.x)))
        bands: list[list] = []
        for item in page_items:
            placed = False
            for band in bands:
                if abs(float(item.y) - float(band[0].y)) <= max(3.0, float(item.font_size) * 0.45):
                    band.append(item)
                    placed = True
                    break
            if not placed:
                bands.append([item])
        for band in bands:
            band.sort(key=lambda item: float(item.x))
            text = " ".join((item.text or "").strip() for item in band if (item.text or "").strip())
            xs = [float(item.x) for item in band]
            ys = [float(item.y) for item in band]
            rights = [float(item.x) + float(item.width) for item in band]
            tops = [float(item.y) + float(item.height) for item in band]
            lines.append(
                LineBox(
                    page=page,
                    text=text,
                    x=min(xs),
                    y=min(ys),
                    width=max(rights) - min(xs),
                    height=max(tops) - min(ys),
                )
            )
    return lines


def _extract_with_pypdf(path: Path, password: str | None = None) -> ExtractedPdf:
    try:
        from pypdf import PdfReader
    except ImportError:
        return ExtractedPdf(pdf_type="unknown", page_count=0, engine="none")
    try:
        reader = PdfReader(str(path), strict=False)
    except Exception:
        return ExtractedPdf(pdf_type="unknown", page_count=0, engine="none")
    if reader.is_encrypted:
        try:
            unlocked = bool(password and reader.decrypt(password))
        except Exception:
            unlocked = False
        if not unlocked:
            return ExtractedPdf(pdf_type="encrypted", page_count=_reader_page_count(reader), engine="pypdf")
    pages: list[PageText] = []
    lines: list[LineBox] = []
    checkpoint(len(reader.pages))
    for index, page in enumerate(reader.pages, start=1):
        checkpoint(index)
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append(PageText(page=index, text=text))
        for row in text.splitlines():
            if row.strip():
                lines.append(LineBox(page=index, text=row.strip(), x=0, y=0, width=0, height=0))
    has_text = any((page.text or "").strip() for page in pages)
    words = [
        WordBox(page=line.page, text=line.text, x=line.x, y=line.y, width=line.width, height=line.height)
        for line in lines
    ]
    return ExtractedPdf(
        pdf_type="text_based" if has_text else "image_based",
        page_count=len(reader.pages),
        pages=pages,
        lines=lines,
        words=words,
        engine="pypdf",
    )
