from __future__ import annotations

import copy
import re
from decimal import Decimal
from pathlib import Path
from typing import Callable

from apps.engine.currency import detect_currency
from apps.engine.evidence import (
    attach_extraction_evidence as attach_row_evidence,
    confidence_for_bbox,
)
from apps.engine.pack.formatting import plural
from apps.engine.parsers.bank.docling_tables import rows_from_docling
from apps.engine.parsers.bank.layout import _debit_credit, rows_from_words
from apps.engine.parsers.bank.money import (
    amounts_in,
    date_match,
    decimal_convention,
    detect_decimal_separator,
    is_plausible_iso_date,
    normalize_date,
    parse_amount,
    parse_amount_with_evidence,
    remove_first_date,
    strip_amount_tokens,
    strip_drcr_marker,
)
from apps.engine.parsers.bank.patterns import (
    ACCOUNT_RE,
    CLOSING_RE,
    IFSC_RE,
    NO_TRANSACTIONS_RE,
    OPENING_RE,
    clean_text,
    is_amount_line,
    is_boilerplate,
    is_continuation,
    looks_like_txn,
)
from apps.engine.parsers.bank.plumber import rows_from_pdfplumber
from apps.engine.parsers.bank.profiles import BankProfile, detect_profile
from apps.engine.parsers.bank.tables import TableSession, rows_from_markdown
from apps.engine.pdf_extract import ExtractedPdf, LineBox, WordBox, extract_pdf

# Safeguards.  These are deliberately far above ordinary statements but keep
# a corrupt or hostile input from exhausting memory or producing a workbook
# that Excel cannot open.  Excel's hard worksheet limit is 1,048,576 rows.
MAX_BANK_PDF_PAGES = 500
MAX_BANK_TRANSACTIONS = 1_048_575
MAX_BANK_IMAGE_PIXELS = 80_000_000
MAX_BANK_SOURCE_BYTES = 100 * 1024 * 1024


CARD_STATEMENT_RE = re.compile(r"credit\s*card", re.I)
CARD_SUMMARY_RE = re.compile(
    r"amount\s*due|card\s*(?:no|number)|statement\s*period|card\s*statement", re.I
)


LEDGER_HEADER_RE = re.compile(
    r"withdrawal|deposit\s+balance|narration|particulars\s+debit|transaction details|"
    r"debit\s+credit\s+balance",
    re.I,
)

DEPOSIT_ADVICE_RE = re.compile(
    r"fixed\s*deposit|term\s*deposit|recurring\s*deposit|deposit\s*(?:advice|receipt)", re.I
)


def deposit_advice_facts(text: str) -> dict:
    """The numbers on a fixed/recurring-deposit advice, as printed.

    An advice carries a principal, a rate and a maturity, and no transactions at
    all. Returning them lets the app say what the document is instead of
    "unknown", and stops a caller waiting for rows that will never exist.
    """

    if not DEPOSIT_ADVICE_RE.search(text or ""):
        return {}
    facts: dict[str, str] = {}

    def grab(pattern: str, key: str) -> None:
        match = re.search(pattern, text, re.I)
        if match:
            value = clean_text(match.group(1))
            if value:
                facts[key] = value

    grab(r"principal\s*(?:amount)?\s*[:\-]?\s*([\d,.]+)", "principal")
    grab(r"(?:rate\s*of\s*interest|interest\s*rate|roi)\s*[:\-]?\s*([\d.]+\s*%?)", "rate")
    grab(
        r"maturity\s*date\s*[:\-]?\s*(\d{1,2}[-/. ]\d{1,2}[-/. ]\d{2,4}|\d{1,2}[-/. ]?[A-Za-z]{3,9}[-/. ]?\d{2,4})",
        "maturity_date",
    )
    grab(r"maturity\s*(?:amount|value)\s*[:\-]?\s*([\d,.]+)", "maturity_amount")
    return facts


def _card_last4(header: str) -> str | None:
    # Persist just the suffix, never the number. Do not guess from headers
    # that do not explicitly label the card number.
    match = re.search(
        r"\bcard\s*(?:no\.?|number)\s*[:\-]?\s*((?:[x*•0-9][ -]*){4,22})",
        header, re.I,
    )
    if not match:
        return None
    raw = re.sub(r"[ -]", "", match.group(1))
    return raw[-4:] if re.fullmatch(r"[xX*•0-9]{0,15}\d{4}", raw) else None


def looks_like_card_statement(header: str) -> bool:
    """A card statement is a ledger with no running balance and two amount columns.

    Decided from the document itself: it says "credit card" somewhere in the
    letterhead, and carries one of the phrases only a card statement prints
    ("total amount due", a card number, the statement period).
    """

    text = header or ""
    return bool(CARD_STATEMENT_RE.search(text)) and bool(CARD_SUMMARY_RE.search(text))


def parse_bank_pdf(
    path: Path,
    filename: str | None = None,
    extracted: ExtractedPdf | None = None,
) -> dict:
    """Backward-compatible alias for the bank statement parser."""
    return parse_bank_statement(path, filename, extracted=extracted)


