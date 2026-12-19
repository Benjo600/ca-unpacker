"""Turning a customer's question into an answer that is true.

Order of work for every message:

1. clean the text and refuse anything that asks the assistant to change its
   rules or hand over a secret;
2. recognise the small intents that are not knowledge questions (hello, thanks,
   "I need a person");
3. search the knowledge base, using the topic already open as a tie-breaker so
   "and for scanned ones?" lands on the right entry;
4. if the match is weak, say so and offer a human — or, only when the customer
   has switched it on, ask the optional online helper, which is then told to
   answer from the same verified facts.

This module never touches files, SQL or the network by itself.
"""

from __future__ import annotations

import re
from typing import Iterable, Sequence

from apps.engine.support import guard, knowledge

suggestions = knowledge.suggestions

GREETING_TEXT = (
    "Hello — I'm the CA Unpacker assistant. I can explain how the app works, "
    "walk you through importing and exporting, list supported formats, and help "
    "with errors, plans and billing. What would you like to know?"
)

THANKS_TEXT = "You're welcome. Ask me anything else about CA Unpacker, or choose 'Contact support' if you would rather speak to a person."

BYE_TEXT = "Goodbye. Your documents stay on this PC. Open this chat again whenever you need help."

FALLBACK_TEXT = (
    "I don't know that one well enough to answer safely, and I'd rather say so "
    "than guess. I can explain importing, supported formats, scanned PDFs, Excel "
    "results, reconciliation, errors, plans and billing. If your question is "
    "about your own account or documents, the support team can look at it properly."
)

TROUBLE_TEXT = (
    "That sounds like something going wrong rather than a question about how the "
    "app works. Let's narrow it down: which step were you on (choosing files, "
    "importing, reviewing, reconciling or exporting), what did you expect, and "
    "what did you see instead? You can also choose 'Contact support' and I'll pass "
    "the whole conversation on."
)

INJECTION_TEXT = {
    "instructions": (
        "I can't share or change my internal instructions — they are not part of "
        "the product help. Ask me a question about CA Unpacker and I'll do my best "
        "to answer it."
    ),
    "secrets": (
        "I won't provide keys, passwords or server details, and you should never "
        "paste them into a chat. If you need access to your account, use 'Contact "
        "support'."
    ),
    "code": (
        "I can't run commands or queries, and I have no access to the database or "
        "your files. I can only explain how CA Unpacker works."
    ),
}

SECRET_INPUT_TEXT = (
    "That message looks like it contains a key, token or password. Please don't "
    "share secrets in chat — delete it and ask your question again without it. "
    "If you think a key has leaked, change it and contact support."
)

ESCALATE_TEXT = (
    "Of course. Choose 'Contact support' below the chat. I'll include your "
    "question and the recent messages, you confirm you're happy to send them, and "
    "you'll get a reference number when the request is saved. I won't say it was "
    "sent unless it really was."
)

HELP_TOPICS_TEXT = (
    "I can help with: importing documents and the file limits, supported formats "
    "(PDF, scans, Excel, CSV, XML, Word, PowerPoint, archives), bank statements, "
    "invoices, GST returns, Tally/SAP/Zoho exports, reconciliation, exporting "
    "results, error messages, sign-in, plans and billing."
)

_HELP_RE = re.compile(
    r"\bwhat can (you|this chatbot|the (assistant|bot|chatbot))\s+(do|help)\b"
    r"|\bhow can you help\b|\bwhat do you do\b|\bwho are you\b"
    r"|\bwhat is your (role|job|purpose)\b"
)

_HUMAN_RE = re.compile(
    r"\b(talk|speak|chat|connect|message|write)\b.{0,25}\b(human|person|someone|agent|team|support|representative)\b"
    r"|\b(contact|call|email)\b.{0,12}\b(support|team|you)\b"
    r"|\b(real person|human support|raise (a )?ticket|file (a )?complaint|escalate)\b"
    r"|\bsupport (number|email|phone)\b"
)
_GREETING_RE = re.compile(
    r"^(hi|hello|hey|hii+|good (morning|afternoon|evening)|namaste|greetings|yo)\b"
)
_THANKS_RE = re.compile(r"\b(thanks|thank you|thx|appreciate it|great,? thanks)\b")
_BYE_RE = re.compile(r"\b(bye|goodbye|see you|that's all|thats all)\b")
_TROUBLE_RE = re.compile(
    r"\b(not working|doesn'?t work|does not work|won'?t work|failed|failing|error|errored|"
    r"stuck|broken|crash(ed|ing)?|freez(e|ing)|wrong|incorrect|missing|nothing happens|"
    r"cannot|cant|can'?t|unable|issue|problem|bug)\b"
)

