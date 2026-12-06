from __future__ import annotations

import re
from decimal import Decimal

from apps.engine.parsers.bank.money import (
    AMOUNT_RE,
    DATE_TOKEN_RE,
    MONEY_TOKEN_RE,
    amounts_in,
    annotated_txn_direction,
    date_match,
    is_plausible_iso_date,
    normalize_date,
    parse_amount,
    parse_amount_with_evidence,
    strip_drcr_marker,
)
from apps.engine.parsers.bank.patterns import (
    clean_text,
    is_amount_line,
    is_boilerplate,
    is_continuation,
    looks_like_txn,
)
from apps.engine.parsers.bank.profiles import BankProfile
from apps.engine.pdf_extract import WordBox

_MONTH_FRAGMENTS = frozenset(
    {"jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec"}
)

COL_HINTS = (
    ("date", ("txn date", "trans date", "transaction date", "value date", "tran date")),
    ("narration", ("narration", "particulars", "description", "remarks", "details")),
    ("cheque", ("chq", "cheque", "ref no", "instrument", "chq / ref")),
    ("debit", ("withdrawal", "withdrawals", "debit", "dr amount", "withdraw")),
    ("credit", ("deposit", "deposits", "credit", "cr amount")),
    ("balance", ("balance",)),
)


def has_column_spread(words: list[WordBox]) -> bool:
    if len(words) < 6:
        return False
    xs = [word.x for word in words]
    return max(xs) - min(xs) >= 40


def rows_from_words(words: list[WordBox], profile: BankProfile, filename: str) -> list[dict]:
    if not has_column_spread(words):
        return []
    by_page: dict[int, list[WordBox]] = {}
    for word in words:
        if (word.text or "").strip():
            by_page.setdefault(word.page, []).append(word)

    columns = _detect_columns(words)
    rows: list[dict] = []
    for page in sorted(by_page):
        bands = _y_bands(by_page[page])
        index = 0
        while index < len(bands):
            band = bands[index]
            text = _band_text(band)
            if not date_match(text) or is_boilerplate(text):
                index += 1
                continue
            gathered = list(band)
            cursor = index + 1
            while cursor < len(bands) and cursor - index < 8:
                nxt = bands[cursor]
                nxt_text = _band_text(nxt)
                if date_match(nxt_text) or is_boilerplate(nxt_text):
                    break
                combined = clean_text(" ".join(word.text for word in gathered))
                if looks_like_txn(combined) and not amounts_in(nxt_text) and not is_continuation(nxt_text):
                    break
                if looks_like_txn(combined) and is_amount_line(nxt_text):
                    break
                gathered.extend(nxt)
                cursor += 1
            row = _words_to_row(gathered, columns, profile, filename)
            if row is not None:
                rows.append(row)
            index = cursor
    return rows


def _band_text(band: list[WordBox]) -> str:
    return clean_text(" ".join(word.text for word in sorted(band, key=lambda item: item.x)))


def _y_bands(words: list[WordBox]) -> list[list[WordBox]]:
    ordered = sorted(words, key=lambda word: (-(word.y + word.height / 2.0), word.x))
    bands: list[list[WordBox]] = []
    for word in ordered:
        placed = False
        for band in bands:
            height = max(word.height, band[0].height, 4.0)
            if abs(word.y - band[0].y) <= max(3.0, height * 0.55):
                band.append(word)
                placed = True
                break
        if not placed:
            bands.append([word])
    return bands


def _detect_columns(words: list[WordBox]) -> dict[str, float]:
    bands = []
    by_page: dict[int, list[WordBox]] = {}
    for word in words:
        by_page.setdefault(word.page, []).append(word)
    for page in sorted(by_page)[:2]:
        bands.extend(_y_bands(by_page[page])[:40])

    best: dict[str, float] = {}
    best_hits = 0
    for band in bands:
        found: dict[str, float] = {}
        for word in band:
            lowered = word.text.lower().strip(":.")
            for key, hints in COL_HINTS:
                if key in found:
                    continue
                if any(hint == lowered or hint in lowered for hint in hints):
                    found[key] = word.x + word.width / 2.0
        hits = len(found)
        if "debit" in found and "credit" in found:
            hits += 1
        if "balance" in found:
            hits += 1
        if hits > best_hits and hits >= 3:
            best_hits = hits
            best = found
    if "balance" not in best and "debit" in best and "credit" in best:
        diff = best["credit"] - best["debit"]
        if diff > 20:
            best["balance"] = best["credit"] + diff
    return best