def parse_bank_statement(
    path: Path,
    filename: str | None = None,
    *,
    extracted: ExtractedPdf | None = None,
) -> dict:
    path = Path(path)
    name = filename or path.name
    from apps.engine.classifier import is_raster_path, sniff_file_kind

    if extracted is None and path.suffix.lower() in {".csv", ".xlsx"}:
        if sniff_file_kind(path) in {"text", "unknown", "zip"}:
            from apps.engine.parsers.bank.statement_table import parse_bank_table

            parsed = parse_bank_table(path, name, MAX_BANK_TRANSACTIONS)
            attach_currency(parsed["rows"], parsed["currency"])
            return parsed

    is_image = is_raster_path(path)

    if extracted is None:
        extracted = _extract_source(path, is_image)
    _guard_extracted(extracted)

    header = "\n".join(page.text for page in extracted.pages[:2])
    profile = detect_profile(header, name)
    account = _search(header, ACCOUNT_RE)
    ifsc = _search(header.upper(), IFSC_RE)
    currency_text = "\n".join(page.text or "" for page in extracted.pages[:3])
    decision = detect_currency(
        currency_text,
        metadata={
            "filename": name,
            "profile_key": profile.key,
            "profile_label": profile.label,
            "ifsc": ifsc,
            "account_number": account,
        },
    )
    period_ym = _detect_period_ym(header)
    card_statement = looks_like_card_statement(header)

    document_text = "\n".join(page.text or "" for page in extracted.pages)
    advice = deposit_advice_facts(document_text)
    if advice and not LEDGER_HEADER_RE.search(document_text):
        # A deposit advice is a certificate, not a statement: no transactions
        # exist to extract, so it is answered from its own facts instead of
        # being reported as a bank statement with no rows.
        described = [
            f"{label} {advice[key]}"
            for key, label in (
                ("principal", "principal"),
                ("rate", "rate"),
                ("maturity_date", "matures"),
                ("maturity_amount", "maturity value"),
            )
            if advice.get(key)
        ]
        result = _empty_bank_result(extracted, profile, name, is_image, "advice")
        result.update(
            {
                "valid_empty": True,
                "document_type": "fd_advice",
                "account_number": account,
                "ifsc": ifsc,
                "reason": "a deposit advice, not a transaction statement",
                "warnings": list(getattr(extracted, "warnings", None) or [])
                + ["deposit_advice: " + ", ".join(described)],
            }
        )
        return result

    # A printed row whose amount does not explain its own balance gets one
    # targeted re-read of that row's strip, from the same prepared image the
    # words came from.  Only image statements have a page to re-read.
    row_reread: Callable[[str | None], list[tuple[str, float, float]]] | None = None
    if is_image and extracted.engine and extracted.engine.split("+")[0] in {"rapidocr", "tesseract"}:
        from apps.engine.ocr import reread_row_amounts

        source_path = path

        def row_reread(bbox: str | None) -> list[tuple[str, float, float]]:
            if not bbox:
                return []
            return reread_row_amounts(source_path, bbox)

    separator = detect_decimal_separator(currency_text)
    with decimal_convention(separator):
        opening = _balance_near(extracted, OPENING_RE, pick="first")
        closing = _balance_near(extracted, CLOSING_RE)
        line_rows, line_candidates = _rows_from_lines(
            extracted.lines,
            profile,
            name,
            period_ym,
            getattr(extracted, "words", []),
        )
        word_rows, word_candidates = _rows_from_extracted_words(extracted, profile, name)
        table_rows, table_skipped = _rows_from_extracted_tables(
            getattr(extracted, "tables", []), profile, name
        )
        plumber_rows: list[dict] = []
        plumber_skipped = list(table_skipped)
        # The extractor's own tables (already computed — free to re-read) are
        # the "pdfplumber" table strategy here; the dedicated re-pass below is
        # the expensive second opinion.
        finished_table_rows, table_newest_first = _read_rows_in_supported_order(
            table_rows, opening, account, ifsc, profile, closing=closing
        )

        markdown_rows = rows_from_markdown(
            "\n".join(page.text or "" for page in extracted.pages),
            profile,
            name,
        )

        docling_rows: list[dict] = []
        if (
            not is_image
            and extracted.pdf_type in {"scanned", "image_based", "mixed"}
            and not (line_rows or word_rows or markdown_rows or table_rows)
            and len(extracted.lines) < 5
            and len(extracted.words or []) < 10
        ):
            # Avoid an expensive Docling pass when OCR/line extraction already
            # found transaction rows.
            docling_rows = rows_from_docling(path, profile, name)

        finished_lines, lines_newest_first = _read_rows_in_supported_order(
            line_rows, opening, account, ifsc, profile, closing=closing, reread=row_reread
        )
        finished_words, words_newest_first = _read_rows_in_supported_order(
            word_rows, opening, account, ifsc, profile, closing=closing, reread=row_reread
        )
        finished_markdown, markdown_newest_first = _read_rows_in_supported_order(
            markdown_rows, opening, account, ifsc, profile, closing=closing, reread=row_reread
        )
        finished_docling, docling_newest_first = _read_rows_in_supported_order(
            docling_rows, opening, account, ifsc, profile, closing=closing, reread=row_reread
        )
        rows, candidate_count, strategy = _choose_rows(
            opening,
            closing,
            ("docling", finished_docling, len(docling_rows)),
            ("pdfplumber", finished_table_rows, len(table_rows)),
            ("markdown", finished_markdown, len(markdown_rows)),
            ("columns", finished_words, word_candidates),
            ("lines", finished_lines, line_candidates),
        )
        newest_first = {
            "docling": docling_newest_first,
            "pdfplumber": table_newest_first,
            "markdown": markdown_newest_first,
            "columns": words_newest_first,
            "lines": lines_newest_first,
        }[strategy]
        # The dedicated pdfplumber re-pass re-parses the whole document (the
        # most expensive strategy after Docling).  Run it only when the
        # already-computed strategies did not produce a balance-verified
        # ledger; a verified line/column ledger needs no second opinion, and
        # the extractor's own tables were already ranked above.
        if (
            not rows
            or (
                _quality(rows, opening, closing)[0] < 3
                and not is_image
                and extracted.pdf_type not in {"scanned", "image_based", "encrypted"}
            )
        ):
            plumber_rows = rows_from_pdfplumber(
                path, profile, name, skipped_out=plumber_skipped
            )
            finished_plumber, plumber_newest_first = _read_rows_in_supported_order(
                plumber_rows, opening, account, ifsc, profile, closing=closing
            )
            rows, candidate_count, strategy = _choose_rows(
                opening,
                closing,
                ("pdfplumber", finished_plumber, len(plumber_rows)),
                ("markdown", finished_markdown, len(markdown_rows)),
                ("columns", finished_words, word_candidates),
                ("lines", finished_lines, line_candidates),
            )
            newest_first = {
                "pdfplumber": plumber_newest_first,
                "markdown": markdown_newest_first,
                "columns": words_newest_first,
                "lines": lines_newest_first,
            }[strategy]

    if card_statement and len(finished_words) >= 2:
        # A card statement has no running balance, so the balance-based
        # ranking has nothing to prefer; the column rows are the only ones
        # that know which side of Dr/Cr a number was printed on.
        rows, candidate_count, strategy = finished_words, len(word_rows), "columns"

    if len(rows) > MAX_BANK_TRANSACTIONS:
        raise ValueError(
            f"This statement produced {len(rows):,} transaction rows. "
            f"Excel supports at most {MAX_BANK_TRANSACTIONS:,} data rows per sheet. "
            "Split the statement into smaller date ranges and re-import it."
        )

    # An empty-but-valid statement ("No transactions were posted in this
    # period") is not a parse failure.  It used to fall through to the
    # no-statement-context branch below, which read `warnings` before it was
    # assigned and raised UnboundLocalError.
    warnings = list(getattr(extracted, "warnings", None) or [])
    if not rows and not is_image and extracted.pdf_type != "encrypted":
        statement_text = "\n".join(page.text or "" for page in extracted.pages)
        said_empty = bool(NO_TRANSACTIONS_RE.search(statement_text))
        empty = _empty_bank_result(extracted, profile, name, is_image, strategy)
        empty.update(
            {
                "opening_balance": _dec(opening),
                "stated_closing": _dec(closing),
                "account_number": account,
                "ifsc": ifsc,
                "candidate_count": candidate_count,
                "dropped_count": 0,
                "skipped_rows": plumber_skipped[:50],
                "rejected_rows": [],
            }
        )
        if said_empty:
            # Positive printed evidence: the statement itself says it is empty.
            empty["valid_empty"] = True
            empty["reason"] = "the statement says no transactions were posted in this period"
            empty["warnings"] = warnings + ["no_transactions"]
        else:
            # Nothing printed and nothing extracted: a human should look.
            empty["reason"] = "recognised as bank but no transaction rows could be read"
            empty["warnings"] = warnings + ["no_transaction_rows"]
        return empty

    # A mislabelled document (an invoice forced to "bank") used to have its
    # header totals accepted as a transaction and reported as processed.
    # Without printed statement context — no opening and no closing balance —
    # a handful of candidates is not a verified ledger: refuse it honestly.
    if (
        len(rows) <= 2
        and opening is None
        and closing is None
        and not is_image
        and not card_statement
    ):
        for row in rows:
            flags = list(row.get("flags") or [])
            flags.append("no_statement_context")
            row["flags"] = flags
            row["validation_flags"] = flags
        return {
            **_empty_bank_result(extracted, profile, name, is_image, strategy),
            "candidate_count": candidate_count,
            "dropped_count": max(candidate_count - len(rows), 0),
            "skipped_rows": plumber_skipped[:50],
            "rejected_rows": rows,
            "reason": (
                "recognised as bank but no statement context (no opening or "
                "closing balance) to verify the extracted rows"
            ),
            "warnings": warnings + ["no_statement_context"],
        }

    attach_currency(rows, decision)
    _stamp_extraction_evidence(rows, extracted)
    duplicate_count = _flag_duplicate_source_rows(rows)
    inferred_count = sum(
        1 for row in rows if "inferred_from_balance" in (row.get("flags") or [])
    )
    error = None
    if is_image and extracted.engine == "none" and not rows:
        error = (
            "No local OCR engine could read this image. Install the bundled "
            "Tesseract or enable RapidOCR, then re-import the image."
        )
    repair_count = sum(
        1 for row in rows if "ocr_digit_repair" in (row.get("flags") or [])
    )
    if repair_count:
        warnings.append(
            f"ocr_digit_repair: {plural(repair_count, 'amount')} needed OCR digit "
            "repairs; check them"
        )
    if card_statement:
        warnings.append(
            "credit_card_statement: a card statement prints no running balance, so "
            "each amount's side comes from the Dr/Cr column it was printed in"
        )
    if plumber_skipped and strategy == "pdfplumber":
        # Only say rows were skipped when the table reader is the one we used.
        # Every statement has the same transactions read twice — once as lines,
        # once as table rows — and the table copy is "skipped" the moment the
        # line copy wins. Reporting that as a warning made a clean statement
        # look like it had lost rows.
        warnings.append(
            f"table_rows_skipped: {plural(len(plumber_skipped), 'incomplete or repeated table row')} "
            "recorded but not treated as transactions"
        )
    if newest_first:
        warnings.append(NEWEST_FIRST_WARNING)

    return {
        "profile": profile.key,
        "profile_label": profile.label,
        "document_type": "credit_card" if card_statement else "",
        "card_last4": _card_last4(header) if card_statement else None,
        "engine": extracted.engine,
        "pdf_type": extracted.pdf_type,
        "input_type": "image" if is_image else "pdf",
        "parse_strategy": strategy,
        "page_count": extracted.page_count,
        "page_methods": dict(getattr(extracted, "page_methods", None) or {}),
        "opening_balance": _dec(opening),
        "stated_closing": _dec(closing),
        "account_number": account,
        "ifsc": ifsc,
        "candidate_count": candidate_count,
        "dropped_count": max(candidate_count - len(rows), 0),
        "inferred_count": inferred_count,
        "duplicate_count": duplicate_count,
        "statement_order": "newest_first" if newest_first else "oldest_first",
        "skipped_rows": plumber_skipped[:50],
        "rows": rows,
        "currency": decision,
        "error": error,
        "warnings": warnings,
    }