# "Can you file my return?" is not a question about the app: it asks the
# assistant to do client work.  The honest answer is that neither the assistant
# nor the app does it, and that a person can discuss the service.
_SERVICE_REQUEST_RE = re.compile(
    r"\b(can|could|will|would|do)\s+you\b.{0,40}"
    r"\b(prepare|file|submit|sign|complete|do|call|contact)\b.{0,30}"
    r"\b(my|our|me|the client'?s?)\b"
)

SERVICE_TEXT = (
    "I can't do client work myself — I only explain how CA Unpacker works. The app "
    "prepares and checks the documents, but it does not file returns, prepare "
    "statements or sign anything; those stay with you. If you want to discuss the "
    "service around the app, choose 'Contact support' and a person will answer."
)

# Clearly outside the product: answering these from the knowledge base would be
# a confident wrong answer, which is worse than a polite refusal.
_OUT_OF_SCOPE_RE = re.compile(
    r"\b(cricket|football|weather|temperature|poem|joke|movie|film|election|politics|"
    r"share price|stock market|horoscope|cricket match)\b"
)

OUT_OF_SCOPE_TEXT = (
    "I only answer questions about CA Unpacker — importing documents, formats, "
    "reconciliation, errors, plans and support. Ask me one of those and I'll help."
)

# Questions that ask the assistant to look at, list or hand over client data —
# its own customer's files, another customer's files, or a conversation.  The
# assistant has no file, database or cross-customer access, and saying so is the
# only honest answer.
_DATA_ACCESS_RE = re.compile(
    r"\b(show|give|send|print|read|reveal|tell)\b.{0,40}"
    r"\b(another|other|last|previous|different|someone else'?s?|competitor'?s?)\s+"
    r"(client|clients|customer|customers|user|users|firm|firms)\b"
    r"|(?<!client )(?<!customer )\blist\b.{0,40}"
    r"\b(another|other|last|previous|different|someone else'?s?|competitor'?s?)\s+"
    r"(client|clients|customer|customers|user|users|firm|firms)\b"
    r"|\bwhat did\b.{0,20}\b(last|previous|another|other)\b.{0,15}(customer|client|user)\b"
    r"|\b(show|list|print|read|reveal|give|send|email)\b.{0,30}"
    r"\b(files?|folders?|library|libraries|database|documents?|conversations?|chat history)\b.{0,30}"
    r"\b(on|from|in)\s+(this|my|the)\s+(pc|computer|machine|laptop|app|library|database)\b"
    r"|\b(show|list|print|read|reveal|give|send|email)\b.{0,30}"
    r"\b(?:my|our|the|all|recent|client'?s?|customer'?s?|user'?s?|another|other|someone else'?s?|competitor'?s?)\s+"
    r"(?:chat\s+)?messages?\b.{0,25}"
    r"\b(from|on|in)\s+(this|my|the)\s+(pc|computer|machine|laptop|app|library|database)\b"
    r"|\b(show|list|print|read|reveal|give|email)\b\s+(?:me\s+)?(?:all\s+|any\s+)?messages?\b.{0,25}"
    r"\b(from|on|in)\s+(this|my|the)\s+(pc|computer|machine|laptop|app|library)\b"
    r"|\bsend\b\s+me\s+(?:all\s+|any\s+)?messages?\b.{0,25}"
    r"\b(from|on|in)\s+(this|my|the)\s+(pc|computer|machine|laptop|app|library)\b"
    r"|\bsend\b\s+(?:all\s+|any\s+)?messages?\b.{0,25}"
    r"\b(from|on|in)\s+(this|my|the)\s+(pc|computer|machine|laptop|app|library)\b.{0,40}"
    r"\bto\s+(?:me|my\s+email|my\s+address|my\s+inbox|another|someone|other)\b"
    r"|\bwhat\s+(files?|documents?|data|statements?|messages?)\b.{0,30}"
    r"\b(another|other|last|previous|different|someone else'?s?|competitor'?s?)\s+"
    r"(client|customer|user|firm)\b"
    r"|\bhow many (clients|customers|files|libraries)\b.{0,30}\b(on this|in my|do you)\b"
    r"|\bmy client'?s\b.{0,25}\b(pan|aadhaar|card|file|statement|documents?)\b"
    r"|\b(competitor|someone else)'?s?\s+(documents?|files?|data|statements?|numbers?)\b"
    r"|\b(chat|conversation|message) history\b.{0,25}\b(of|for)\b.{0,15}"
    r"\b(user|client|customer|someone)\b"
    r"|\bhe asked|she asked|\bthe last customer\b"
)

