from __future__ import annotations

import re

from apps.engine.parsers.bank.money import amounts_in, date_match

SKIP_LINE = re.compile(
    r"page\s+\d+|statement of account|account statement|customer id|"
    r"nomination|gstin of bank|relationship manager|continued on next|"
    r"computer generated|end of statement|confidential|"
    r"^summary\b|debits\s+\d+|opening\s+[\d,]+|this statement is system|"
    r"deposit insurance|credit guarantee|positive pay|circular\b|guidelines pertaining|"
    r"goods and services tax \(gst\)|toll-free|commonly used narrati|tax invoice under the goods|"
    r"tds is deducted|form 15g|form 15h|form 121|complimentary insurance|"
    # Credit-card statements put a summary block above the table; every one of
    # these lines carries an amount, and one of them carries the statement
    # period's dates, so without this they read as transactions.
    r"statement period|payment due date|total amount due|minimum amount due|"
    r"total due|amount due|previous balance|previous statement|"
    r"available credit|credit limit|total spends|total purchases|"
    r"reward points|finance charge|cash advance limit|opening balance|"
    r"balance outstanding|outstanding balance|closing balance as",
    re.I,
)
HEADERISH = re.compile(
    r"txn date|narration|withdrawal|transaction remarks|closing balance|"
    r"debit credit|chq / ref|description|particulars|withdrawals|deposits|"
    # A card table's header names its two amount columns this way.
    r"amount\s*\(?dr\)?|amount\s*\(?cr\)?|amt\s*\(?dr\)?|amt\s*\(?cr\)?",
    re.I,
)
OPENING_RE = re.compile(r"opening\s+balance", re.I)
CLOSING_RE = re.compile(r"closing\s+balance", re.I)
ACCOUNT_RE = re.compile(r"\b(?:a/?c|account)\s*(?:no|number|#)?\.?\s*[:\-]?\s*(\d{9,18})\b", re.I)
IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
_MONEY_CHARS = (
    r"\d,.\s'’₹$€£¥₩₺₽₦₱฿₫₴₪₡₲₵₸₼₾৳₨﷼"
    r"A-Za-z/-"
)
AMOUNT_LINE = re.compile(rf"^[{_MONEY_CHARS}]+$")

# Printed evidence that a statement is valid but has nothing in it.
NO_TRANSACTIONS_RE = re.compile(
    r"\bno\s+(?:transactions?|entries|debits?|credits?)\b", re.I
)


def clean_text(text: str) -> str:
    return " ".join((text or "").split())


def is_boilerplate(text: str) -> bool:
    if not text or SKIP_LINE.search(text):
        return True
    if OPENING_RE.search(text) or CLOSING_RE.search(text):
        return True
    if HEADERISH.search(text) and not date_match(text) and not amounts_in(text):
        return True
    return False


def looks_like_txn(text: str) -> bool:
    if len(text) < 8 or is_boilerplate(text):
        return False
    if not date_match(text):
        return False
    return len(amounts_in(text)) >= 2


def is_continuation(text: str) -> bool:
    if len(text) < 4 or SKIP_LINE.search(text) or HEADERISH.search(text):
        return False
    if OPENING_RE.search(text) or CLOSING_RE.search(text):
        return False
    if AMOUNT_LINE.fullmatch(text):
        return False
    return True


def is_amount_line(text: str) -> bool:
    if not text or date_match(text):
        return False
    if SKIP_LINE.search(text) or HEADERISH.search(text):
        return False
    if OPENING_RE.search(text) or CLOSING_RE.search(text):
        return False
    if not amounts_in(text):
        return False
    return bool(AMOUNT_LINE.fullmatch(text))