def _empty_bank_result(
    extracted: ExtractedPdf,
    profile: BankProfile,
    name: str,
    is_image: bool,
    strategy: str,
) -> dict:
    return {
        "profile": profile.key,
        "profile_label": profile.label,
        "engine": extracted.engine,
        "pdf_type": extracted.pdf_type,
        "input_type": "image" if is_image else "pdf",
        "parse_strategy": strategy,
        "page_count": extracted.page_count,
        "page_methods": dict(getattr(extracted, "page_methods", None) or {}),
        "opening_balance": None,
        "stated_closing": None,
        "account_number": None,
        "ifsc": None,
        "inferred_count": 0,
        "duplicate_count": 0,
        "statement_order": "oldest_first",
        "rows": [],
        "currency": detect_currency(
            "\n".join(page.text or "" for page in extracted.pages[:3]),
            metadata={"filename": name, "profile_key": profile.key},
        ),
        "error": None,
        "warnings": [],
    }


def _extract_source(path: Path, is_image: bool) -> ExtractedPdf:
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    if size > MAX_BANK_SOURCE_BYTES:
        raise ValueError(
            f"This file is {size / (1024 * 1024):.1f} MB. "
            "Bank statements larger than 100 MB are not imported; split the PDF "
            "or export a smaller date range."
        )
    if is_image:
        _guard_image(path)
        from apps.engine.ocr import extract_image

        return extract_image(path)
    from apps.engine.parsers.office import extract_office, is_office_path

    if is_office_path(path):
        extracted = extract_office(path)
        _guard_extracted(extracted)
        return extracted
    _guard_pdf_pages(path)
    return extract_pdf(path)


def _guard_pdf_pages(path: Path) -> None:
    try:
        from pypdf import PdfReader
    except ImportError:
        return
    try:
        reader = PdfReader(str(path), strict=False)
        page_count = len(reader.pages)
    except Exception:
        return
    if page_count > MAX_BANK_PDF_PAGES:
        raise ValueError(
            f"This PDF has {page_count:,} pages. The safe bank-statement limit "
            f"is {MAX_BANK_PDF_PAGES:,} pages; split the PDF and re-import it."
        )