def _words_in_column(words: list[WordBox], columns: dict[str, float], key: str) -> list[WordBox]:
    if key not in columns:
        return []
    centers = sorted(columns.items(), key=lambda item: item[1])
    xpos = columns[key]
    left = xpos - 36
    right = xpos + 36
    for other_key, other_x in centers:
        if other_key == key:
            continue
        if other_x < xpos:
            left = max(left, (other_x + xpos) / 2.0)
        else:
            right = min(right, (other_x + xpos) / 2.0)
    picked = []
    for word in words:
        mid = word.x + word.width / 2.0
        if left <= mid <= right:
            picked.append(word)
    return picked


def _words_to_row(
    words: list[WordBox],
    columns: dict[str, float],
    profile: BankProfile,
    filename: str,
) -> dict | None:
    ordered = sorted(words, key=lambda word: (word.x, -word.y))
    text = clean_text(" ".join(word.text for word in ordered))
    date_match_found = date_match(text)
    if not date_match_found or is_boilerplate(text):
        return None

    debit: Decimal | None = None
    credit: Decimal | None = None
    balance: Decimal | None = None
    used_columns = False
    repairs: list[str] = []
    flags: list[str] = []
    notes: list[str] = []
    if "balance" in columns and ("debit" in columns or "credit" in columns):
        used_columns = True
        debit, debit_evidence = _first_amount(_words_in_column(words, columns, "debit"))
        credit, credit_evidence = _first_amount(_words_in_column(words, columns, "credit"))
        balance, balance_evidence = _first_amount(_words_in_column(words, columns, "balance"))
        for evidence in (debit_evidence, credit_evidence, balance_evidence):
            if evidence is not None and evidence.repaired:
                repairs.append(evidence.raw)
        if debit == 0:
            debit = None
        if credit == 0:
            credit = None

    amounts = amounts_in(text)
    if not used_columns or (debit is None and credit is None):
        if len(amounts) < 2:
            return None
        balance = amounts[-1]
        debit, credit = _debit_credit(amounts, text, profile)
    elif balance is None:
        # The amount column was mapped and read, but the balance column
        # produced nothing: a stamp or fold sat over it.  The money is real,
        # so keep the mapped amounts and flag the missing balance -- the
        # running balance infers it downstream.
        flags.append("balance_unreadable")

    if debit is None and credit is None:
        return None

    description_words = []
    narration_x = columns.get("narration")
    # A long-form date ("01 Jul 2026") can spill its year past the narration
    # column's left edge.  The year belongs to the date, not the particulars,
    # so drop a token that is exactly a year printed as part of this date.
    date_parts = {
        part.strip(",.")
        for part in re.split(r"\s+", date_match_found.group(1) or "")
        if part.strip(",.")
    }
    year_parts = {part for part in date_parts if re.fullmatch(r"(?:19|20)\d{2}", part)}
    for word in ordered:
        token = word.text.strip()
        if DATE_TOKEN_RE.fullmatch(token):
            continue
        if token.strip(",.") in year_parts:
            continue
        if AMOUNT_RE.fullmatch(token) or MONEY_TOKEN_RE.fullmatch(token):
            continue
        # The row serial ("#") and date fragments sit in their own columns to
        # the left of the narration; they are not part of the particulars.
        if _is_preamble_word(token, word, narration_x):
            continue
        description_words.append(word.text)
    description = strip_drcr_marker(clean_text(" ".join(description_words)) or text)

    cheque = None
    chq = re.search(r"\b(?:chq|cheque|ref)[^\d]{0,6}(\d{4,})\b", text, re.I)
    if chq:
        cheque = chq.group(1)

    xs = [word.x for word in words]
    ys = [word.y for word in words]
    rights = [word.x + word.width for word in words]
    tops = [word.y + word.height for word in words]
    bbox = f"{min(xs):.1f},{min(ys):.1f},{max(rights) - min(xs):.1f},{max(tops) - min(ys):.1f}"
    date = normalize_date(date_match_found.group(1))
    if not is_plausible_iso_date(date):
        return None
    page = words[0].page
    row = {
        "date": date,
        "description": description,
        "cheque_ref": cheque,
        "debit": float(debit) if debit is not None else None,
        "credit": float(credit) if credit is not None else None,
        "balance": float(balance) if balance is not None else None,
        "source_page": page,
        "source_bbox": bbox,
        "source": f"{filename}#p{page}@{bbox}",
        "raw_text": text,
        "flags": flags,
    }
    if repairs:
        flags.append("ocr_digit_repair")
        notes.extend(f"repaired OCR digits in {value!r}" for value in repairs)
    if notes:
        row["extraction_notes"] = notes
    # Recognition evidence: mean OCR word confidence for this row's words
    # (None when the words came from a native text layer).
    from apps.engine.evidence import word_confidence

    scores = [score for score in (word_confidence(word) for word in words) if score is not None]
    if scores:
        row["extraction_confidence"] = round(sum(scores) / len(scores), 4)
        row["extraction_method"] = "ocr"
    else:
        row["extraction_method"] = "text"
    return row


