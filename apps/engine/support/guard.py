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

import base64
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

# Shared shapes so detection (to warn the customer), redaction (before any
# remote call) and the secret check cannot drift apart.  GSTIN is checked
# before PAN because a GSTIN contains a PAN-shaped run in the middle.
_EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]{2,}\b")
_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b", re.IGNORECASE)
_JWT_RE = re.compile(
    r"\beyJ[A-Za-z0-9_\-]{2,}\.[A-Za-z0-9_\-]{2,}\.[A-Za-z0-9_\-]{2,}={0,2}(?![A-Za-z0-9_\-=])",
    re.IGNORECASE,
)
# A base64-like token: short padded tokens and mixed alphanumeric tokens are
# checked by decoding, while anything 40+ characters is treated as a blob.
_B64_CANDIDATE_RE = re.compile(
    r"(?<![A-Za-z0-9+/_=\-])[A-Za-z0-9+/_=\-]{8,}(?![A-Za-z0-9+/_=\-])"
)

# Common five-letter words/fragments that look like the letter part of a PAN
# when placed next to four digits ("sales 2024 q", "INVOICE2024A").  A real
# PAN letter block is an arbitrary code; these ordinary words are not masked.
_ORDINARY_ID_WORDS = frozenset(
    """
    about above after again agent ahead allow alone along among april asset audit
    avoid award batch began begin being below bench bills black block board books
    bring build built buyer calls cards carry cases cash cause cents check child
    choice clear click close cloud codes comes costs could count cover daily data
    dates dealt debit delay doing doubt draft drawn drive early eight email empty
    entry error every exact exist extra facts fails field files final find first
    fixed flash focus force forms found funds given gives grade grant great green
    group guard guide hands happy heard heart heavy hence hours house image imply
    index input issue items judge known label large later leads learn least leave
    legal level light limit lines links lists lives local logic lower lunch maker
    march match meant media might minor minus model money month motor moved names
    needs never night notes occur offer often order other ought owner pages paper
    parts party paste patch pause peace phase phone photo place plain plane plant
    plate point power press price print prior prize proof quick quite radio raise
    range rapid reach ready refer right reply rules sales saved scale scene scope
    score seems sense serve seven shall shape share sheet shift short shown sight
    since sixth sizes skill sleep small smart smile solid solve sorry sound space
    spare speak speed spend spent split spoke sport staff stage start state steps
    stock stone stood store story strip study stuff style taxes total units until
    upper usage users valid value voice rates april march ement ation tions ments
    ities ingly fully stand mount count umber lient endor eport redit
    hello world there their these those where which while white whole write wrong
    young years today house place great small large found think three water light
    night bring start never under first second these again still might every
    using based other offer order basis check claim class clear close could
    dated draft early filed final fixed force forms given gross items legal
    limit money monthly noted notes owing paid party piece prior ready refer
    round route shown since stock stone store taken terms total trade trial
    units until valid value vendor voucher invoice statement payment receipt
    salary journal ledger balance account number client report monthly yearly
    annual amount assess return filing taxes filed debit credit entry
    """.split()
)

# PAN: five letters, four digits, one letter.  Separated forms allow a single
# space/hyphen/underscore/dot between groups and case-insensitive letters.
# Contiguous forms also appear inside short prefixes/suffixes (refabcde1234f01),
# which the embedded pattern handles with a short-token limit.
_PAN_BOUNDARY_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?P<letters>[A-Za-z]{5})[ \t_.-]?(?P<digits>[0-9]{4})[ \t_.-]?(?P<last>[A-Za-z])"
    r"(?![A-Za-z0-9])"
)
_PAN_EMBEDDED_RE = re.compile(
    r"(?<![A-Za-z0-9])(?P<prefix>[A-Za-z0-9]{0,4})"
    r"(?P<core>[A-Za-z]{5}[0-9]{4}[A-Za-z])(?P<suffix>[A-Za-z0-9]{0,4})"
    r"(?![A-Za-z0-9])"
)
_PAN_CHAR_SPACED_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"([A-Za-z])[ \t_-]([A-Za-z])[ \t_-]([A-Za-z])[ \t_-]([A-Za-z])[ \t_-]([A-Za-z])"
    r"[ \t_-]([0-9])[ \t_-]([0-9])[ \t_-]([0-9])[ \t_-]([0-9])[ \t_-]([A-Za-z])"
    r"(?![A-Za-z0-9])"
)

