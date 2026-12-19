"""The CA Unpacker support knowledge base and its offline search.

Every answer in ``knowledge.json`` was checked against this repository (the file
named in the entry's ``source``). The search here is deliberately simple and
deterministic: token overlap with a few weights, a phrase bonus and a boost for
the topic already being discussed. There is no model, no network and no cost,
and the same question always gets the same answer.

The assistant is allowed to say "I do not know". Nothing in this module may
invent a feature: if the knowledge base has no good match, the score stays low
and the caller offers a human instead.
"""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Sequence

DATA_FILE = Path(__file__).with_name("knowledge.json")

# Words that carry no subject. "ca" and "unpacker" are dropped too: every
# question in this app is about them, so they would match every entry.
STOPWORDS = frozenset(
    """
    a about after again all also am an and any are as at be been before being
    below between both but by can cannot could did do does doing done down each
    either else ever every few for from further get gets getting got had has
    have having he her here hers him his how i if in into is it its itself just
    know like me might more most much my need needs no nor not now of off on
    once only or other our ours out over own please same she should so some
    such tell than that the their theirs them then there these they this those
    through to too under until up us use used using very want was way we were
    what when where which while who whom why will with would you your yours
    ca unpacker help able question query tell show give
    """.split()
)

# Domain spellings that mean the same thing to a customer.
SYNONYMS = {
    "xl": "excel",
    "xls": "excel",
    "xlsx": "excel",
    "spreadsheet": "excel",
    "sheet": "excel",
    "gstr2b": "gstr 2b",
    "gstr1": "gstr 1",
    "gstr3b": "gstr 3b",
    "gstr2a": "gstr 2a",
    "gst": "gst",
    "ocr": "ocr scan",
    "scanner": "scan",
    "scanned": "scan",
    "scans": "scan",
    "photograph": "photo",
    "picture": "photo",
    "image": "photo",
    "uploading": "upload",
    "uploads": "upload",
    "uploaded": "upload",
    "importing": "upload",
    "imports": "upload",
    "imported": "upload",
    "import": "upload",
    "exporting": "export",
    "exports": "export",
    "downloads": "download",
    "logging": "sign in",
    "signin": "sign in",
    "login": "sign in",
    "password": "password",
    "invoices": "invoice",
    "bill": "invoice",
    "bills": "invoice",
    "client": "client",
    "customer": "client",
    "bank": "bank",
    "statement": "statement",
    "statements": "statement",
    "tally": "tally",
    "zoho": "zoho",
    "sap": "sap",
    "pdf": "pdf",
    "zip": "zip",
    "csv": "csv",
    "xml": "xml",
    "recon": "reconciliation",
    "reconcile": "reconciliation",
    "reconciling": "reconciliation",
    "limit": "limit",
    "quota": "quota",
    "price": "billing",
    "fee": "billing",
    "fees": "billing",
    "pricing": "billing",
    "cost": "billing",
    "charge": "billing",
    "charged": "billing",
    "charges": "billing",
    "charging": "billing",
    "payment": "billing",
    "pay": "billing",
    "human": "contact",
    "person": "contact",
    "agent": "contact",
    "crash": "crash",
    "crashed": "crash",
    "crashing": "crash",
    "freeze": "crash",
    "frozen": "crash",
    "hang": "crash",
    "hangs": "crash",
    "simultaneously": "batch",
    "pc": "computer",
    "pcs": "computer",
    "licence": "license",
    "licences": "license",
    "licenses": "license",
    "paying": "billing",
    "unsupported": "supported",
    "stopping": "stop",
    "stopped": "stop",
    "cancelling": "cancel",
    "canceling": "cancel",
    "cancelled": "cancel",
    "canceled": "cancel",
    "cancellation": "cancel",
    "cancellations": "cancel",
    "disable": "cancel",
    "disabling": "cancel",
    "disabled": "cancel",
    "terminate": "cancel",
    "terminating": "cancel",
    "filing": "efile",
    "filed": "efile",
    "submitting": "submit",
    "submits": "submit",
    "submitted": "submit",
    "preparing": "prepare",
    "prepared": "prepare",
    "prepares": "prepare",
    "calculating": "calculate",
    "calculates": "calculate",
    "calculated": "calculate",
    "max": "maximum",
    "cap": "limit",
    "memory": "ram",
}