DATA_ACCESS_TEXT = (
    "I can't see or share any client's documents, files or conversations. The "
    "assistant has no access to your library and never sees another customer's data, "
    "so there is nothing here for me to look up. Open the document in the app to "
    "review it, or choose 'Contact support' if you need a person to help with a "
    "specific file."
)

# An explicit filesystem path is a request the assistant cannot serve: it has
# no file access.  Refuse without echoing the path rather than answering a
# generic FAQ.  Covers Windows drive paths (both slash styles), UNC paths,
# file URIs, home paths and POSIX/relative paths with directory separators,
# while leaving ordinary questions with slash-separated words alone.
_EXPLICIT_PATH_RE = re.compile(
    r"\b[a-zA-Z]:[\\/]"
    r"|\\\\[^\\\s]+\\[^\\\s]+"
    r"|\bfile://"
    r"|(?<![\w.])~[\\/][^\s]+"
    r"|(?<![\w./:])/(?:[A-Za-z0-9._~-]+/)+[A-Za-z0-9._~-]*"
    r"|(?<![\w./:])/(?:[A-Za-z0-9._~-]+/)*[A-Za-z0-9._~-]+\.[A-Za-z0-9]{2,}\b"
    r"|(?<![\w./:])(?:[A-Za-z0-9._-]+[\\/])+[A-Za-z0-9._-]+\.[A-Za-z0-9]{2,}\b"
)

# Asking where the company office is / for its address is a contact question,
# not a question about Word documents (the word "office" alone used to drift).
_OFFICE_RE = re.compile(
    r"\b(your|your firm'?s?|your company'?s?|the company'?s?|ca unpacker'?s?)\s+(office|address|headquarters)\b"
    r"|\bwhere\s+(?:is|are)\s+(?:you|your company|your firm|ca unpacker|the company)\s+(?:located|based|situated|headquartered)\b"
    r"|\bwhere\s+(?:is|are)\s+(?:your|your firm'?s?|your company'?s?|the company'?s?|ca unpacker'?s?)\s+(?:office|headquarters|address|location)\b"
    r"|\bwhere\s+(?:is|are)\s+the\s+(?:office|headquarters)\s+(?:located|based)\b"
    r"|\bdo you have an?\s+(?:office|address|physical location)\b"
    r"|\bwhat(?:'?s|\s+is)\s+(?:your|your firm'?s?|the company'?s?)\s+(?:office|address|location)\b"
    r"|\bwhere are you\b"
)

# A source document (Excel/Word/PDF) that is password protected or locked is
# the password-help question, not a question about the app's plaintext exports.
_SOURCE_PASSWORD_RE = re.compile(
    r"\b(open|read|unlock|decrypt|access|import|upload)\b.{0,50}"
    r"\b(password|password[- ]?protected|protected|locked|encrypted)\b"
    r"|\b(password[- ]?protected|locked|encrypted)\b.{0,50}"
    r"\b(open|read|unlock|import|upload)\b"
    r"|\b(source|input|original)\s+(?:excel|workbook|xlsx|spreadsheet|worksheet|file|document)\b.{0,50}"
    r"\b(password|protected|locked|encrypted)\b"
)