def _guard_image(path: Path) -> None:
    try:
        from PIL import Image

        with Image.open(path) as image:
            width, height = image.size
    except Exception:
        return
    pixels = int(width) * int(height)
    if pixels > MAX_BANK_IMAGE_PIXELS:
        raise ValueError(
            f"This image is {width:,} x {height:,} pixels, above the safe "
            f"limit of {MAX_BANK_IMAGE_PIXELS:,} pixels. Resize it and re-import."
        )


def _guard_extracted(extracted: ExtractedPdf) -> None:
    if extracted.page_count > MAX_BANK_PDF_PAGES:
        raise ValueError(
            f"This document has {extracted.page_count:,} pages. The safe "
            f"bank-statement limit is {MAX_BANK_PDF_PAGES:,} pages; split it "
            "and re-import."
        )


def _rows_from_extracted_tables(
    tables: list, profile: BankProfile, filename: str
) -> tuple[list[dict], list[dict]]:
    """Parse extractor tables in document order with cross-page state.

    Narration that wraps from one page's table onto the next stays attached to
    its transaction instead of being split and dropped at the page boundary.
    """
    session = TableSession(profile, filename)
    for table in tables:
        grid = getattr(table, "grid", None)
        if grid and len(grid) >= 2:
            session.feed(grid, getattr(table, "page", 1), getattr(table, "bbox", None))
    return session.finish()


def _rows_from_extracted_words(
    extracted: ExtractedPdf, profile: BankProfile, filename: str
) -> tuple[list[dict], int]:
    words = list(extracted.words or [])
    rows = rows_from_words(words, profile, filename)
    return rows, len(rows)


MONTHS_PAT = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)"
DAY_MON_RE = re.compile(rf"\b(\d{{1,2}})\s*({MONTHS_PAT})\b", re.I)
SERIAL_DAY_RE = re.compile(r"^\s*(?:\d{1,3}|[a-zA-Z]{1,2})\s+(\d{1,2})\b")


def _detect_period_ym(header: str) -> str | None:
    match = re.search(
        r"(\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4})\s*(?:-|to)\s*(\d{1,2}\s+[A-Za-z]{3,9}\.?\s+\d{4})",
        header,
        re.I,
    )
    if match:
        norm = normalize_date(match.group(1))
        if norm:
            return norm[:7]
    match_slash = re.search(
        r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4})\s*(?:-|to)\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4})",
        header,
    )
    if match_slash:
        norm = normalize_date(match_slash.group(1))
        if norm:
            return norm[:7]
    return None


def _is_txn_start(text: str) -> bool:
    if is_boilerplate(text):
        return False
    if date_match(text):
        return True
    if DAY_MON_RE.search(text):
        return True
    if SERIAL_DAY_RE.search(text) and amounts_in(text):
        return True
    return False


def _extract_line_date(
    text: str, default_ym: str | None, last_date: str | None
) -> tuple[str | None, str]:
    m = date_match(text)
    if m:
        d = normalize_date(m.group(1))
        if d and is_plausible_iso_date(d):
            return d, remove_first_date(text)
    m = DAY_MON_RE.search(text)
    if m:
        day = int(m.group(1))
        mon = m.group(2).capitalize()
        year = default_ym.split("-")[0] if default_ym else "2026"
        d = normalize_date(f"{day:02d} {mon} {year}")
        if d and is_plausible_iso_date(d):
            return d, DAY_MON_RE.sub("", text, count=1)
    m = SERIAL_DAY_RE.search(text)
    if m and default_ym:
        day = int(m.group(1))
        if 1 <= day <= 31:
            d = f"{default_ym}-{day:02d}"
            return d, SERIAL_DAY_RE.sub("", text, count=1)
    if last_date and amounts_in(text):
        return last_date, text
    return None, text


def _rows_from_lines(
    lines: list[LineBox],
    profile: BankProfile,
    filename: str,
    default_ym: str | None = None,
    words: list[WordBox] | None = None,
) -> tuple[list[dict], int]:
    rows: list[dict] = []
    candidate_count = 0
    last_date = f"{default_ym}-01" if default_ym else None
    words_by_page: dict[int, list[WordBox]] = {}
    if words:
        for w in words:
            words_by_page.setdefault(w.page, []).append(w)

    index = 0
    while index < len(lines):
        line = lines[index]
        text = clean_text(line.text)
        if not _is_txn_start(text):
            if rows and is_continuation(text) and not amounts_in(text) and not SERIAL_DAY_RE.search(text):
                extra = text.strip()
                if extra:
                    rows[-1]["description"] = f"{rows[-1]['description']} {extra}".strip()
                    rows[-1]["raw_text"] = f"{rows[-1]['raw_text']} | {extra}"
            index += 1
            continue

        block, index = _expand_txn_lines(lines, index)
        merged = _merge_line_boxes(block)
        merged_text = clean_text(merged.text)

        # Prefer the layout-led row when the printed line is complete.  The
        # word-position path below is for scanned/column-only statements whose
        # line text does not carry a full date and all three money columns.
        layout_row = _line_to_row(merged, profile, filename)
        if layout_row is not None:
            candidate_count += 1
            last_date = layout_row["date"]
            rows.append(layout_row)
            continue

        date, desc = _extract_line_date(merged_text, default_ym, last_date)
        amts = amounts_in(merged_text)
        if not date or not amts:
            continue

        candidate_count += 1
        last_date = date

        # Map amounts with word boxes if available
        p_words = [
            w for w in words_by_page.get(line.page, [])
            if abs(w.y - line.y) < 8
        ]
        debit, credit, balance = None, None, None
        repairs: list[str] = []
        if p_words:
            # The absolute debit/credit/balance x-bands below were derived from
            # A4-portrait PDF-point layouts.  Image statements use *pixel*
            # coordinates, where those bands are meaningless and corrupt the
            # assignment — gate them to PDF-point scale pages and let the
            # amounts heuristic handle everything else.
            page_max_x = max((w.x + w.width for w in p_words), default=0.0)
            use_absolute_bands = 0 < page_max_x <= 650.0
            for w in sorted(p_words, key=lambda item: item.x):
                w_text = w.text.replace(",", ".") if re.fullmatch(r"\d{1,4},\d{2}", w.text) else w.text
                evidence = parse_amount_with_evidence(w_text)
                v = evidence.value
                if v is not None:
                    if evidence.repaired:
                        repairs.append(evidence.raw)
                    if use_absolute_bands and 340 <= w.x < 415 and debit is None and balance is None:
                        debit = v
                    elif use_absolute_bands and 415 <= w.x < 488 and credit is None and balance is None:
                        credit = v
                    elif use_absolute_bands and w.x >= 488 and balance is None:
                        balance = v

        if debit is None and credit is None and balance is None:
            balance = amts[-1] if len(amts) >= 2 else None
            d_amt, c_amt = _debit_credit(amts, merged_text, profile)
            debit = d_amt
            credit = c_amt
        # A zero debit/credit is never meaningful in a statement row: treat it
        # as no value (the word-position strategy already does this).
        if debit == 0:
            debit = None
        if credit == 0:
            credit = None

        for amount in amts[-3:]:
            desc = desc.replace(f"{amount:,}", "").replace(str(amount), "")
        desc = re.sub(r"\s{2,}", " ", desc).strip(" -|")

        cheque = None
        chq = re.search(r"\b(?:chq|cheque|ref)[^\d]{0,6}(\d{4,})\b", merged_text, re.I)
        if chq:
            cheque = chq.group(1)

        bbox = None
        if merged.width or merged.height:
            bbox = f"{merged.x:.1f},{merged.y:.1f},{merged.width:.1f},{merged.height:.1f}"

        flags: list[str] = []
        if repairs:
            flags.append("ocr_digit_repair")
        row = {
            "date": date,
            "description": desc or merged_text,
            "cheque_ref": cheque,
            "debit": _dec(debit),
            "credit": _dec(credit),
            "balance": _dec(balance),
            "source_page": merged.page,
            "source_bbox": bbox,
            "source": f"{filename}#p{merged.page}" + (f"@{bbox}" if bbox else ""),
            "raw_text": merged_text,
            "flags": flags,
        }
        row = attach_row_evidence(
            row, words=words_by_page.get(line.page, []), page=line.page, bbox=bbox
        )
        rows.append(row)

    return rows, candidate_count