# GSTIN: state digits, five PAN letters, four PAN digits, PAN check letter,
# entity digit, Z and checksum.  Separators are allowed only between the
# normal groups, not between every character, so ordinary sentences cannot
# form a GSTIN by accident.
_GSTIN_BOUNDARY_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?P<state>[0-9]{2})[ \t_-]?(?P<letters>[A-Za-z]{5})[ \t_-]?"
    r"(?P<digits>[0-9]{4})(?P<panlast>[A-Za-z])[ \t_-]?"
    r"(?P<tail>[0-9A-Za-z][Zz][0-9A-Za-z])(?![A-Za-z0-9])"
)
_GSTIN_EMBEDDED_RE = re.compile(
    r"(?<![A-Za-z0-9])(?P<prefix>[A-Za-z0-9]{0,4})"
    r"(?P<core>[0-9]{2}[A-Za-z]{5}[0-9]{4}[A-Za-z][0-9A-Za-z][Zz][0-9A-Za-z])"
    r"(?P<suffix>[A-Za-z0-9]{0,4})(?![A-Za-z0-9])"
)
_CARD_RE = re.compile(
    r"(?<!\d)(?:(?:\d{4}[ -]){3}\d{4}|\d{4}[ -]\d{6}[ -]\d{5})(?!\d)"
)
_AADHAAR_RE = re.compile(
    r"(?<![0-9])[0-9]{4}[ \t_.-]?[0-9]{4}[ \t_.-]?[0-9]{4}(?![0-9])"
)
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]\d{5}(?!\d)")
_LONG_NUMBER_RE = re.compile(r"\b\d{9,18}\b", re.ASCII)


def _ordinary_id_letters(letters: str) -> bool:
    return letters.lower() in _ORDINARY_ID_WORDS


def _pan_match_ok(match: re.Match[str]) -> bool:
    if "letters" in match.groupdict():
        letters = match.group("letters")
        full_run = letters
    elif "core" in match.groupdict():
        letters = match.group("core")[:5]
        full_run = match.group("prefix") + letters
    else:
        letters = "".join(match.group(i) for i in range(1, 6))
        full_run = letters
    return not _ordinary_id_letters(letters) and not _ordinary_id_letters(full_run)


def _gstin_match_ok(match: re.Match[str]) -> bool:
    if "letters" in match.groupdict():
        letters = match.group("letters")
        full_run = letters
    else:
        letters = match.group("core")[2:7]
        full_run = match.group("prefix") + letters
    return not _ordinary_id_letters(letters) and not _ordinary_id_letters(full_run)


def _redact_pan_whole(match: re.Match[str]) -> str:
    return "[PAN]" if _pan_match_ok(match) else match.group(0)


def _redact_pan_embedded(match: re.Match[str]) -> str:
    if not _pan_match_ok(match):
        return match.group(0)
    return match.group("prefix") + "[PAN]" + match.group("suffix")


def _redact_gstin_whole(match: re.Match[str]) -> str:
    return "[GSTIN]" if _gstin_match_ok(match) else match.group(0)


def _redact_gstin_embedded(match: re.Match[str]) -> str:
    if not _gstin_match_ok(match):
        return match.group(0)
    return match.group("prefix") + "[GSTIN]" + match.group("suffix")


