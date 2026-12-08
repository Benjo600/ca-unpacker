"""One clock for a pack: the local time it was written, everywhere.

A pack used to tell two times. Every workbook cover printed the machine's local
clock (``datetime.now()``), while ``pack_summary.json`` carried ``generation``,
a UTC timestamp with the timezone stripped - so the Reports list showed the UTC
wall clock as if it were local, five and a half hours behind for a firm in
India. Two times for one pack is a defect a CA spots immediately.

This module is the single source of that moment:

* :func:`local_now` - the canonical moment, timezone aware, in local time;
* :func:`display_stamp` - what a cover prints, ``DD-MM-YYYY HH:MM``;
* :func:`iso_local` - the same moment as an ISO string that keeps its offset,
  so a reader in another tool cannot mistake it for UTC;
* :func:`generation_token` - the stable token stored in ``pack_summary.json``;
* :func:`generation_aliases` - every token a stored pack may carry for one
  moment, so a pack written by an older build still matches its database row;
* :func:`read_stamp` - tolerant parsing for packs already on disk.

Nothing here reads the database or openpyxl, so the pipeline, the pack writers
and the pre-flight report can all import it without cost.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

DISPLAY_FORMAT = "%d-%m-%Y %H:%M"


def local_now() -> datetime:
    """The current moment, timezone aware, in this machine's local time."""
    return datetime.now().astimezone()


def as_local(value: datetime | None = None) -> datetime:
    """Return *value* in local time.

    A naive datetime is taken as UTC - the library stores every moment in UTC -
    and converted, which is what makes an old ``generation`` token and the pack
    row it belongs to agree.
    """
    if value is None:
        return local_now()
    if isinstance(value, date) and not isinstance(value, datetime):
        value = datetime(value.year, value.month, value.day)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone()


def display_stamp(value: datetime | None = None) -> str:
    """The cover stamp: local ``DD-MM-YYYY HH:MM``."""
    return as_local(value).strftime(DISPLAY_FORMAT)


def iso_local(value: datetime | None = None) -> str:
    """Local ISO 8601 with its offset, e.g. ``2026-12-08T20:17:00+05:30``."""
    return as_local(value).replace(microsecond=0).isoformat()


def generation_token(value: datetime | None = None) -> str:
    """The token stored as a pack's ``generation``.

    Local wall-clock time with no offset, the same shape earlier builds wrote
    for UTC, so a reader that simply parses the string sees the local time that
    is printed on the workbook covers.
    """
    return as_local(value).replace(tzinfo=None).isoformat(timespec="microseconds")


def generation_aliases(value: datetime | None = None) -> set[str]:
    """Every ``generation`` string one moment can have on disk.

    A pack written before the switch carries the UTC token; a pack written now
    carries the local one. Both name the same moment, so both must be accepted
    when a stored summary is matched against its database row.
    """
    moment = as_local(value)
    naive = moment.replace(tzinfo=None)
    utc_naive = moment.astimezone(timezone.utc).replace(tzinfo=None)
    aliases = {
        naive.isoformat(timespec="microseconds"),
        utc_naive.isoformat(timespec="microseconds"),
    }
    return {alias for alias in aliases if alias}


def read_stamp(text: object) -> datetime | None:
    """Parse a stored timestamp, old or new, into a local aware datetime.

    Accepts what a pack can carry: the ``generation`` token (naive, written in
    UTC by older builds), an ISO string with an offset, and the
    ``DD-MM-YYYY HH:MM`` display form. Returns ``None`` when the text is not a
    timestamp at all.

    A naive value is read as UTC, because that is what the older builds wrote
    and every summary that still needs this path predates ``generated_at``.
    Backwards compatibility matters more here than guessing a newer shape:
    a new summary carries ``generated_at`` with its offset and never lands on
    this branch.
    """
    if isinstance(text, datetime):
        return as_local(text)
    raw = str(text or "").strip()
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = datetime.strptime(raw, DISPLAY_FORMAT)
        except ValueError:
            return None
        return parsed.astimezone()
    return as_local(parsed)


def summary_stamp(summary: dict | None) -> str:
    """The canonical local ISO moment recorded in a ``pack_summary.json``.

    New summaries carry ``generated_at`` with its offset. Older ones only carry
    ``generation``; that is read back so a pack already on disk still reports a
    time. An empty string means the summary had nothing to say.
    """
    if not isinstance(summary, dict):
        return ""
    for key in ("generated_at", "generation"):
        moment = read_stamp(summary.get(key))
        if moment is not None:
            return moment.replace(microsecond=0).isoformat()
    return ""