def _expand_txn_lines(lines: list[LineBox], start: int) -> tuple[list[LineBox], int]:
    block = [lines[start]]
    cursor = start + 1
    while cursor < len(lines) and cursor - start < 8:
        nxt = clean_text(lines[cursor].text)
        if not nxt:
            cursor += 1
            continue
        if _is_txn_start(nxt) or is_boilerplate(nxt):
            break
        combined = clean_text(" ".join(item.text for item in block))
        if looks_like_txn(combined) and is_amount_line(nxt):
            break
        if looks_like_txn(combined) and not amounts_in(nxt) and not is_continuation(nxt):
            break
        if looks_like_txn(combined) and is_continuation(nxt):
            block.append(lines[cursor])
            cursor += 1
            continue
        if not looks_like_txn(combined):
            block.append(lines[cursor])
            cursor += 1
            continue
        break
    return block, cursor


def _merge_line_boxes(lines: list[LineBox]) -> LineBox:
    first = lines[0]
    text = clean_text(" ".join(line.text for line in lines))
    xs = [line.x for line in lines]
    ys = [line.y for line in lines]
    rights = [line.x + line.width for line in lines]
    tops = [line.y + line.height for line in lines]
    return LineBox(
        page=first.page,
        text=text,
        x=min(xs),
        y=min(ys),
        width=max(rights) - min(xs),
        height=max(tops) - min(ys),
    )


NEWEST_FIRST_WARNING = (
    "statement_newest_first: the statement prints its transactions newest first; "
    "the register lists them oldest first"
)


def _read_rows_in_supported_order(
    raw_rows: list[dict],
    opening: Decimal | None,
    account: str | None,
    ifsc: str | None,
    profile: BankProfile,
    *,
    closing: Decimal | None = None,
    reread: Callable[[str | None], list[tuple[str, float, float]]] | None = None,
) -> tuple[list[dict], bool]:
    """Finish the rows in the order the printed balances support.

    Returns ``(rows, newest_first)``.  The register is always written oldest
    first, but not every statement prints it that way: some bank portals put
    the newest transaction at the top.  Read down from the opening balance,
    such a page ties nothing - its top row carries the *closing* balance -
    so the repair in :func:`_finish_in_order` invents a row in front of
    nearly every real one and turns credits into debits.  When the dates on
    the page do not rule it out, the rows are also finished back to front,
    and whichever reading the printed balances support better is kept.
    """
    forward = _finish_in_order(raw_rows, opening, account, ifsc, profile, reread=reread)
    if len(raw_rows) < 2 or _reads_cleanly(forward, closing):
        return forward, False
    if not _may_be_newest_first(raw_rows):
        return forward, False
    backward = _finish_in_order(
        list(reversed(raw_rows)), opening, account, ifsc, profile, reread=reread
    )
    if _reading_quality(backward, opening, closing) > _reading_quality(forward, opening, closing):
        return backward, True
    return forward, False


_REPAIR_FLAGS = frozenset({"inferred_from_balance", "running_balance_break", "balance_mismatch"})


def _reads_cleanly(rows: list[dict], closing: Decimal | None) -> bool:
    """True when nothing needed repairing and the last row lands on the closing balance."""
    for row in rows:
        if _REPAIR_FLAGS & set(row.get("flags") or row.get("validation_flags") or []):
            return False
    if closing is None or not rows:
        return True
    last = rows[-1].get("balance")
    return last is not None and (Decimal(str(last)) - closing).copy_abs() <= Decimal("1.00")


def _may_be_newest_first(raw_rows: list[dict]) -> bool:
    """Whether the printed dates leave a newest-first reading open.

    The balances decide the order; the dates only veto a reading the page
    contradicts.  A page whose rows get newer as you read down is already
    oldest first.  Equal or unreadable dates are silent and leave the
    decision to the balances.
    """
    newer_below = 0
    older_below = 0
    for above, below in zip(raw_rows, raw_rows[1:]):
        top = above.get("date")
        bottom = below.get("date")
        if not top or not bottom:
            continue
        if bottom > top:
            newer_below += 1
        elif bottom < top:
            older_below += 1
    return older_below >= newer_below


def _reading_quality(rows: list[dict], opening: Decimal | None, closing: Decimal | None) -> tuple:
    """How well one reading of the page holds together.

    Ordered by the balance verdict, then whether the last row lands on the
    printed closing balance, then the fewest invented rows and the fewest
    broken rows.
    """
    from apps.engine.validators.balance import check_balance

    probe = copy.deepcopy(rows)
    check = check_balance(
        probe,
        float(opening) if opening is not None else None,
        float(closing) if closing is not None else None,
    )
    rank = {"match": 3, "unverified": 1, "mismatch": 0}.get(check.get("status"), 0)
    closes = 0 if "closing_mismatch" in (check.get("flags") or []) else 1
    inferred = sum(1 for row in rows if "inferred_from_balance" in (row.get("flags") or []))
    breaks = sum(
        1
        for row in rows
        if {"running_balance_break", "balance_mismatch"} & set(row.get("flags") or [])
    )
    return (rank, closes, -inferred, -breaks)