def _is_preamble_word(token: str, word: WordBox, narration_x: float | None) -> bool:
    """True for the serial/date preamble that sits left of the narration.

    Scanned statements put a row serial ("#") and the date in their own
    columns before the description. Those fragments are not particulars, and
    they only survive here because OCR splits "05 Jul 2026" into pieces.
    """
    if narration_x is None:
        return False
    if (word.x + word.width) > narration_x:
        return False
    if token.isdigit() and len(token) <= 4:
        return True
    return token.lower().strip(".") in _MONTH_FRAGMENTS


def _first_amount(words: list[WordBox]) -> tuple[Decimal | None, object]:
    """Parse the first amount in a column, reporting OCR repairs."""
    for word in sorted(words, key=lambda item: item.x):
        w_text = word.text or ""
        if re.fullmatch(r"\d{1,4},\d{2}", w_text):
            w_text = w_text.replace(",", ".")
        evidence = parse_amount_with_evidence(w_text)
        if evidence.value is not None:
            return evidence.value, evidence
    return None, None


def _debit_credit(
    amounts: list[Decimal], text: str, profile: BankProfile
) -> tuple[Decimal | None, Decimal | None]:
    lowered = text.lower()

    # Printed Dr/Cr markers are the strongest directional evidence in a
    # statement ("NEFT 25,000 Dr 975,000").  Use them before any heuristic.
    annotated = annotated_txn_direction(text)
    if annotated is not None:
        direction, value = annotated
        if direction == "dr":
            return value, None
        return None, value

    placeholder = _placeholder_column(text)
    if placeholder is not None and len(amounts) >= 2:
        amount = amounts[-2].copy_abs()
        if placeholder == "debit":
            return amount, None
        return None, amount
    if len(amounts) >= 3:
        first, second = amounts[-3], amounts[-2]
        if first and not second:
            return first, None
        if second and not first:
            return None, second
        if first == 0:
            return None, second or None
    if not amounts:
        return None, None
    amount = amounts[-2] if len(amounts) >= 2 else amounts[-1]
    if any(word in lowered for word in profile.credit_words) and not any(
        word in lowered for word in profile.debit_words
    ):
        return None, amount
    if any(word in lowered for word in ("deposit", "neft inward", "imps credit", "salary", "refund")):
        return None, amount
    return amount, None


def _placeholder_column(text: str) -> str | None:
    """Return the column marked by an isolated '-' placeholder, if any.

    Debit/credit table layouts often print '-' in the unused amount column.
    Once line text has been joined the dash is indistinguishable from a
    negative sign, so use its position relative to the transaction and
    closing-balance amounts: ``amount - balance`` marks a debit and
    ``- amount balance`` marks a credit.
    """
    matches = list(MONEY_TOKEN_RE.finditer(text or ""))
    if len(matches) != 2:
        return None
    transaction, balance = matches
    between = text[transaction.end("amount") : balance.start("amount")]
    if re.fullmatch(r"\s+-\s+", between):
        return "debit"
    before = text[: transaction.start("amount")]
    if re.search(r"(?<!\S)-\s+$", before):
        return "credit"
    return None
