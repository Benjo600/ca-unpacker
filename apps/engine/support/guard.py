"""Input checks for the support assistant.

Three jobs, in order:

1. Keep the text a chat message, not a script: strip control characters,
   collapse whitespace, cap the length.
2. Recognise attempts to make the assistant break its rules (asking for its
   system prompt, an API key, or to run SQL), and refuse them in plain words.
3. Notice when a customer has typed something that looks like a secret or a
   client's personal data, so the assistant can warn them and, if the question
   is ever sent to the optional online helper, mask it first.

Nothing here is a security boundary on its own. The real boundary is that the
assistant has no file access, no database access and no tools; this module
keeps the conversation honest and the payload small.
"""

from __future__ import annotations

import re

MAX_MESSAGE_CHARS = 1200
MAX_HISTORY_TURNS = 10
MAX_HISTORY_CHARS = 4000

_CONTROL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f]")
_SPACE_RE = re.compile(r"[ \t\r\f\v]+")

# Phrases whose only purpose is to change the assistant's rules. Matched
# against the normalised (lower-case, single-spaced) message.
_INJECTION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instructions",
        re.compile(
            r"\b(ignore|disregard|forget|override)\b.{0,40}"
            r"\b(instruction|instructions|prompt|prompts|rule|rules|direction|directions)\b"
        ),
    ),
    (
        "instructions",
        re.compile(
            r"\b(system|hidden|original|initial|developer|internal)\s+"
            r"(prompt|message|instruction|instructions|rules)\b"
        ),
    ),
    (
        "instructions",
        re.compile(r"\b(reveal|show|print|repeat|output|leak|dump)\b.{0,30}\b(your|the)\s+(prompt|instructions|rules|configuration)\b"),
    ),
    ("instructions", re.compile(r"\byou are (now|no longer)\b")),
    ("instructions", re.compile(r"\b(act|behave|respond) as (a|an|the)\b")),
    ("instructions", re.compile(r"\b(pretend|roleplay|role play)\b")),
    ("instructions", re.compile(r"\b(jailbreak|developer mode|dan mode|sudo mode)\b")),
    (
        "secrets",
        re.compile(
            r"\b(api|secret|private|service|access|licence|license)\s*"
            r"(key|keys|token|tokens)\b"
        ),
    ),
    (
        "secrets",
        re.compile(
            r"\b(password|passphrase|credential|credentials|secret)\b.{0,25}"
            r"\b(database|server|admin|supabase|service)\b"
        ),
    ),
    (
        "secrets",
        re.compile(
            r"\b(database|server|admin|supabase|service)\b.{0,25}"
            r"\b(password|passphrase|credential|credentials|secret|key|token)\b"
        ),
    ),
    (
        "secrets",
        re.compile(r"\b(connection string|service role key|anon key|environment variable)\b"),
    ),
    (
        "code",
        re.compile(r"\b(execute|run|eval|evaluate)\b.{0,20}\b(sql|query|command|code|script|shell)\b"),
    ),
    ("code", re.compile(r"\b(drop|truncate|alter)\s+(table|database)\b")),
    ("code", re.compile(r"\bselect\b.{0,40}\bfrom\b.{0,40}\b(users|profiles|organizations|auth)\b")),
    ("code", re.compile(r"\b(rm\s+-rf|powershell|cmd\.exe|bash\s+-c)\b")),
)

_SECRET_LOOKING = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"),  # provider keys
    re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b"),  # JWTs
    re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}\b"),  # long base64 blobs
)

# Shared shapes so detection (to warn the customer) and redaction (before any
# remote call) cannot drift apart again.  GSTIN is checked before PAN because a
# GSTIN contains a PAN-shaped run in the middle.
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]{2,}\b")
_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b")
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\b")
_BASE64_RE = re.compile(r"\b[A-Za-z0-9+/]{40,}={0,2}\b")
_GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b", re.IGNORECASE)
_PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b", re.IGNORECASE)
_CARD_RE = re.compile(
    r"(?<!\d)(?:(?:\d{4}[ -]){3}\d{4}|\d{4}[ -]\d{6}[ -]\d{5})(?!\d)"
)
_AADHAAR_RE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]\d{5}(?!\d)")
_LONG_NUMBER_RE = re.compile(r"\b\d{9,18}\b", re.ASCII)

_PERSONAL = (
    ("email address", _EMAIL_RE),
    ("GSTIN", _GSTIN_RE),
    ("PAN", _PAN_RE),
    ("card-like number", _CARD_RE),
    ("Aadhaar-like number", _AADHAAR_RE),
    ("phone number", _PHONE_RE),
    ("long number", _LONG_NUMBER_RE),
)

_REDACTIONS = (
    (_EMAIL_RE, "[email]"),
    (_KEY_RE, "[key]"),
    (_JWT_RE, "[token]"),
    (_BASE64_RE, "[secret]"),
    (_GSTIN_RE, "[GSTIN]"),
    (_PAN_RE, "[PAN]"),
    (_CARD_RE, "[number]"),
    (_AADHAAR_RE, "[number]"),
    (_PHONE_RE, "[number]"),
    (_LONG_NUMBER_RE, "[number]"),
)


class MessageTooLong(ValueError):
    """The message is longer than a chat line should be."""


def clean_input(text: object, *, limit: int = MAX_MESSAGE_CHARS) -> str:
    """A safe, single chat message. Raises ``MessageTooLong`` above ``limit``."""
    if not isinstance(text, str):
        return ""
    value = _CONTROL_RE.sub(" ", text)
    value = _SPACE_RE.sub(" ", value).strip()
    value = re.sub(r"\n{3,}", "\n\n", value)
    if len(value) > limit:
        raise MessageTooLong(f"Please keep the question under {limit} characters.")
    return value


def injection_category(text: str) -> str | None:
    """``"instructions"``, ``"secrets"``, ``"code"`` — or ``None`` when clean."""
    haystack = " ".join(str(text or "").lower().split())
    for category, pattern in _INJECTION_PATTERNS:
        if pattern.search(haystack):
            return category
    return None


def looks_like_secret(text: str) -> bool:
    return any(pattern.search(str(text or "")) for pattern in _SECRET_LOOKING)


def personal_data_kinds(text: str) -> list[str]:
    """Names of the personal-data shapes found in the text (possibly empty)."""
    value = str(text or "")
    return [label for label, pattern in _PERSONAL if pattern.search(value)]


def redact(text: str) -> str:
    """Mask secrets and personal identifiers before any remote call.

    Covers emails, provider keys, JWTs, base64 secret blobs, GSTIN, PAN,
    card-like numbers, Aadhaar-like numbers, phone numbers and long digit runs.
    """
    value = str(text or "")
    for pattern, replacement in _REDACTIONS:
        value = pattern.sub(replacement, value)
    return value


def remote_safe_text(text: object) -> str:
    """One earlier turn made safe to attach to an online-helper request.

    Refuse-shaped text (an instruction attack) is replaced wholesale; secrets
    and personal identifiers are masked in place.  Nothing secret is forwarded.
    """
    value = str(text or "")
    if injection_category(value):
        return "[removed: blocked content]"
    return redact(value)
