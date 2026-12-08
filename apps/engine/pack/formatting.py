"""Shared Excel formatting for customer-facing packs.

Phase 12 quality bar: Indian currency formatting where the document is
Indian, red negatives everywhere, hard guards so a huge import raises a
clear error instead of silently overflowing Excel's row limit.

Two more things live here because every pack needs them and they must behave
the same in all of them:

* ``plural`` — so a cover never says "1 row(s)";
* ``parse_date_value`` — so a register shows a real date, DD-MM-YYYY, and
  never invents one from a value it cannot read.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Excel's hard worksheet limit is 1,048,576 rows; leave the header row.
MAX_SHEET_ROWS = 1_048_575

# Indian lakh/crore grouping with ₹, mirroring the reconciliation report.
#
# Excel allows a condition in only the first two sections (a fourth section is
# rejected outright, and a section that is never reached cannot carry the
# minus). Measured against Excel 16:
#
# * each conditional section must carry exactly the digit groups its range
#   needs - the section for 1 lakh .. 1 crore holds three groups (##,##,##0),
#   so a value like 1,68,372 has no empty group and no stray leading comma;
# * a negative value is drawn with the section for its magnitude and Excel adds
#   the minus itself, so no section carries a literal '-' (writing one prints
#   "--₹1.00").
#
# ``1,00,00,000`` (1 crore and above) and ``₹99,999.00`` are unchanged by this.
INR_MONEY_FORMAT = (
    '[>=10000000]"₹"##\\,##\\,##\\,##0.00;'
    '[>=100000]"₹"##\\,##\\,##0.00;'
    '"₹"##,##0.00'
)
FOREIGN_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "¥", "AED": "AED ", "AUD": "A$"}


def currency_of_rows(rows: list[dict]) -> str | None:
    """The single currency used across rows, when every row agrees."""
    codes: set[str] = set()
    for row in rows or []:
        for key in ("currency_code", "currency"):
            value = row.get(key)
            if isinstance(value, str) and value.strip():
                codes.add(value.strip().upper())
        code = row.get("currency_code")
        if isinstance(code, str) and code.strip():
            codes.add(code.strip().upper())
    if not codes or codes - {"INR", ""} == set():
        return "INR" if codes else None
    if len(codes) == 1:
        return next(iter(codes))
    return None


def money_format(rows: list[dict]) -> str:
    """Number format string for a sheet's money columns.

    INR (or unmarked) data gets Indian lakh/crore grouping with the ₹ symbol;
    a consistent foreign currency gets its own symbol with standard grouping;
    mixed currencies stay neutral so nothing is mislabelled.
    """
    currency = currency_of_rows(rows)
    if currency in (None, "INR"):
        return INR_MONEY_FORMAT
    symbol = FOREIGN_SYMBOLS.get(currency)
    if not symbol:
        return "#,##0.00;[Red]-#,##0.00"
    return f'"{symbol}"#,##0.00;[Red]-"{symbol}"#,##0.00'


def guard_sheet_capacity(rows: list[dict], label: str) -> None:
    """Refuse to write more rows than Excel supports instead of truncating."""
    count = len(rows or [])
    if count > MAX_SHEET_ROWS:
        raise ValueError(
            f"{label} produced {count:,} rows. Excel supports at most "
            f"{MAX_SHEET_ROWS:,} data rows per sheet. Split the export into "
            "smaller periods and re-import."
        )


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    """``7 rows`` / ``1 row`` — never ``1 row(s)``.

    The plural is regular unless a caller supplies one ("entry"/"entries").
    """
    number = int(count or 0)
    word = singular if number == 1 else (plural_form or f"{singular}s")
    return f"{number:,} {word}"


# --- dates -----------------------------------------------------------------
# A register column is treated as a date column by its key, so the writer never
# has to guess from the value.
DATE_KEYS = frozenset(
    {
        "date",
        "invoice_date",
        "voucher_date",
        "document_date",
        "bill_date",
        "posting_date",
        "payment_date",
        "entry_date",
        "due_date",
        "baseline_date",
        "clearing_date",
        "value_date",
        "period_from",
        "period_to",
    }
)

_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$")
_DMY_SLASH = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_DMY_DASH = re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})$")
_DMY_DASHED_MONTH = re.compile(
    r"^(\d{1,2})[-/ ]([A-Za-z]{3,9})[-/ ](\d{4})$",
    re.IGNORECASE,
)
_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def parse_date_value(value) -> date | None:
    """A real date for a date-looking value, or ``None`` when it is not safe.

    Accepted:

    * a date or datetime object;
    * ISO ``YYYY-MM-DD`` (a time suffix is dropped);
    * ``DD/MM/YYYY`` — the Indian day-first convention, taken as written;
    * ``DD-MM-YYYY`` only when the day and month cannot be swapped;
    * ``12-Jul-2026`` / ``12 July 2026``.

    ``05-07-2026`` with dashes stays text: a wrong month on a GST invoice is
    worse than a string that still reads exactly as it was received.  Anything
    that matches no known shape is returned untouched by the caller.
    """
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None

    match = _ISO.match(text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
        except ValueError:
            return None

    # DD/MM/YYYY: day first, the way Indian source documents write a date.
    match = _DMY_SLASH.match(text)
    if match:
        day, month, year = (int(part) for part in match.groups())
        return _safe_date(year, month, day)

    # DD-MM-YYYY: only when the numbers force one reading.
    match = _DMY_DASH.match(text)
    if match:
        first, second, year = (int(part) for part in match.groups())
        day, month = _day_month(first, second)
        if day is None:
            return None
        return _safe_date(year, month, day)

    match = _DMY_DASHED_MONTH.match(text)
    if match:
        day = int(match.group(1))
        month = _MONTHS.get(match.group(2).lower()[:4]) or _MONTHS.get(
            match.group(2).lower()
        )
        if month is None:
            return None
        return _safe_date(int(match.group(3)), month, day)
    return None


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _day_month(first: int, second: int) -> tuple[int, int] | tuple[None, None]:
    """Resolve a day/month pair only when the answer cannot be swapped."""
    if first > 12 and second <= 12:
        return first, second
    if second > 12 and first <= 12:
        return second, first
    if first == second:
        return first, second
    return None, None


# --- what a cell actually draws --------------------------------------------
# A column only needs to be wide enough for the text Excel *renders*, and that
# text is the value run through its number format: ``"₹"#,##0.00`` turns the
# number 168372.5 into eleven characters, and ``₹1,68,372.50 (inferred)`` into
# twenty two.  Sizing a column from the number alone (or by eye) is how a money
# column ends up showing ``#####``.  These helpers reproduce the rendered text
# from the format string, so every writer can size its columns from the real
# content.

# Colours and conditional sections disappear from the drawn text.
_DIRECTIVE_RE = re.compile(r"\[(?:[<>!=][^\]]*|[A-Za-z][^\]]*)\]")
_MAX_RENDERED = 12_000  # a pathological format must never build a huge string


class _NumberSpec:
    """One section of a number format, split into what Excel draws around it."""

    __slots__ = ("prefix", "suffix", "pattern", "percent")

    def __init__(self, prefix: str = "", suffix: str = "", pattern: str = "", percent: bool = False):
        self.prefix = prefix
        self.suffix = suffix
        self.pattern = pattern
        self.percent = percent

    @property
    def decimals(self) -> int:
        if "." not in self.pattern:
            return 0
        return sum(1 for char in self.pattern.split(".", 1)[1] if char in "0#?")

    @property
    def min_integer_digits(self) -> int:
        return self.pattern.split(".", 1)[0].count("0")

    @property
    def grouping(self) -> str:
        commas = self.pattern.split(".", 1)[0].count(",")
        if not commas:
            return ""
        # Two or more comma groups is the Indian lakh/crore pattern
        # (##\,##\,##\,##0); one is plain thousands (#,##0).
        return "indian" if commas >= 2 else "thousands"


def _number_sections(number_format: str) -> list[str]:
    return str(number_format or "General").split(";")


#: ``[>=100000]`` / ``[<0]`` / ``[<>5]`` - a condition on the drawn magnitude.
_CONDITION_RE = re.compile(r"^\s*\[(<=|>=|<>|<|>|=)\s*(-?\d+(?:\.\d+)?)\s*\]")


def _section_condition(section: str) -> tuple[str, Decimal] | None:
    match = _CONDITION_RE.match(section or "")
    if not match:
        return None
    try:
        return match.group(1), Decimal(match.group(2))
    except InvalidOperation:  # pragma: no cover - defensive
        return None


def _condition_holds(condition: tuple[str, Decimal], value: Decimal) -> bool:
    operator, limit = condition
    if operator == ">=":
        return value >= limit
    if operator == "<=":
        return value <= limit
    if operator == "<":
        return value < limit
    if operator == ">":
        return value > limit
    if operator == "=":
        return value == limit
    return value != limit


def _choose_section(sections: list[str], value: Decimal) -> tuple[str, Decimal, str]:
    """Which section Excel draws *value* with, the value to draw, and any sign.

    Two different rules, and Excel's own behaviour is the authority here (it
    was measured against Excel 16 for this module):

    * **conditional sections** (``[>=100000]…``) are tested against the
      *magnitude*, the first match wins, and the section without a condition is
      the fallback. Excel adds the minus itself, so a literal ``-`` in such a
      section prints twice.
    * **plain sections** (``positive;negative;zero``) select on the sign, and
      the negative section carries its own sign or brackets.
    """
    conditions = [_section_condition(section) for section in sections]
    if any(condition is not None for condition in conditions):
        magnitude = abs(value)
        for section, condition in zip(sections, conditions):
            if condition is not None and _condition_holds(condition, magnitude):
                return section, magnitude, "-" if value < 0 else ""
        for section, condition in zip(reversed(sections), reversed(conditions)):
            if condition is None:
                return section, magnitude, "-" if value < 0 else ""
        return sections[-1], magnitude, "-" if value < 0 else ""
    if value < 0:
        if len(sections) > 1:
            return sections[1], -value, ""
        # A single-section format leaves the sign to Excel.
        return sections[0], -value, "-"
    if value == 0 and len(sections) > 2:
        return sections[2], value, ""
    return sections[0], value, ""


def _parse_number_section(section: str) -> _NumberSpec:
    text = _DIRECTIVE_RE.sub("", section)
    spec = _NumberSpec()
    prefix: list[str] = []
    suffix: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        literal: str | None
        if char == '"':
            end = text.find('"', index + 1)
            end = len(text) if end == -1 else end
            literal = text[index + 1 : end]
            index = end + 1
        elif char == "\\" and index + 1 < len(text):
            escaped = text[index + 1]
            index += 2
            if escaped in "0#?.,":
                # ``\,`` is how a numeric format spells "a thousands separator
                # here", so it belongs to the pattern like a bare ``,``.
                spec.pattern += escaped
                continue
            literal = escaped
        elif char in "_*" and index + 1 < len(text):
            # _x reserves a space, *x repeats a fill: neither adds a glyph.
            literal = ""
            index += 2
        elif char == "%":
            spec.percent = True
            literal = "%"
            index += 1
        elif char in "0#?.,":
            spec.pattern += char
            literal = None
            index += 1
        elif char in "Ee" and spec.pattern:
            # Scientific notation: the mantissa decides the width well enough.
            literal = None
            index += 1
        else:
            literal = char
            index += 1
        if literal is None:
            continue
        (suffix if spec.pattern else prefix).append(literal)
    spec.prefix = "".join(prefix)
    spec.suffix = "".join(suffix)
    return spec


def _indian_group(digits: str) -> str:
    """1,68,372 — the lakh/crore grouping Indian formats use."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    groups: list[str] = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join([*groups, tail])