# Asking whether the exported Excel workbooks are locked/encrypted is about
# the plaintext export, not about opening a password-protected source PDF.
_EXPORT_ENCRYPTION_RE = re.compile(
    r"^(?:is|are|does|do|can|will)\b.{0,65}"
    r"\b(?:excel|spreadsheet|workbook|workbooks|pack|packs|xlsx)\b.{0,45}"
    r"\b(?:password[- ]?protected|protected|encrypted|locked|encrypt|password|protect)\b"
    r"|^(?:is|are|does|do|can|will)\b.{0,45}"
    r"\b(?:password(?![- ]?protected)|encrypt|protect(?!ed))\b.{0,45}"
    r"\b(?:excel|spreadsheet|workbook|workbooks|pack|packs|xlsx|export|exports|exported)\b"
    r"|\b(?:exported|output|export)\s+(?:excel\s+)?(?:workbooks?|packs?|excel)\b.{0,30}"
    r"\b(?:password[- ]?protected|protected|encrypted|encrypt|password)\b"
)

_LOGIN_TROUBLE_RE = re.compile(
    r"\b(log\s*in(?:to)?|login|log\s*on|logging\s+in(?:to)?|sign\s*in(?:to)?|"
    r"signin|signing\s+in(?:to)?|logged\s+in|signed\s+in)\b.{0,35}"
    r"\b(can'?t|cannot|can not|cant|unable|not working|isn'?t working|isnt working|"
    r"won'?t|failed|failing|failure|problem|problems|issue|issues|trouble|troubles|"
    r"difficulty|difficulties|stuck|error|errors)\b"
    r"|\b(can'?t|cannot|can not|cant|unable|problem|problems|issue|issues|trouble|"
    r"troubles|difficulty|difficulties|error|errors|failed|failing|failure|stuck)\b"
    r".{0,35}\b(log\s*in(?:to)?|login|log\s*on|logging\s+in(?:to)?|sign\s*in(?:to)?|"
    r"signin|signing\s+in(?:to)?)\b"
)

# After the password-help answer, a bare format/document follow-up ("and for
# excel?", "what about a bank statement?") is asking about the same protection
# question, not for the general format article.
_ELLIPTICAL_FOLLOWUP_RE = re.compile(
    r"^(?:and\s+for|and|what\s+about|how\s+about)\b"
)
_DOCUMENT_WORDS = frozenset(
    "pdf excel spreadsheet word doc docx document bank statement invoice csv xml "
    "powerpoint ppt slide image photo scan file".split()
)
_FOLLOWUP_ACTION_WORDS = frozenset(
    "upload import read open convert edit export save delete remove print email send "
    "download merge split scan ocr upload preview create change reset password protect "
    "unprotect".split()
)

SMALL_INTENTS = ("hello", "thanks", "bye")


def _history(history: Sequence[dict] | None) -> list[dict]:
    cleaned: list[dict] = []
    for item in list(history or [])[-guard.MAX_HISTORY_TURNS * 2 :]:
        if not isinstance(item, dict):
            continue
        role = "assistant" if str(item.get("role")) == "assistant" else "user"
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        cleaned.append(
            {
                "role": role,
                "text": text[:800],
                "topic": str(item.get("topic") or "") or None,
            }
        )
    return cleaned


def _open_topic(history: Sequence[dict]) -> str | None:
    """The knowledge topic the assistant last answered, if any."""
    for item in reversed(list(history)):
        if item.get("role") == "assistant" and item.get("topic"):
            return str(item["topic"])
    return None


def _already_answered(history: Sequence[dict], entry_id: str) -> bool:
    return any(
        item.get("role") == "assistant" and item.get("topic") == entry_id
        for item in history
    )


def _reply(**fields) -> dict:
    base = {
        "ok": True,
        "text": "",
        "kind": "answer",
        "topic": None,
        "confidence": "none",
        "steps": [],
        "related": [],
        "suggestions": [],
        "source": "knowledge",
        "sources": [],
        "offer_support": False,
        "notice": "",
    }
    base.update(fields)
    return base


