"""Deterministic, advisory comparisons of evidence in a single workspace period."""
from __future__ import annotations

from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from bisect import bisect_left, bisect_right
import hashlib
import json
import re

from apps.engine.profiles import resolve_profile
from apps.engine.row_approvals import is_inferred

VERSION = "1"
MAX_FINDINGS = 120
MAX_SOURCES = 8

_CASH = re.compile(r"\b(?:cash\s*(?:dep(?:osit)?|paid in)|cdm\s*(?:dep(?:osit)?|cash))\b", re.I)
_CARD = re.compile(r"\b(?:credit\s*card|card\s*bill)\s*(?:bill\s*)?(?:payment|pmt|autopay)\b|\b(?:payment|autopay)\s*(?:to|for)\s*(?:credit\s*)?card\b", re.I)
_CARD_CREDIT = re.compile(r"\b(?:payment\s+(?:received|thank(?:s| you))|autopay\s+payment)\b", re.I)
_LAST4 = re.compile(r"(?:ending(?:\s+in)?|[x*]{2,})[\s:\-]*(\d{4})(?!\d)", re.I)
_EXCLUDE = re.compile(r"\b(?:reversal|reversed|refund|withdrawal|cashback)\b", re.I)
_ABSENT = {"needs_review", "failed", "unclassified"}
_BLOCK_FLAGS = {"duplicate_source_row", "duplicate_source_rows", "duplicate_statement_row", "ocr_digit_repair"}


def _date(value):
    try:
        raw = str(value)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return date.fromisoformat(raw)
        if re.fullmatch(r"\d{2}[-/]\d{2}[-/]\d{4}", raw):
            day, month, year = map(int, re.split("[-/]", raw))
            return date(year, month, day)
    except (TypeError, ValueError):
        pass
    return None


def _money(value):
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = Decimal(str(value))
        if number.is_finite() and abs(number) <= Decimal("1000000000000000"):
            return number.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        pass
    return None


def _acct(value):
    result = re.sub(r"[\s-]", "", str(value or ""))
    return result if re.fullmatch(r"\d{8,20}", result) else ""


def _currency(item):
    meta = item.get("currency") or {}
    code = str(meta.get("currency_code") or "").upper()
    if meta.get("currency_status") == "confirmed" and re.fullmatch(r"[A-Z]{3}", code):
        return code
    return ""


def _printed(row):
    flags = row.get("flags") or row.get("validation_flags") or ()
    if isinstance(flags, str):
        flags = flags.split(",")
    return not is_inferred(row) and not any(str(flag).split(":", 1)[0] in _BLOCK_FLAGS for flag in flags)


def _text(value, limit=180):
    return " ".join(str(value or "").split())[:limit]


def source_signature(files):
    """A privacy-preserving freshness check for the period dashboard."""
    rows = [
        [f.id, f.content_sha256, f.storage_key, f.detected_kind, f.override_kind,
         f.currency_override, f.parse_outcome, f.processed_at.replace(tzinfo=None).isoformat() if f.processed_at else ""]
        for f in sorted(files, key=lambda f: f.id)
    ]
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()