def _finish_in_order(
    raw_rows: list[dict],
    opening: Decimal | None,
    account: str | None,
    ifsc: str | None,
    profile: BankProfile,
    reread: Callable[[str | None], list[tuple[str, float, float]]] | None = None,
) -> list[dict]:
    rows: list[dict] = []
    running = opening
    for index, raw in enumerate(raw_rows):
        row = dict(raw)
        if _lone_amount_is_balance(raw_rows, index, running):
            lone = row.get("debit") if row.get("debit") is not None else row.get("credit")
            row = _mark_amount_unreadable(row, Decimal(str(lone)))
            row["account_number"] = account
            row["ifsc"] = ifsc
            row["account_name"] = profile.label
            # One approval item, no fabricated transaction: the row's own
            # printed balance is the evidence, and the unread amount stays
            # unknown until a person reads it off the page.
            rows.append(row)
            running = Decimal(str(row["balance"]))
            continue
        gap = _implied_gap_row(row, running)
        if gap is not None and reread is not None:
            # The row's amount does not explain its own printed balance.  Ask
            # the page again before inventing anything: a reading that ties the
            # chain is the printed amount, and the bridge is not needed.
            fixed = _chain_checked_reading(row, running, reread)
            if fixed is not None:
                row = fixed
                gap = None
        if gap is not None:
            gap["account_number"] = account
            gap["ifsc"] = ifsc
            gap["account_name"] = profile.label
            rows.append(gap)
            running = Decimal(str(gap["balance"]))
        row = _align_to_running(row, running)
        row["account_number"] = account
        row["ifsc"] = ifsc
        row["account_name"] = profile.label
        rows.append(row)
        if row.get("balance") is not None:
            running = Decimal(str(row["balance"]))
    return rows


def _finish_rows(
    raw_rows: list[dict],
    opening: Decimal | None,
    account: str | None,
    ifsc: str | None,
    profile: BankProfile,
) -> list[dict]:
    """Finish rows that are known to be printed oldest first."""
    return _finish_in_order(raw_rows, opening, account, ifsc, profile)


def _choose_rows(
    opening: Decimal | None,
    closing: Decimal | None,
    *options: tuple[str, list[dict], int],
) -> tuple[list[dict], int, str]:
    best_name = "lines"
    best_rows: list[dict] = []
    best_candidates = 0
    best_key = (-2, 0, -1, -1, 0)
    for name, rows, candidates in options:
        quality = _quality(rows, opening, closing)
        invented = max(len(rows) - quality[2], 0)
        prefer = {"docling": 3, "pdfplumber": 2, "markdown": 1}.get(name, 0) if rows else 0
        # Prefer a strategy that extracted more real transactions, then the one
        # that invented the fewest rows to make the balances tie, before falling
        # back to source preference.  A table re-pass that misreads a balance
        # can "verify" itself by inventing gap rows; counting those inventions
        # keeps one wrong second opinion from replacing a clean reading (a real
        # broken-running statement went from 7 rows to 9 that way).
        key = (quality[0], quality[1], quality[2], -invented, prefer)
        if key > best_key:
            best_key = key
            best_name = name
            best_rows = rows
            best_candidates = candidates
    return best_rows, max(best_candidates, len(best_rows)), best_name


def _quality(rows: list[dict], opening: Decimal | None, closing: Decimal | None) -> tuple:
    if not rows:
        return (-1, 0, 0, 0)
    from apps.engine.validators.balance import check_balance

    probe = copy.deepcopy(rows)
    check = check_balance(
        probe,
        float(opening) if opening is not None else None,
        float(closing) if closing is not None else None,
    )
    rank = {"match": 3, "unverified": 1, "mismatch": 0}.get(check.get("status"), 0)
    breaks = sum(
        1
        for row in rows
        if "running_balance_break" in (row.get("flags") or [])
        or "balance_mismatch" in (row.get("flags") or [])
    )
    inferred = sum(
        1 for row in rows if "inferred_from_balance" in (row.get("flags") or [])
    )
    real_rows = len(rows) - inferred
    return (rank, real_rows - breaks, real_rows, len(rows))


def _search(text: str, pattern: re.Pattern) -> str | None:
    match = pattern.search(text)
    return match.group(1) if match else None


def _balance_near(
    extracted: ExtractedPdf,
    pattern: re.Pattern,
    pick: str = "last",
) -> Decimal | None:
    """Find a labelled balance, following its label onto the next line.

    Summary blocks on scanned statements put the values on the line *after*
    the labels ("Particulars Opening Balance Closing Balance" then
    "Savings Account (SA): 11.71 1,177.74"), so a same-line-only search loses
    the closing balance entirely.  ``pick`` chooses the first or last amount
    once a line carries more than one.
    """

    def choose(amounts: list[Decimal]) -> Decimal:
        return amounts[0] if pick == "first" else amounts[-1]

    def scan(rows: list[str]) -> Decimal | None:
        for index, raw in enumerate(rows):
            if not pattern.search(raw):
                continue
            amounts = amounts_in(raw)
            if amounts:
                return choose(amounts)
            for follow in rows[index + 1 : index + 3]:
                if date_match(follow):
                    # A transaction row, not the value half of a summary block.
                    break
                later = amounts_in(follow)
                if later:
                    return choose(later)
        return None

    found = scan([line.text for line in extracted.lines])
    if found is not None:
        return found
    for page in extracted.pages:
        found = scan(page.text.splitlines())
        if found is not None:
            return found
    return None