def _is_base64_secret_token(token: str) -> bool:
    """True for a short base64-shaped token that decodes to readable text."""
    if len(token) < 8:
        return False
    body = token.rstrip("=")
    padding = len(token) - len(body)
    if not body or padding > 2 or "=" in body:
        return False
    translated = body.translate(str.maketrans("-_", "+/"))
    padded = translated + "=" * ((4 - len(translated) % 4) % 4)
    try:
        raw = base64.b64decode(padded, validate=True)
    except Exception:
        return False
    if len(raw) < 5:
        return False
    printable = sum(1 for byte in raw if 32 <= byte < 127 or byte in (9, 10, 13))
    if printable / len(raw) < 0.85:
        return False
    if padding:
        return True
    # Unpadded: ordinary long words should not be mistaken for base64.
    has_digit = any(ch.isdigit() for ch in body)
    has_alpha = any(ch.isalpha() for ch in body)
    has_upper = any(ch.isupper() for ch in body)
    has_lower = any(ch.islower() for ch in body)
    has_symbol = any(ch in "+/_-" for ch in body)
    return has_digit and has_alpha and (has_symbol or (has_upper and has_lower))


def _is_secret_b64_token(token: str) -> bool:
    return len(token) >= 40 or _is_base64_secret_token(token)


def _redact_base64(match: re.Match[str]) -> str:
    token = match.group(0)
    return "[secret]" if _is_secret_b64_token(token) else token


_REDACTIONS = (
    (_EMAIL_RE, "[email]"),
    (_KEY_RE, "[key]"),
    (_JWT_RE, "[token]"),
    (_B64_CANDIDATE_RE, _redact_base64),
    (_GSTIN_BOUNDARY_RE, _redact_gstin_whole),
    (_GSTIN_EMBEDDED_RE, _redact_gstin_embedded),
    (_PAN_BOUNDARY_RE, _redact_pan_whole),
    (_PAN_CHAR_SPACED_RE, _redact_pan_whole),
    (_PAN_EMBEDDED_RE, _redact_pan_embedded),
    (_CARD_RE, "[number]"),
    (_AADHAAR_RE, "[number]"),
    (_PHONE_RE, "[number]"),
    (_LONG_NUMBER_RE, "[number]"),
)

_PERSONAL = (
    ("email address", _EMAIL_RE),
    ("card-like number", _CARD_RE),
    ("Aadhaar-like number", _AADHAAR_RE),
    ("phone number", _PHONE_RE),
    ("long number", _LONG_NUMBER_RE),
)


def _has_pan(value: str) -> bool:
    for pattern in (_PAN_BOUNDARY_RE, _PAN_CHAR_SPACED_RE):
        if any(_pan_match_ok(match) for match in pattern.finditer(value)):
            return True
    return any(
        _pan_match_ok(match) for match in _PAN_EMBEDDED_RE.finditer(value)
    )


def _has_gstin(value: str) -> bool:
    for pattern in (_GSTIN_BOUNDARY_RE, _GSTIN_EMBEDDED_RE):
        if any(_gstin_match_ok(match) for match in pattern.finditer(value)):
            return True
    return False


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
    value = str(text or "")
    if _KEY_RE.search(value) or _JWT_RE.search(value):
        return True
    return any(
        _is_secret_b64_token(match.group(0))
        for match in _B64_CANDIDATE_RE.finditer(value)
    )


def personal_data_kinds(text: str) -> list[str]:
    """Names of the personal-data shapes found in the text (possibly empty)."""
    value = str(text or "")
    kinds: list[str] = []
    if _EMAIL_RE.search(value):
        kinds.append("email address")
    if _has_gstin(value):
        kinds.append("GSTIN")
    if _has_pan(value):
        kinds.append("PAN")
    for label, pattern in _PERSONAL[1:]:
        if pattern.search(value):
            kinds.append(label)
    return kinds


def redact(text: str) -> str:
    """Mask secrets and personal identifiers before any remote call.

    Covers emails, provider keys, JWTs, base64 secret blobs, GSTIN, PAN,
    card-like numbers, Aadhaar-like numbers, phone numbers and long digit runs.
    PAN, GSTIN and Aadhaar are also matched with spaces, hyphens or underscores
    between groups and when joined to surrounding underscores/alphanumerics.
    """
    value = str(text or "")
    for pattern, replacement in _REDACTIONS:
        if callable(replacement):
            value = pattern.sub(replacement, value)
        else:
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