def build_review(*, files=(), bank_files=(), books_rows=(), recon_rows=(), amount_tolerance=1):
    """Only describe what the supplied evidence supports. Never change any totals."""
    tolerance = _money(amount_tolerance)
    if tolerance is None or tolerance < 0:
        tolerance = Decimal("1.00")
    findings = []
    counts = defaultdict(int)

    def add(rule, state, title, detail, question, sources=()):
        counts[state] += 1
        if len(findings) >= MAX_FINDINGS:
            return
        evidence = []
        for raw in sources:
            value = _text(raw)
            if value and value not in evidence:
                evidence.append(value)
                if len(evidence) == MAX_SOURCES:
                    break
        findings.append({"rule_id": rule, "state": state, "title": title, "detail": detail,
                         "question": question, "sources": evidence})

    for f in files:
        if f.parse_outcome in _ABSENT:
            # The review list shows titles only until a row is opened. Ten
            # identical "A source was not verified" rows told the CA nothing
            # about which document needed attention, so the file it concerns is
            # named here. The detail and the question below stay unchanged.
            name = _text(f.original_name, 120)
            add("document_unverified", "needs_evidence",
                f"{name} — a source was not verified" if name else "A source was not verified",
                _text(f.parse_reason_message) or "This document has no verified extracted data.",
                "Can you supply a readable copy or confirm what this file is?", (f.original_name,))

    chains = defaultdict(list)
    cash = defaultdict(lambda: [Decimal("0"), []])
    books = defaultdict(lambda: [Decimal("0"), []])
    unscoped_cash = []
    uncertain: set[tuple[str, str, str]] = set()
    bank_payments = defaultdict(list)
    card_payments = defaultdict(list)
    seen_cash = set()
    unidentified_card_payments = []
    for item in bank_files:
        meta = item.get("meta") or {}
        check = item.get("check") or {}
        name = _text(meta.get("filename"))
        account, currency = _acct(meta.get("account_number")), _currency(item)
        is_card = meta.get("document_type") == "credit_card"
        card = str(meta.get("card_last4") or "") if is_card else ""
        dates = []
        for row in item.get("rows") or []:
            when = _date(row.get("date"))
            description = str(row.get("description") or "")
            if when is None:
                continue
            if not _printed(row):
                if not is_card and not is_inferred(row) and _CASH.search(description) and not _EXCLUDE.search(description):
                    if account and currency:
                        key = (account, currency, when.strftime("%Y-%m"))
                        uncertain.add(key)
                        if len(cash[key][1]) < MAX_SOURCES:
                            cash[key][1].append(_text(row.get("source")) or name)
                    elif len(unscoped_cash) < MAX_SOURCES:
                        unscoped_cash.append(_text(row.get("source")) or name)
                continue
            dates.append(when)
            if _EXCLUDE.search(description):
                continue
            pointer = _text(row.get("source")) or name
            month = when.strftime("%Y-%m")
            credit, debit = _money(row.get("credit")), _money(row.get("debit"))
            if not is_card and credit and credit > 0 and _CASH.search(description):
                if not account or not currency:
                    if len(unscoped_cash) < MAX_SOURCES:
                        unscoped_cash.append(pointer)
                else:
                    key = (account, currency, month)
                    fingerprint = (key, when, credit, " ".join(description.lower().split()))
                    if fingerprint in seen_cash:
                        uncertain.add(key)
                    seen_cash.add(fingerprint)
                    cash[key][0] += credit
                    if len(cash[key][1]) < MAX_SOURCES:
                        cash[key][1].append(pointer)
            if is_card and currency and re.fullmatch(r"\d{4}", card) and credit and credit > 0 and _CARD_CREDIT.search(description):
                card_payments[(card, currency)].append((when, credit, pointer))
            if not is_card and debit and debit > 0 and _CARD.search(description):
                mask = _LAST4.search(description)
                if mask and currency:
                    bank_payments[(mask[1], currency)].append((when, debit, pointer))
                elif len(unidentified_card_payments) < MAX_SOURCES:
                    unidentified_card_payments.append(pointer)

        full = _acct(meta.get("account_number"))
        opening, closing = _money(check.get("opening_balance")), _money(check.get("stated_closing"))
        if dates and full and currency and not is_card and not check.get("opening_inferred") and opening is not None and closing is not None:
            chains[(full, currency, _text(meta.get("ifsc") or meta.get("profile_label")))].append((min(dates), max(dates), opening, closing, name))

    if unscoped_cash:
        add("cash_deposit_support", "needs_evidence", "Cash deposits need identified records",
            "The bank account or currency could not be confirmed from some sources. No combined amount was calculated.",
            "Can you confirm the account and provide its cash book?", unscoped_cash)

    seen_books = set()
    for row in books_rows:
        signal = row.get("review_cash_deposit") or {}
        account, currency = _acct(signal.get("account")), str(signal.get("currency") or "")
        when, amount = _date(row.get("date")), _money(signal.get("amount"))
        if not account or not re.fullmatch(r"[A-Z]{3}", currency) or when is None or amount is None or amount <= 0:
            continue
        key = (account, currency, when.strftime("%Y-%m"))
        fingerprint = (key, when, amount, _text(row.get("voucher_number")).casefold())
        if fingerprint in seen_books:
            uncertain.add(key)
        seen_books.add(fingerprint)
        books[key][0] += amount
        if len(books[key][1]) < MAX_SOURCES:
            books[key][1].append(row.get("review_source") or row.get("source"))

    for key in sorted(cash):
        account, currency, month = key
        observed, bank_sources = cash[key]
        support, book_sources = books.get(key, (None, []))
        if key in uncertain:
            add("cash_deposit_support", "needs_evidence", "Cash deposit totals need a source check",
                f"{month}, account ending {account[-4:]}. Overlapping, duplicated or uncertain entries may affect the total. No difference was calculated.",
                "Can you confirm which statement copy and transactions should be used?", bank_sources)
        elif support is None:
            add("cash_deposit_support", "needs_evidence", "Cash deposits need supporting records",
                f"{currency} {observed:,.2f} in explicitly labelled deposits for {month}, account ending {account[-4:]}. No comparable cash-to-bank vouchers were identified.",
                "Please provide the cash book or deposit vouchers for this account.", bank_sources)
        elif abs(observed - support) > tolerance:
            add("cash_deposit_support", "review", "Bank deposits and supplied vouchers differ",
                f"{month}, account ending {account[-4:]}. Bank deposits {currency} {observed:,.2f}; identified cash-to-bank vouchers {currency} {support:,.2f}; bank less vouchers {currency} {observed-support:,.2f}.",
                "Can you reconcile the difference or add the missing voucher or statement?",
                [*bank_sources[:4], *book_sources[:4]])

    for (account, currency, _bank_id), group in sorted(chains.items()):
        ordered = sorted(group)
        for previous, following in zip(ordered, ordered[1:]):
            if following[0] <= previous[1]:
                continue
            gap = following[2] - previous[3]
            if abs(gap) > tolerance:
                add("statement_boundary", "review", "Statement balances do not connect",
                    f"Account ending {account[-4:]}. Earlier printed closing {currency} {previous[3]:,.2f}; later printed opening {currency} {following[2]:,.2f}; difference {currency} {gap:,.2f}. A missing interval is one possible reason.",
                    "Can you confirm the statement dates and send any intervening statement?", [previous[4], following[4]])

    if unidentified_card_payments:
        add("card_payment_link", "needs_evidence", "Card payments need identification",
            "A card identifier or currency could not be confirmed. No amounts were compared.",
            "Can you identify the card and provide its statement?", unidentified_card_payments)

    # Only look for dated bank pay-outs and statement payment credits. Purchases,
    # refunds and previous balances are deliberately not a proxy for payment.
    for key, debits in sorted(bank_payments.items()):
        mask, currency = key
        credits = card_payments.get(key, [])
        def index(items):
            groups = defaultdict(list)
            for when, amount, pointer in items:
                groups[when.toordinal()].append((amount, pointer, when))
            return {day: ([row[0] for row in sorted(group)], sorted(group)) for day, group in groups.items()}

        def window(indexed, when, amount=None):
            count = 0
            examples = []
            for day in range(when.toordinal()-3, when.toordinal()+4):
                if day not in indexed:
                    continue
                amounts, rows = indexed[day]
                lo = bisect_left(amounts, amount-tolerance) if amount is not None else 0
                hi = bisect_right(amounts, amount+tolerance) if amount is not None else len(rows)
                count += hi-lo
                if len(examples) < MAX_SOURCES:
                    examples.extend(rows[lo:min(hi,lo+MAX_SOURCES-len(examples))])
            return count, examples

        by_day, bank_by_day = index(credits), index(debits)
        for when, debit, pointer in sorted(debits):
            exact_count, exact = window(by_day, when, debit)
            competing = exact_count == 1 and window(bank_by_day, exact[0][2], exact[0][0])[0] > 1
            if not exact_count:
                nearby_count, nearby = window(by_day, when)
                detail = f"Bank lists a {currency} {debit:,.2f} payment on {when} for card ending {mask}. No equally sized payment credit was found within three days in the supplied card records."
                if nearby_count == 1:
                    credit = nearby[0][0]
                    detail += f" One nearby candidate shows {currency} {credit:,.2f} (difference {currency} {debit-credit:,.2f})."
                add("card_payment_link", "needs_evidence", "Card payment could not be linked", detail,
                    "Can you share the card statement or confirm a split/late payment? Do not count the settlement as a second purchase.",
                    [pointer, *(item[1] for item in nearby)])
            elif exact_count > 1 or competing:
                add("card_payment_link", "review", "Card payment pairing is ambiguous",
                    f"More than one link is possible for card ending {mask}, {currency} {debit:,.2f}. No match was confirmed.",
                    "Which card credit settles this bank payment?", [pointer, *(item[1] for item in exact)])

    for row in recon_rows:
        status = row.get("status")
        if status not in {"books_only", "portal_only", "amount_mismatch", "tax_mismatch"}:
            continue
        left = row.get("source_books_all") or [row.get("source_books")]
        right = row.get("source_2b_all") or [row.get("source_2b")]
        if not any((*left, *right)):
            continue
        book, portal = _money(row.get("amount_books")), _money(row.get("amount_2b"))
        amounts = []
        if book is not None:
            amounts.append(f"Books INR {book:,.2f}")
        if portal is not None:
            amounts.append(f"GSTR-2B INR {portal:,.2f}")
        if book is not None and portal is not None:
            amounts.append(f"portal less books INR {portal-book:,.2f}")
        add("gst_purchase_support", "review", "Purchase and GSTR-2B need review",
            " · ".join(amounts + [_text(row.get("reason"))]),
            "Can you verify the invoice, the supplier’s filing period, and any amendments?", [*left, *right])

    return {"version": VERSION, "kind": "advisory", "finding_counts": dict(counts),
            "truncated": sum(counts.values()) > len(findings), "findings": findings}