def _lone_amount_is_balance(
    raw_rows: list[dict], index: int, running: Decimal | None
) -> bool:
    """True when a row's single printed number is its balance, not its amount.

    A row whose transaction amount could not be read (a stamp over the column,
    a fold, a token the OCR engine dropped) still prints its date, its
    narration and its closing balance.  Read as an *amount*, that balance
    invents a balance for the row and then forces a fabricated transaction at
    the next row to close the gap between them: two approval items for one
    unreadable row, and money that was never on the page.

    The page settles the question.  The next printed balance ties when this
    number is the balance, and does not tie when it is an amount, because the
    amount reading needs a balance the page never printed.
    """
    row = raw_rows[index]
    if row.get("balance") is not None:
        return False
    debit = Decimal(str(row["debit"])) if row.get("debit") else Decimal("0")
    credit = Decimal(str(row["credit"])) if row.get("credit") else Decimal("0")
    if bool(debit) == bool(credit):
        # Both or neither: not a lone number, so nothing to reinterpret.
        return False
    lone = debit or credit
    if index + 1 >= len(raw_rows):
        return False
    following = raw_rows[index + 1]
    if following.get("balance") is None:
        return False
    next_debit = (
        Decimal(str(following["debit"])) if following.get("debit") else Decimal("0")
    )
    next_credit = (
        Decimal(str(following["credit"])) if following.get("credit") else Decimal("0")
    )
    stated_next = Decimal(str(following["balance"]))
    tolerance = Decimal("1.00")
    ties_as_balance = (lone - next_debit + next_credit - stated_next).copy_abs() <= tolerance
    if not ties_as_balance:
        return False
    if running is None:
        # Nothing to compare the amount reading against; the printed balance
        # still ties, which is the stronger evidence of the two.
        return True
    ties_as_amount = (
        running - debit + credit - next_debit + next_credit - stated_next
    ).copy_abs() <= tolerance
    return not ties_as_amount


def _mark_amount_unreadable(row: dict, amount: Decimal) -> dict:
    """Keep one real, printed row whose transaction amount could not be read.

    The row keeps its date, narration, printed balance and source coordinates.
    The number that was really the balance is removed from the money columns,
    so nothing is invented or automatically filled; the row waits for a person
    to read the amount off the page.  It is the single approval item for that
    row, and no bridging transaction is fabricated for it.
    """
    row["debit"] = None
    row["credit"] = None
    row["balance"] = float(amount)
    flags = list(row.get("flags") or row.get("validation_flags") or [])
    if "amount_unreadable" not in flags:
        flags.append("amount_unreadable")
    row["flags"] = flags
    row["validation_flags"] = flags
    row["needs_approval"] = True
    row["approval"] = "pending"
    return row


def _chain_checked_reading(
    row: dict,
    running: Decimal | None,
    reread: Callable[[str | None], list[tuple[str, float, float]]],
) -> dict | None:
    """Re-read one printed row when its own figures refuse to tie.

    Two things can be wrong on a low-resolution page: the amount was read from
    the wrong place, or the amount *and* the balance were both taken from a
    neighbouring line (a one-row column shift).  The row strip is re-read at a
    larger scale and every plain number comes back with its horizontal centre,
    which is printed evidence about which column it sits in:

    * the rightmost number is the balance column, so it is the only candidate
      for a balance other than the row's own stated one (which is kept as a
      candidate when it is readable at all);
    * an amount must sit to the left of the balance it is paired with.

    A pair is accepted only when OCR produced both numbers from this row and the
    printed balances tie: ``running - debit = balance`` or
    ``running + credit = balance``.  Arithmetic selects among printed readings;
    it never manufactures one.  Two plausible pairs change nothing and the row
    keeps its honest bridge for a person to settle.
    """
    if running is None or row.get("balance") is None:
        return None
    if row.get("debit") is not None and row.get("credit") is not None:
        return None

    stated = row.get("balance")
    tokens = reread(row.get("source_bbox"))
    if not tokens:
        return None

    readings: list[tuple[Decimal, float, float]] = []
    for text, confidence, centre in tokens:
        try:
            value = Decimal(str(text))
        except (ArithmeticError, ValueError):
            continue
        if value <= 0:
            continue
        readings.append((value, float(confidence), float(centre)))
    if not readings:
        return None

    rightmost = max(readings, key=lambda item: item[2])
    tolerance = Decimal("1.00")
    solutions: dict[tuple[Decimal, Decimal, str], tuple[float, float]] = {}
    for amount, confidence, centre in readings:
        for balance, _balance_conf, balance_centre in readings:
            if amount == balance:
                continue
            if centre >= balance_centre:
                # The amount column is printed to the left of its balance.
                continue
            if (running - amount - balance).copy_abs() <= tolerance:
                solutions.setdefault((amount, balance, "debit"), (confidence, centre))
            elif (running + amount - balance).copy_abs() <= tolerance:
                solutions.setdefault((amount, balance, "credit"), (confidence, centre))
    if not solutions:
        return None
    if len(solutions) > 1:
        # Two printed pairs both explain the balance: a person must choose.
        return None
    if rightmost[0] < 0:  # pragma: no cover - defensive, readings are positive
        return None

    (amount, balance, side), (confidence, _centre) = next(iter(solutions.items()))
    original_amount = row.get("debit") if side == "debit" else row.get("credit")
    fixed = dict(row)
    fixed["debit"] = float(amount) if side == "debit" else None
    fixed["credit"] = float(amount) if side == "credit" else None
    fixed["balance"] = float(balance)
    flags = list(row.get("flags") or row.get("validation_flags") or [])
    for stale in ("running_balance_break", "balance_mismatch"):
        if stale in flags:
            flags.remove(stale)
    if "ocr_amount_reread" not in flags:
        flags.append("ocr_amount_reread")
    fixed["flags"] = flags
    fixed["validation_flags"] = flags
    fixed["ocr_reread"] = {
        "original": float(original_amount) if original_amount is not None else None,
        "corrected": float(amount),
        "side": side,
        "token": str(amount),
        "confidence": round(float(confidence), 6),
        "original_balance": float(stated) if stated is not None else None,
        "corrected_balance": float(balance),
        "balance_changed": stated is None or Decimal(str(stated)) != balance,
        "bbox": row.get("source_bbox"),
        "page": row.get("source_page"),
    }
    return fixed


def _implied_gap_row(row: dict, running: Decimal | None) -> dict | None:
    if running is None or row.get("balance") is None:
        return None
    stated = Decimal(str(row["balance"]))
    debit = Decimal(str(row["debit"])) if row.get("debit") else Decimal("0")
    credit = Decimal(str(row["credit"])) if row.get("credit") else Decimal("0")
    expected = running - debit + credit
    gap = expected - stated
    if gap.copy_abs() <= Decimal("1.00"):
        return None
    txn = debit if debit else credit
    if txn:
        if (running - txn - stated).copy_abs() <= Decimal("1.00"):
            return None
        if (running + txn - stated).copy_abs() <= Decimal("1.00"):
            return None
        if gap.copy_abs() > running.copy_abs() + txn.copy_abs() + Decimal("1.00"):
            return None
    if debit and credit:
        return None
    inferred_balance = running - gap
    flags = ["inferred_from_balance"]
    return {
        "date": row.get("date"),
        "description": "Inferred from the balance gap — not in the statement",
        # Never let this read as a normal transaction: it exists only because
        # the running balance jumped, and a CA must confirm it by hand.
        "needs_approval": True,
        "approval": "pending",
        "cheque_ref": None,
        "debit": float(gap) if gap > 0 else None,
        "credit": float(-gap) if gap < 0 else None,
        "balance": float(inferred_balance),
        "source_page": row.get("source_page"),
        "source_bbox": row.get("source_bbox"),
        "source": row.get("source"),
        "raw_text": "",
        "flags": flags,
        "validation_flags": flags,
    }