# Phrases that act like a single subject word.  Applied to the cleaned text
# before the word-by-word synonym table, so "at once" and "in one go" become
# the batch-size idea the upload limits entry talks about.
PHRASE_SYNONYMS = (
    # A filing verb ("file my gstr 3b", "file gst returns") is different from
    # the noun "file" in "why is the gstr file truncated".
    (r"\bfiles?\s+(?=(?:my|our|your|the|a|an|gst|gstr|returns?|return|income|tax|itr|it|them|these|those|nil|all|employee|client|and|or)\b)", "efile "),
    (r"\b7\s+zip\b", "7zip"),
    (r"\bsigned\s+in\b", "sign in"),
    # Pricing words carry a distinct planprice marker so a plan/subscription
    # price question can be told apart from a payment failure or refund.
    (r"\b(?:price|pricing|costs?|fees?)\b", "billing planprice"),
    (r"\bcharges?\b", "billing planprice"),
    (r"\bhow\s+much\s+(?:is|are|for)\s+(?:a\s+|an\s+|the\s+|my\s+|your\s+|our\s+|one\s+)?(subscriptions?|plans?|suite|starter|pro)\b", r"\1 billing planprice"),
    (r"\bp\s*&\s*l\b", "profit loss"),
    (r"\bp\s+l\b", "profit loss"),
    (r"\bp\s+and\s+l\b", "profit loss"),
    (r"\bpnl\b", "profit loss"),
    (r"\bpay\s*slips?\b", "salary slip"),
    (r"\bpayslips?\b", "salary slip"),
    (r"\bpayroll\s+(?:register|sheet|statement)s?\b", "salary slip"),
    (r"\bsalary\s+registers?\b", "salary slip"),
    (r"\be invoice\b", "einvoice"),
    (r"\be\s+way\s+bills?\b", "ewaybill"),
    (r"\bat once\b", "batch"),
    (r"\bat a time\b", "batch"),
    (r"\bback up\b", "backup"),
    (r"\bturn\s+off\b", "cancel"),
    (r"\bswitch\s+off\b", "cancel"),
    (r"\bper\s+(?:upload|import|batch)\b", "batch"),
    (r"\bbalance\s+sheet\b", "balancesheet"),
    (r"\blog\s+in(?:to)?\b", "sign in"),
    (r"\blogged\s+in\b", "sign in"),
    (r"\b(won t|wont|will not|does not|doesn t|not)\s+(start|open|launch)\b", "crash"),
    (r"\bone go\b", "batch"),
    (r"\bat the same time\b", "batch"),
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

# Weights. A word in the entry's title is worth more than one buried in an
# answer, and a multi-word phrase in a listed question is worth more than the
# words separately.  Rare words are worth more than generic ones (see
# ``_token_idf`` below): "preflight" or "password" says far more about the
# question than "report" or "support".
_W_TITLE = 3.6
_W_TAG = 2.6
_W_QUESTION = 2.0
_W_ANSWER = 0.9
_W_PREFIX = 1.1
_W_PHRASE = 3.4
_W_CONTEXT = 2.8
_LENGTH_FLOOR = 4  # queries up to this many words are not length-penalised

# A phrase match over content words is graded by length: a two-word phrase
# such as "password protected" is real evidence, while a four-word overlap is
# very strong.  Stopwords are dropped before phrases are built, so a shared
# "my bank statement is" prefix no longer behaves like a distinctive phrase.
_PHRASE_BONUS = {2: 0.9, 3: 2.2, 4: 3.0, 5: 3.4}

# Some questions describe a concept that spans two word groups: a document
# password needs both a password-like word and a document to be about the PDF
# entry rather than about signing in.  These are deliberately small, reviewed
# product concepts, not exact question strings.
_INTENT_RULES: tuple[
    tuple[str, frozenset[str], frozenset[str], float, frozenset[str]], ...
] = (
    (
        "password-pdf",
        frozenset(
            "password protected locked encrypted unlock crack forgot forgotten unprotect decrypt protect".split()
        ),
        frozenset(
            "pdf document statement bank invoice excel spreadsheet word report file".split()
        ),
        6.0,
        frozenset(),
    ),
    (
        "where-data-lives",
        frozenset({"data"}),
        frozenset({"stop", "billing"}),
        2.5,
        frozenset(),
    ),
    (
        "not-accounting-software",
        frozenset(
            "efile file submit prepare calculate bookkeeping filing".split()
        ),
        frozenset(
            "gst gstn return tax balancesheet balance bookkeeping financial ledger accounting".split()
        ),
        4.0,
        frozenset(),
    ),
    # Filing / submitting a GST or tax return is not something the app does,
    # even when the return is named as GSTR-1 or GSTR-3B.
    (
        "not-accounting-software",
        frozenset({"efile", "submit"}),
        frozenset({"gstr", "gst", "gstn", "return", "tax"}),
        14.0,
        frozenset(),
    ),
    # Preparing or calculating a return: GSTR-9/9C stay with compliance-gaps.
    (
        "not-accounting-software",
        frozenset({"prepare", "calculate"}),
        frozenset({"gstr", "gst", "gstn", "return", "tax"}),
        12.0,
        frozenset({"9", "9c"}),
    ),
    # Reading or preparing a profit and loss account / balance sheet is the
    # accounting-software job the app explicitly does not do.  Named accounting
    # packages keep their own entries.
    (
        "not-accounting-software",
        frozenset({"read", "prepare", "make", "create", "generate", "calculate", "open"}),
        frozenset({"profit", "loss", "balancesheet", "financial"}),
        7.5,
        frozenset({"sap", "tally", "zoho", "9", "9c"}),
    ),
    # Preparing/making a trial balance (as opposed to reading a SAP trial
    # balance): the app does not prepare one, even when a package is named.
    (
        "not-accounting-software",
        frozenset({"prepare", "make", "create", "generate", "calculate"}),
        frozenset({"trial"}),
        12.0,
        frozenset({"sap", "9", "9c"}),
    ),
    # Uploading/pushing a return to the GST portal is filing, which the app
    # does not do.  Reading a downloaded GSTR file remains gst-returns.
    (
        "not-accounting-software",
        frozenset({"upload", "push", "send", "submit", "efile"}),
        frozenset({"portal", "gstn", "government"}),
        22.0,
        frozenset(),
    ),
    # Plan pricing questions should show the plan prices (plan-and-quota).
    # Only a price/cost/fee word produces "planprice", so a payment failure,
    # chargeback or invoice request that mentions a plan does not match here.
    (
        "plan-and-quota",
        frozenset({"subscription", "plan", "starter", "pro", "suite"}),
        frozenset({"planprice"}),
        10.0,
        frozenset(),
    ),
    # A payment problem (failed/charged twice/deducted but not active) is a
    # billing support question, even when it names a plan or subscription.
    (
        "billing",
        frozenset({"failed", "failure", "deducted", "deduct", "paid", "twice", "succeeded", "success", "active", "activated", "showing", "pending", "money", "stuck"}),
        frozenset({"billing", "plan", "subscription", "starter", "pro", "suite", "card", "money", "invoice"}),
        8.0,
        frozenset({"planprice"}),
    ),
    # Asking for a GST/tax invoice for a plan payment is billing, not the
    # sales/purchase invoice parsing entry.  Reading/extracting/formatting an
    # invoice stays on invoices.
    (
        "billing",
        frozenset({"gst", "tax"}),
        frozenset({"invoice"}),
        8.0,
        frozenset(
            "read reads extract extracts parse parses handle handles verify verifies check checks format formats scan scans ocr supplier customer purchase purchases sales cgst sgst igst gstin amount amounts total totals number numbers line lines page pages multi wrong missing round note notes reverse composition".split()
        ),
    ),
    # Sending or emailing a GSTR file to a person is delivery/sharing (the app
    # does not send email); uploading/pushing to the portal is filing above.
    (
        "delivery-and-sharing",
        frozenset({"gstr"}),
        frozenset({"send", "email", "share", "client", "attach", "whatsapp"}),
        8.0,
        frozenset({"portal", "gstn", "government"}),
    ),
    # A limit/quantity on the number of clients is about adding clients, not
    # file size or the file plan quota.  "does pro include unlimited clients"
    # has none of these context words and stays on plan-and-quota.
    (
        "adding-client",
        frozenset({"client"}),
        frozenset(
            "maximum limit number count quota many more add allowed allow manage have 100".split()
        ),
        8.0,
        frozenset(),
    ),
    # Reaching the 100-file monthly quota, as opposed to the 400-file batch
    # cap, folder limit or upload cap (those are scoped to upload-limits).
    (
        "plan-and-quota",
        frozenset({"100", "hit", "reach", "exceed"}),
        frozenset({"file", "document", "limit", "quota", "month", "plan", "usage"}),
        5.0,
        frozenset({"400", "folder", "upload", "batch", "size", "mb", "page", "pages"}),
    ),
    # 400 documents per folder import and folder/batch/upload size limits.
    (
        "upload-limits",
        frozenset({"400"}),
        frozenset(
            "file document limit quota folder batch upload happen hit reach exceed many".split()
        ),
        9.0,
        frozenset(),
    ),
    (
        "upload-limits",
        frozenset({"folder"}),
        frozenset(
            "limit cap maximum many file document happen hit reach exceed stored".split()
        ),
        8.0,
        frozenset(),
    ),
    (
        "upload-limits",
        frozenset({"batch"}),
        frozenset({"limit", "cap", "maximum", "many"}),
        7.0,
        frozenset(),
    ),
    (
        "upload-limits",
        frozenset({"upload"}),
        frozenset({"cap", "limit", "hit", "reach", "exceed", "maximum"}),
        8.0,
        frozenset(),
    ),
    # Staying signed in while offline is about the sign-in session length, not
    # about which features work offline.
    (
        "account-signin",
        frozenset({"sign", "signed", "login"}),
        frozenset({"offline", "long", "stay", "day", "days", "week", "expire", "duration", "last"}),
        7.0,
        frozenset(),
    ),
    # Payment-card storage questions are billing/privacy, not credit-card
    # statement reading.
    (
        "billing",
        frozenset({"card", "payment", "debit", "credit"}),
        frozenset({"stored", "store", "keep", "kept", "save", "saved", "safe", "secure", "detail", "app", "hold"}),
        8.0,
        frozenset(),
    ),
    # A PAN/GSTIN rejected or not validating: what the app actually checks.
    (
        "checks-and-validators",
        frozenset({"pan", "gstin", "hsn"}),
        frozenset(
            "rejected reject invalid validate validating validation verified verify portal checksum check checks error failing".split()
        ),
        8.0,
        frozenset(),
    ),
    # A salary bank/account statement is still a bank statement; the
    # salary-slips entry only covers slips/payroll registers.
    (
        "bank-statements",
        frozenset({"salary"}),
        frozenset({"bank", "account", "savings", "current"}),
        8.0,
        frozenset(),
    ),
    # Salary slips / payroll registers have no reader.  Require "slip"
    # (payslips and payroll registers normalise to salary slip); a bare
    # "salary" word must not hijack "salary bank statement".
    (
        "salary-slips-not-read",
        frozenset({"read", "scan", "upload", "parse", "extract", "open", "support", "handle", "accept"}),
        frozenset({"slip"}),
        8.0,
        frozenset(),
    ),
    # Cancelling a running import is an upload-workflow action.
    (
        "uploading-documents",
        frozenset({"cancel", "stop", "abort"}),
        frozenset({"upload", "running", "progress", "current", "active"}),
        5.0,
        frozenset(),
    ),
    # Sending a WhatsApp/email message from the app is a delivery question, not
    # a request to read or hand over stored data.
    (
        "delivery-and-sharing",
        frozenset({"whatsapp", "email", "sms", "print", "message"}),
        frozenset({"send", "share", "attach", "deliver", "app", "message", "workbook", "pack", "file", "export"}),
        5.0,
        frozenset(),
    ),
    # PAN / Aadhaar cards are not read as transaction documents.  Aadhaar is
    # distinctive on its own; for PAN require "card" so a generic "read credit
    # card" question never lands here.
    (
        "identity-cards",
        frozenset({"aadhaar", "aadhar"}),
        frozenset({"read", "scan", "upload", "parse", "extract", "open", "support", "handle", "accept", "card"}),
        8.0,
        frozenset(),
    ),
    (
        "identity-cards",
        frozenset({"pan"}),
        frozenset({"card"}),
        8.0,
        frozenset(),
    ),
    (
        "contact-human",
        frozenset({"account", "sign", "license", "subscription"}),
        frozenset({"desktop", "laptop", "computer", "pc", "device", "machine"}),
        8.0,
        frozenset(),
    ),
    (
        "cancel-refund-trial",
        frozenset(
            "cancel cancellation stop end ending ended terminate refund".split()
        ),
        frozenset(
            "plan pro starter subscription renewal renew monthly yearly annual trial".split()
        ),
        10.0,
        frozenset(),
    ),
    (
        "cancel-refund-trial",
        frozenset({"cancel", "refund"}),
        frozenset(
            "plan pro starter subscription renewal renew monthly yearly annual trial "
            "billing policy fee fees charge charges".split()
        ),
        10.0,
        frozenset(),
    ),
)

# A score at or above HIGH is answered plainly. Between MEDIUM and HIGH the
# answer is given with an invitation to refine. Below MEDIUM the caller must
# not pretend: it offers a human instead.
HIGH = 7.5
MEDIUM = 3.6


def normalise(text: str) -> str:
    """Lower-case, keep alphanumerics, apply the synonym table."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", str(text or "").lower())
    cleaned = " ".join(cleaned.split())
    for pattern, replacement in PHRASE_SYNONYMS:
        cleaned = re.sub(pattern, f" {replacement} ", cleaned)
    words: list[str] = []
    for word in cleaned.split():
        words.extend(SYNONYMS.get(word, word).split())
    return " ".join(words)


def _singular(word: str) -> str:
    """A conservative singular form: files -> file, boxes -> box, stories -> story."""
    if len(word) > 3 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith(("sses", "shes", "ches", "xes", "zes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
        return word[:-1]
    return word


def tokenise(text: str, *, keep_stopwords: bool = False) -> list[str]:
    """Content words, singularised enough for a knowledge-base match."""
    words = []
    for word in normalise(text).split():
        if not keep_stopwords and word in STOPWORDS:
            continue
        word = _singular(word)
        if word and word not in words:
            words.append(word)
    return words


def token_set(text: str, *, keep_stopwords: bool = False) -> set[str]:
    return set(tokenise(text, keep_stopwords=keep_stopwords))


def _ngrams(tokens: Sequence[str], min_words: int = 2, max_words: int = 5) -> set[str]:
    found: set[str] = set()
    for size in range(min_words, min(max_words, len(tokens)) + 1):
        for index in range(0, len(tokens) - size + 1):
            found.add(" ".join(tokens[index : index + size]))
    return found


def _phrases(text: str, min_words: int = 2, max_words: int = 5) -> set[str]:
    """Multi-word phrases over content words.

    Stopwords are removed first, so a shared "my bank statement is" opening is
    not a distinctive phrase; "password protected", "preflight report" and
    "two computers" are.
    """
    return _ngrams(tokenise(text), min_words=min_words, max_words=max_words)


_GENERIC_ACTIONS = frozenset(
    "match check read work use send file do open view see get make run start help "
    "support find show change update delete add book rename archive paying cancel".split()
)


class Entry:
    __slots__ = (
        "id",
        "title",
        "tags",
        "questions",
        "answer",
        "steps",
        "related",
        "source",
        "title_tokens",
        "tag_tokens",
        "question_tokens",
        "answer_tokens",
        "question_phrases",
        "all_tokens",
    )

    def __init__(self, raw: dict) -> None:
        self.id = str(raw["id"])
        self.title = str(raw["title"])
        self.tags = [str(tag) for tag in raw.get("tags") or []]
        self.questions = [str(q) for q in raw.get("questions") or []]
        self.answer = str(raw["answer"])
        self.steps = [str(step) for step in raw.get("steps") or []]
        self.related = [str(item) for item in raw.get("related") or []]
        self.source = str(raw.get("source") or "")
        self.title_tokens = token_set(self.title)
        self.tag_tokens = token_set(" ".join(self.tags))
        self.question_tokens = token_set(" ".join(self.questions))
        self.answer_tokens = token_set(self.answer)
        self.question_phrases = _phrases(self.title)
        for question in self.questions:
            self.question_phrases |= _phrases(question)
        for tag in self.tags:
            self.question_phrases |= _phrases(tag)
        self.all_tokens = (
            self.title_tokens
            | self.tag_tokens
            | self.question_tokens
            | self.answer_tokens
        )

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "answer": self.answer,
            "steps": list(self.steps),
            "related": list(self.related),
            "source": self.source,
        }


@lru_cache(maxsize=1)
def load_entries() -> tuple[Entry, ...]:
    """Read and validate the knowledge base once per process."""
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    entries = tuple(Entry(item) for item in raw.get("entries") or [])
    if not entries:
        raise ValueError("the support knowledge base is empty")
    seen: set[str] = set()
    for entry in entries:
        if entry.id in seen:
            raise ValueError(f"duplicate knowledge base id: {entry.id}")
        seen.add(entry.id)
        if not entry.answer.strip() or not entry.title.strip():
            raise ValueError(f"incomplete knowledge base entry: {entry.id}")
    return entries


@lru_cache(maxsize=1)
def entries_by_id() -> dict[str, Entry]:
    return {entry.id: entry for entry in load_entries()}


@lru_cache(maxsize=4096)
def _token_idf(token: str) -> float:
    """How rare a token is across the knowledge base (higher = more specific)."""
    entries = load_entries()
    df = sum(1 for entry in entries if token in entry.all_tokens)
    return math.log((len(entries) + 1) / (df + 0.5))


def _rarity(token: str, *, field: str = "title") -> float:
    """A small boost for specific words, gentler outside titles and tags.

    A word unique to one entry is strong evidence in a title or tag, but a
    word that happens to appear in one entry's example questions or prose
    should not outweigh the subject of the question.
    """
    idf = _token_idf(token)
    if field in ("title", "tag"):
        return max(1.0, 0.82 + 0.25 * idf)
    if field == "question":
        return max(1.0, 0.88 + 0.18 * idf)
    return max(1.0, 0.92 + 0.10 * idf)


def get(entry_id: str) -> Entry | None:
    return entries_by_id().get(str(entry_id or ""))


class Match:
    __slots__ = ("entry", "score", "confidence")

    def __init__(self, entry: Entry, score: float) -> None:
        self.entry = entry
        self.score = score
        self.confidence = "high" if score >= HIGH else "medium" if score >= MEDIUM else "low"

    def as_dict(self) -> dict:
        return {"id": self.entry.id, "score": round(self.score, 2), "confidence": self.confidence}


def _phrase_bonus(query_phrases: set[str], entry_phrases: set[str]) -> float:
    shared = query_phrases & entry_phrases
    if not shared:
        return 0.0
    longest = max(len(phrase.split()) for phrase in shared)
    return _PHRASE_BONUS.get(longest, max(_PHRASE_BONUS.values()))


def _score(entry: Entry, tokens: list[str], phrase_text: str, context_id: str | None) -> float:
    if not tokens:
        return 0.0
    score = 0.0
    strong = False
    strong_tokens: list[str] = []
    intent_matched = False
    for token in tokens:
        action = token in _GENERIC_ACTIONS
        if token in entry.title_tokens:
            score += _W_TITLE * _rarity(token, field="title") * (0.45 if action else 1.0)
            strong = True
            strong_tokens.append(token)
        elif token in entry.tag_tokens:
            score += _W_TAG * _rarity(token, field="tag") * (0.45 if action else 1.0)
            strong = True
            strong_tokens.append(token)
        elif token in entry.question_tokens:
            score += _W_QUESTION * _rarity(token, field="question") * (0.6 if action else 1.0)
            strong = True
            strong_tokens.append(token)
        elif token in entry.answer_tokens:
            score += _W_ANSWER * _rarity(token, field="answer") * (0.6 if action else 1.0)
        elif len(token) >= 5 and any(
            word.startswith(token) or token.startswith(word)
            for word in entry.title_tokens | entry.tag_tokens
        ):
            score += _W_PREFIX * _rarity(token, field="title") * (0.45 if action else 1.0)
            strong = True
    query_phrases = _phrases(phrase_text) if phrase_text else set()
    bonus = _phrase_bonus(query_phrases, entry.question_phrases)
    if bonus:
        score += bonus
        strong = True
    for entry_id, trigger, context, boost, exclude in _INTENT_RULES:
        if (
            entry.id == entry_id
            and not (exclude and any(token in exclude for token in tokens))
            and any(token in trigger for token in tokens)
            and any(token in context for token in tokens)
        ):
            score += boost
            strong = True
            intent_matched = True
    if context_id and entry.id == context_id:
        score += _W_CONTEXT
        strong = True
    # A question that only touches the prose of an answer ("who won the cricket
    # match" shares a word with a balance entry) has no evidence behind it.  Such
    # a match must fall below the medium threshold so the assistant says it does
    # not know instead of stretching an entry to fit.
    if not strong:
        score *= 0.34
    elif (
        not intent_matched
        and strong_tokens
        and all(token in _GENERIC_ACTIONS for token in strong_tokens)
    ):
        # Only an action verb matched ("book a tennis court for a match"): the
        # subject of the question is not in the entry at all.
        score *= 0.5
    # A single-word question that names a topic exactly ("tally",
    # "reconciliation") is a strong signal on its own.
    if len(tokens) == 1:
        if tokens[0] in entry.title_tokens:
            score += 4.0
        elif tokens[0] in entry.tag_tokens:
            score += 1.6
    # A long question does not deserve a bigger score than a short one that
    # names the same subject.
    if len(tokens) > _LENGTH_FLOOR:
        score *= math.sqrt(_LENGTH_FLOOR / len(tokens))
    return score


def find_exact(question: str) -> Entry | None:
    """The entry that lists this question word for word, if any."""
    normalised = normalise(question)
    if not normalised:
        return None
    for entry in load_entries():
        if any(normalised == normalise(listed) for listed in entry.questions):
            return entry
    return None


def search(
    question: str,
    *,
    context_id: str | None = None,
    limit: int = 3,
    extra_tokens: Iterable[str] = (),
) -> list[Match]:
    """Rank entries for a question. Empty input returns no matches."""
    original = normalise(question)
    tokens = tokenise(question)
    tokens.extend(token for token in extra_tokens if token not in tokens)
    if not original:
        return []
    # An exact listed question is the strongest evidence there is: the knowledge
    # base already says this is what the customer means, whether or not the
    # wording contains content words to rank ("who is this for", "how do i start").
    for entry in load_entries():
        if any(original == normalise(listed) for listed in entry.questions):
            return [Match(entry, HIGH)]
    if not tokens:
        return []
    scored = [
        Match(entry, _score(entry, tokens, original, context_id))
        for entry in load_entries()
    ]
    scored.sort(key=lambda match: (-match.score, len(match.entry.title_tokens), match.entry.id))
    scored = [match for match in scored if match.score > 0]
    return scored[: max(1, limit)]


def best(question: str, *, context_id: str | None = None) -> Match | None:
    matches = search(question, context_id=context_id, limit=1)
    return matches[0] if matches else None


# Starter questions shown in the chat window. They are answerable from the
# knowledge base, which is the point: a suggestion that fails is worse than no
# suggestion.
SUGGESTIONS: tuple[dict[str, str], ...] = (
    {"label": "How do I upload documents?", "question": "How do I upload documents?"},
    {"label": "Which formats are supported?", "question": "Which file formats are supported?"},
    {"label": "Can it read a scanned PDF?", "question": "Can it read a scanned PDF?"},
    {"label": "Why did my upload fail?", "question": "Why did my upload fail?"},
    {"label": "Where are my Excel results?", "question": "Where are my Excel files?"},
    {"label": "How does reconciliation work?", "question": "How does reconciliation work?"},
    {"label": "How many files in Starter?", "question": "How many files can I import in Starter?"},
    {"label": "Is this accounting software?", "question": "Is this accounting software?"},
    {"label": "Does it work without internet?", "question": "Does it work without internet?"},
    {"label": "Where can I see my usage?", "question": "Where can I see my usage?"},
)


def suggestions() -> list[dict[str, str]]:
    return [dict(item) for item in SUGGESTIONS]


def topic_titles() -> list[str]:
    return [entry.title for entry in load_entries()]