def _draw_number(value: Decimal, spec: _NumberSpec) -> str:
    number = value
    if spec.percent:
        number = number * 100
    digits = spec.decimals
    number = number.quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    text = f"{number:.{digits}f}"
    integer, _, fraction = text.partition(".")
    if spec.grouping == "indian":
        integer = _indian_group(integer)
    elif spec.grouping == "thousands":
        integer = f"{int(integer):,}"
    if spec.min_integer_digits > len(integer.replace(",", "")):
        integer = "0" * (spec.min_integer_digits - len(integer.replace(",", ""))) + integer
    body = integer + (f".{fraction}" if digits else "")
    return f"{spec.prefix}{body}{spec.suffix}"


def _decimal_of(value) -> Decimal | None:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None


def _draw_date(value: date, number_format: str) -> str:
    upper = number_format.upper()
    if "DD" in upper and "MM" in upper and "Y" in upper:
        return value.strftime("%d-%m-%Y")
    if "YYYY" in upper and "MM" in upper and "DD" in upper:
        return value.strftime("%d-%m-%Y")
    return value.isoformat()


def render_cell_text(value, number_format: str = "General") -> str:
    """The text Excel draws in a cell holding *value* under *number_format*.

    Only what affects the width is reproduced: the literal parts of the format
    (symbols, ``" (inferred)"``, brackets), the number of decimal places, the
    grouping style and the sign.  A value Excel would draw as ``#####`` because
    its column is too narrow is measured here at its true width instead, which
    is why the negative sign is part of the measurement.
    """
    fmt = str(number_format or "General")
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (datetime, date)) and fmt != "General":
        return _draw_date(value, fmt)
    number = _decimal_of(value)
    if number is not None and fmt != "General":
        section, drawable, sign = _choose_section(_number_sections(fmt), number)
        if any(char in section for char in "0#?.,%"):
            drawn = _draw_number(drawable, _parse_number_section(section))
            return f"{sign}{drawn}"[:_MAX_RENDERED]
    text = str(value)
    if "\n" in text:
        return max(text.split("\n"), key=len)
    return text


def rendered_length(value, number_format: str = "General") -> int:
    """How many character widths *value* needs once its format is applied."""
    return len(render_cell_text(value, number_format))


def money_text(value) -> str:
    """A rupee amount written into a *text* cell: ``₹1,23,456.00``, ``-₹1,234.00``.

    For prose (an observation line, a working limit) where no number format can
    apply. Number cells are never turned into text: they keep the value and the
    format, so Excel can still add them up.
    """
    if value is None or value == "":
        return ""
    number = _decimal_of(value)
    if number is None:
        try:
            number = Decimal(str(value).strip())
        except (InvalidOperation, ValueError):
            return str(value)
    return render_cell_text(number, INR_MONEY_FORMAT)