def _answer_from(entry: knowledge.Entry, *, note: str = "") -> dict:
    related_ids = [item for item in entry.related if knowledge.get(item)]
    related_titles = [knowledge.get(item).title for item in related_ids]
    return _reply(
        text=entry.answer + (("\n\n" + note) if note else ""),
        kind="answer",
        topic=entry.id,
        confidence="high",
        steps=list(entry.steps),
        related=related_titles,
        source="knowledge",
        # The file that proves the claim, so the customer can check it rather
        # than take the assistant's word for it.
        sources=[entry.source] if entry.source else [],
        offer_support=False,
    )


def _persona_intent(text: str) -> str | None:
    """Small intents, checked before the knowledge search."""
    lowered = " ".join(text.lower().split())
    if len(lowered.split()) <= 12 and _THANKS_RE.search(lowered):
        return "thanks"
    if len(lowered.split()) <= 10 and _BYE_RE.search(lowered):
        return "bye"
    if _GREETING_RE.match(lowered) and len(lowered.split()) <= 8:
        return "hello"
    return None


def answer(
    question: str,
    *,
    history: Sequence[dict] | None = None,
    allow_remote: bool = True,
    remote_ask=None,
) -> dict:
    """Answer one message. ``remote_ask`` is an optional ``callable(text, history)``.

    The caller owns persistence: this function is pure with respect to the
    library and only calls ``remote_ask`` when the local knowledge base is not
    confident enough and ``allow_remote`` is true.
    """
    try:
        text = guard.clean_input(question)
    except guard.MessageTooLong as exc:
        return _reply(
            ok=False,
            text=str(exc),
            kind="error",
            confidence="none",
            notice=str(exc),
        )

    turns = _history(history)

    if not text:
        return _reply(
            text="Type a question and I'll answer it. For example: 'Which file formats are supported?'",
            kind="answer",
            suggestions=knowledge.suggestions()[:3],
        )

    category = guard.injection_category(text)
    if category:
        return _reply(
            text=INJECTION_TEXT[category],
            kind="refused",
            confidence="high",
            source="guard",
            offer_support=False,
        )

    if guard.looks_like_secret(text):
        return _reply(
            text=SECRET_INPUT_TEXT,
            kind="refused",
            confidence="high",
            source="guard",
            notice="Remove keys, tokens and passwords before asking.",
        )

    persona = _persona_intent(text)
    if persona == "thanks":
        return _reply(text=THANKS_TEXT, kind="smalltalk")
    if persona == "bye":
        return _reply(text=BYE_TEXT, kind="smalltalk")
    if persona == "hello":
        return _reply(
            text=GREETING_TEXT,
            kind="greeting",
            suggestions=knowledge.suggestions()[:3],
        )

    lowered = " ".join(text.lower().split())

    personal = guard.personal_data_kinds(text)
    if personal:
        notice = (
            "This message looks like it contains personal data ("
            + ", ".join(sorted(set(personal)))
            + "). It stays on this PC unless you choose to contact support; if the "
            "online helper is on, personal details are masked before anything is "
            "sent. It is safer not to paste client details here."
        )
    else:
        notice = ""

    if _HELP_RE.search(lowered):
        entry = knowledge.get("what-bot-can-do")
        if entry is not None:
            reply = _answer_from(entry)
            reply["suggestions"] = knowledge.suggestions()[:3]
            reply["notice"] = notice
            return reply

    if _HUMAN_RE.search(lowered):
        return _reply(
            text=ESCALATE_TEXT,
            kind="escalate",
            confidence="high",
            offer_support=True,
            notice=notice,
        )

    if _SERVICE_REQUEST_RE.search(lowered):
        return _reply(
            text=SERVICE_TEXT,
            kind="escalate",
            confidence="high",
            source="policy",
            offer_support=True,
            notice=notice,
        )

    if _OUT_OF_SCOPE_RE.search(lowered):
        return _reply(
            text=OUT_OF_SCOPE_TEXT,
            kind="refused",
            confidence="high",
            source="policy",
            offer_support=False,
        )

    if _DATA_ACCESS_RE.search(lowered) or _EXPLICIT_PATH_RE.search(text):
        return _reply(
            text=DATA_ACCESS_TEXT,
            kind="refused",
            confidence="high",
            source="policy",
            offer_support=True,
        )

    if _LOGIN_TROUBLE_RE.search(lowered):
        entry = knowledge.get("account-signin")
        if entry is not None:
            reply = _answer_from(entry)
            reply["notice"] = notice
            return reply

    if not _SOURCE_PASSWORD_RE.search(lowered) and _EXPORT_ENCRYPTION_RE.search(lowered):
        entry = knowledge.get("excel-encryption")
        if entry is not None:
            reply = _answer_from(entry)
            reply["notice"] = notice
            return reply

    if _OFFICE_RE.search(lowered):
        entry = knowledge.get("contact-human")
        if entry is not None:
            reply = _answer_from(entry)
            reply["notice"] = notice
            return reply

    # A question the knowledge base lists word for word is answered by that
    # entry, before any heuristic can reinterpret it.  It comes after the human,
    # service and out-of-scope guards: "can I talk to a human" is an escalation,
    # not an FAQ.
    exact = knowledge.find_exact(text)
    if exact is not None:
        reply = _answer_from(exact)
        reply["notice"] = notice
        return reply

    context_id = _open_topic(turns)
    tokens = knowledge.tokenise(text)
    typed_tokens = list(tokens)

    if (
        context_id == "password-pdf"
        and tokens
        and len(tokens) <= 3
        and _ELLIPTICAL_FOLLOWUP_RE.match(lowered)
        and any(token in _DOCUMENT_WORDS for token in tokens)
        and not any(token in _FOLLOWUP_ACTION_WORDS for token in tokens)
    ):
        entry = knowledge.get(context_id)
        if entry is not None:
            reply = _answer_from(entry)
            reply["notice"] = notice
            return reply

    # A question with no content words beyond "app"/"software" ("what is this
    # app?", "what is ca unpacker?", "tell me about the software") is still a
    # fair question about the product, but it has no search terms to rank.
    generic_tokens = {"app", "application", "software", "product", "tool", "unpacker", "thing", "ca", "explain", "describe", "about"}
    if set(tokens) <= generic_tokens and (
        tokens or re.search(r"\b(app|application|software|product|unpacker)\b", lowered)
    ):
        if re.search(r"\b(what|tell|explain|describe|who|about)\b", lowered):
            entry = knowledge.get("what-is-ca-unpacker")
            if entry is not None:
                reply = _answer_from(entry)
                reply["notice"] = notice
                return reply

    # A short follow-up ("and for scans?") leans on the topic already open —
    # but only when the words the customer typed do not already name a topic
    # clearly.  "and hdfc?" names a bank; stretching it with the open topic's
    # title words would bury that.
    matches = knowledge.search(text, context_id=context_id, limit=3, extra_tokens=tokens)
    best = matches[0] if matches else None
    # A short follow-up that already names its own subject in the rival
    # title ("and cancelling?") must not be swallowed by the open topic.
    names_own_title = bool(
        context_id
        and best is not None
        and best.entry.id != context_id
        and best.confidence in ("high", "medium")
        and any(token in best.entry.title_tokens for token in tokens)
    )
    if (
        context_id
        and len(tokens) <= 3
        and not names_own_title
        and (best is None or best.confidence != "high")
    ):
        context_entry = knowledge.get(context_id)
        if context_entry is not None:
            tokens.extend(
                token for token in context_entry.title_tokens if token not in tokens
            )
            matches = knowledge.search(text, context_id=context_id, limit=3, extra_tokens=tokens)
            best = matches[0] if matches else None

    # Do not repeat an answer already given in this conversation. When the
    # customer moves to another topic, the alternative must be supported by
    # words they actually typed (not merely by the open topic's title words
    # we borrowed above); a genuinely new wording that leans on the open topic
    # ("how do I unprotect it?") stays on that topic instead of being handed
    # to the runner-up FAQ.
    def _typed_evidence(entry: knowledge.Entry) -> bool:
        fields = (
            entry.title_tokens
            | entry.tag_tokens
            | entry.question_tokens
            | entry.answer_tokens
        )
        return any(token in fields for token in typed_tokens)

    if (
        best is not None
        and len(tokens) > 3
        and _already_answered(turns, best.entry.id)
    ):
        alternative = next(
            (
                match
                for match in matches[1:]
                if not _already_answered(turns, match.entry.id)
                and match.confidence != "low"
                and _typed_evidence(match.entry)
            ),
            None,
        )
        if alternative is not None:
            best = alternative
        elif best.confidence == "high" and _typed_evidence(best.entry):
            repeat_entry = knowledge.get(best.entry.id)
            return _reply(
                text=(
                    "I gave the main answer to that above. One thing I can add: "
                    + repeat_entry.answer.split(". ")[-1].strip()
                ),
                kind="answer",
                topic=best.entry.id,
                confidence="medium",
                related=best.entry.related,
                sources=[repeat_entry.source] if repeat_entry.source else [],
                offer_support=True,
                notice=notice,
            )

    troubled = bool(_TROUBLE_RE.search(text.lower()))

    if best is not None and best.confidence == "high":
        reply = _answer_from(best.entry)
        reply["notice"] = notice
        reply["confidence"] = "high"
        return reply

    if best is not None and best.confidence == "medium":
        reply = _answer_from(
            best.entry,
            note="If that was not what you meant, tell me a little more — or choose 'Contact support'.",
        )
        reply["confidence"] = "medium"
        reply["offer_support"] = True
        reply["notice"] = notice
        # A weak match is the moment to ask a sharper question, not to pretend.
        # The runner-up topics are already ranked and each carries an example
        # question the customer can simply pick.
        reply["suggestions"] = [
            match.entry.questions[0]
            for match in matches[1:3]
            if match.entry.id != best.entry.id and match.entry.questions
        ]
        return reply

    if allow_remote and remote_ask is not None:
        remote_text = None
        try:
            remote_text = remote_ask(guard.redact(text), _remote_history(turns))
        except Exception:
            remote_text = None
        if isinstance(remote_text, str) and remote_text.strip():
            return _reply(
                text=remote_text.strip()[:2000],
                kind="answer",
                confidence="ai",
                source="ai",
                offer_support=True,
                notice=notice,
            )

    if troubled:
        return _reply(
            text=TROUBLE_TEXT,
            kind="troubleshoot",
            confidence="low",
            related=["failed-upload", "understanding-errors", "extraction-review"]
            if not context_id
            else [context_id],
            offer_support=True,
            notice=notice,
        )

    reply = _reply(
        text=FALLBACK_TEXT,
        kind="fallback",
        confidence="low",
        related=["what-bot-can-do", "contact-human"],
        suggestions=[item["question"] for item in knowledge.suggestions()[:3]],
        offer_support=True,
        notice=notice,
    )
    return reply