def _align_to_running(row: dict, running: Decimal | None) -> dict:
    flags = list(row.get("flags") or row.get("validation_flags") or [])
    if running is None:
        row["flags"] = flags
        return row
    if row.get("balance") is None:
        # The printed balance is unreadable (a stamp, a fold): the row's own
        # amount is trusted, so the running balance continues from it and the
        # inference is flagged for the CA.
        debit = Decimal(str(row["debit"])) if row.get("debit") else Decimal("0")
        credit = Decimal(str(row["credit"])) if row.get("credit") else Decimal("0")
        if debit or credit:
            inferred = running - debit + credit
            flags.append("inferred_from_balance")
            row["balance"] = float(inferred)
            row["flags"] = flags
            return row
        row["flags"] = flags
        return row
    stated = Decimal(str(row["balance"]))
    debit = Decimal(str(row["debit"])) if row.get("debit") else Decimal("0")
    credit = Decimal(str(row["credit"])) if row.get("credit") else Decimal("0")
    if (running - debit + credit - stated).copy_abs() <= Decimal("1.00"):
        row["flags"] = flags
        return row

    if debit and credit:
        if (running - debit - stated).copy_abs() <= Decimal("1.00"):
            row["debit"] = float(debit)
            row["credit"] = None
            row["flags"] = flags
            return row
        if (running + credit - stated).copy_abs() <= Decimal("1.00"):
            row["credit"] = float(credit)
            row["debit"] = None
            row["flags"] = flags
            return row

    txn = debit if debit else credit
    if txn:
        if (running - txn - stated).copy_abs() <= Decimal("1.00"):
            row["debit"] = float(txn)
            row["credit"] = None
            row["flags"] = flags
            return row
        if (running + txn - stated).copy_abs() <= Decimal("1.00"):
            row["credit"] = float(txn)
            row["debit"] = None
            row["flags"] = flags
            return row
    if "running_balance_break" not in flags:
        flags.append("running_balance_break")
    row["flags"] = flags
    row["validation_flags"] = flags
    return row


def _line_to_row(line: LineBox, profile: BankProfile, filename: str) -> dict | None:
    text = clean_text(line.text)
    if len(text) < 8 or is_boilerplate(text):
        return None
    date_match_found = date_match(text)
    if not date_match_found:
        return None
    amounts = amounts_in(text)
    if len(amounts) < 2:
        return None

    date = normalize_date(date_match_found.group(1))
    if not is_plausible_iso_date(date):
        return None
    balance = amounts[-1]
    debit, credit = _debit_credit(amounts, text, profile)

    description = remove_first_date(text)
    description = strip_amount_tokens(description)
    description = strip_drcr_marker(re.sub(r"\s{2,}", " ", description).strip(" -|"))

    cheque = None
    chq = re.search(r"\b(?:chq|cheque|ref)[^\d]{0,6}(\d{4,})\b", text, re.I)
    if chq:
        cheque = chq.group(1)

    bbox = None
    if line.width or line.height:
        bbox = f"{line.x:.1f},{line.y:.1f},{line.width:.1f},{line.height:.1f}"

    row = {
        "date": date,
        "description": description or text,
        "cheque_ref": cheque,
        "debit": _dec(debit),
        "credit": _dec(credit),
        "balance": _dec(balance),
        "source_page": line.page,
        "source_bbox": bbox,
        "source": f"{filename}#p{line.page}" + (f"@{bbox}" if bbox else ""),
        "raw_text": text,
        "flags": [],
    }
    return attach_row_evidence(row, words=None, page=line.page, bbox=bbox)


def attach_currency(rows: list[dict], decision: dict) -> None:
    """Stamp an effective currency decision onto every transaction row."""
    code = decision.get("currency_code")
    status = decision.get("currency_status")
    source = decision.get("currency_source")
    confidence = decision.get("currency_confidence")
    minor = decision.get("currency_minor_units")
    for row in rows:
        row["currency_code"] = code
        row["currency_status"] = status
        row["currency_source"] = source
        row["currency_confidence"] = confidence
        row["currency_minor_units"] = minor


def _stamp_extraction_evidence(rows: list[dict], extracted: ExtractedPdf) -> None:
    """Stamp extraction method/confidence on rows that lack them.

    Rows already carrying evidence (the word-position strategy computes it per
    row) keep theirs.  For the rest, confidence comes from the OCR words inside
    the row's own bounding box; method reflects the page's extraction path.
    """
    words = list(getattr(extracted, "words", None) or [])
    page_methods = dict(getattr(extracted, "page_methods", None) or {})
    engine = str(extracted.engine or "")
    doc_is_ocr = "+ocr" in engine or engine.split(":")[0] in {"rapidocr", "tesseract"}
    for row in rows:
        if row.get("extraction_method"):
            continue
        page = row.get("source_page") or 1
        conf = confidence_for_bbox(words, page, row.get("source_bbox"))
        if conf is not None:
            row["extraction_confidence"] = round(conf, 4)
            row["extraction_method"] = "ocr"
        elif page in page_methods or (doc_is_ocr and extracted.pdf_type in {"scanned", "image_based"}):
            row["extraction_method"] = "ocr"
        else:
            row["extraction_method"] = "text"


def _flag_duplicate_source_rows(rows: list[dict]) -> int:
    """Flag exact repeated source rows without deleting either transaction.

    Legitimate identical transactions normally come from different source
    coordinates.  An exact match on date, description, amounts, balance and
    source reference is strong evidence of a duplicated extraction, but we
    still keep both rows so a human can decide.
    """
    seen: set[tuple] = set()
    duplicates = 0
    for row in rows:
        key = (
            row.get("date"),
            clean_text(row.get("description") or ""),
            row.get("debit"),
            row.get("credit"),
            row.get("balance"),
            row.get("source"),
            row.get("source_page"),
            row.get("source_bbox"),
        )
        if key in seen:
            flags = list(row.get("flags") or [])
            if "duplicate_source_row" not in flags:
                flags.append("duplicate_source_row")
            row["flags"] = flags
            row["validation_flags"] = flags
            duplicates += 1
        else:
            seen.add(key)
    return duplicates


def _dec(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(value)