def profile_signature(client, period, *, resolved=None):
    facts = [getattr(client, field, None) for field in (
        "profession_key", "profession_label", "entity_type", "gst_registered",
        "gstin", "profile_json", "tolerance_amount", "tolerance_days",
    )]
    # Only inheriting clients depend on the practice default. Their older
    # snapshots did not record it and cannot safely be labelled current.
    if client is not None and not (facts[0] or facts[1]):
        profile = resolved if resolved is not None else resolve_profile(client)
        facts.append(profile["profession_key"])
    facts += [getattr(period, field, None) for field in (
        "label", "tolerance_amount_override", "tolerance_days_override",
    )]
    return hashlib.sha256(json.dumps(facts, separators=(",", ":")).encode()).hexdigest()


def read_review(raw, files, *, client=None, period=None):
    """Invalid or stale snapshots must not appear as current review advice."""
    if not raw:
        return None
    try:
        result = json.loads(raw)
        if not isinstance(result, dict) or result.get("version") != VERSION:
            return None
        if result.get("source_signature") != source_signature(files):
            return None
        if result.get("profile_signature") != profile_signature(client, period):
            if any(item is not None for item in (client, period)) or "profile_signature" in result:
                return None
        if not isinstance(result.get("findings"), list) or not isinstance(result.get("finding_counts"), dict):
            return None
        private = {"source_signature", "profile_signature", "_duplicate_reuse_signature"}
        return {key: value for key, value in result.items() if key not in private}
    except (TypeError, ValueError):
        return None