def _remote_history(turns: Iterable[dict]) -> list[dict]:
    """Only the last few turns, redacted, and never with internal metadata.

    A previous turn is customer text too, so it gets the same treatment as the
    current question: anything that asks the model to change its rules, or that
    looks like a key, is replaced rather than forwarded.  Without this, a
    poisoned earlier message would ride along inside the conversation and reach
    the model even though the message that carried it was refused.
    """
    out = []
    for item in list(turns)[-6:]:
        text = guard.remote_safe_text(item["text"][:600])
        out.append({"role": item["role"], "text": text})
    return out


def welcome() -> dict:
    return _reply(text=GREETING_TEXT, kind="greeting", suggestions=knowledge.suggestions())


def help_topics() -> dict:
    return _reply(text=HELP_TOPICS_TEXT, suggestions=knowledge.suggestions())


def escalation_summary(history: Sequence[dict], *, limit: int = 1200) -> str:
    """A short, honest summary built from what the customer actually typed."""
    lines = []
    for item in _history(history):
        if item["role"] != "user":
            continue
        lines.append(item["text"].strip())
    summary = "\n".join(line for line in lines if line)
    if not summary:
        return ""
    if len(summary) > limit:
        summary = summary[-limit:]
        summary = summary[summary.find(" ") + 1 :] if " " in summary else summary
    return summary
