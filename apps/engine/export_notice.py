"""One-time notice when plaintext client exports leave the library folder.

Client packs and reconciliation exports are ordinary Excel/PDF files: they
carry client name, GSTIN and period and anyone who receives the file or can read
a shared/synced folder can open them. The app cannot password-protect those
formats reliably, so the first time a pack is written outside the library the
user is shown an explicit notice and must acknowledge it once for this profile.

The acknowledgement is stored in settings.json beside the library (no client
data, only a timestamp and the notice version). Until it is acknowledged the
notice remains pending across restarts.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from apps.engine.library import get_library_path
from apps.engine.settings import EXPORT_WARNING_SETTING, load_settings, save_settings

NOTICE_VERSION = 1
_ACKNOWLEDGED_AT = "export_notice_acknowledged_at"
_ACKNOWLEDGED_VERSION = "export_notice_version"
_PENDING = "export_notice_pending"
_PENDING_SINCE = "export_notice_pending_since"

TITLE = "Exports are plain files"
SUMMARY = (
    "Excel packs and PDF reports are saved as ordinary files, not encrypted. "
    "They include the client name, GSTIN and period."
)
POINTS = (
    "Anyone who can open or receive the file can read the client's figures.",
    "A shared, network or cloud-synced folder may copy exports off this PC.",
    "Keep exports in a private local folder, and share them only by a method you trust.",
    "Protected backups are separate and do not encrypt these exported copies.",
)


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def strip_extended_prefix(path: str | Path) -> str:
    """Drop Windows extended-length prefixes so paths compare normally."""
    text = str(path)
    if text.upper().startswith("\\\\?\\UNC\\"):
        return "\\\\" + text[8:]
    if text.startswith("\\\\?\\"):
        return text[4:]
    return text


def _inside_library(path: Path) -> bool:
    try:
        target = Path(strip_extended_prefix(path)).resolve()
        library = Path(strip_extended_prefix(get_library_path())).resolve()
        target.relative_to(library)
        return True
    except (OSError, ValueError):
        return False


def status() -> dict:
    """Current acknowledgement state without exposing file or client details."""
    settings = load_settings()
    acknowledged_at = str(settings.get(_ACKNOWLEDGED_AT) or "")
    acknowledged = bool(acknowledged_at)
    pending = bool(settings.get(_PENDING)) and not acknowledged
    return {
        "version": NOTICE_VERSION,
        "acknowledged": acknowledged,
        "acknowledged_at": acknowledged_at,
        "pending": pending,
        "pending_since": str(settings.get(_PENDING_SINCE) or "") if pending else "",
        "title": TITLE,
        "summary": SUMMARY,
        "points": list(POINTS),
    }


def note_export_written(path: str | Path) -> dict:
    """Record that a pack/report was written outside the library.

    Writing inside the private library does not trigger the notice. Once the
    notice is acknowledged no further pending state is recorded.
    """
    target = Path(path)
    if _inside_library(target):
        return {"outside_library": False, **status()}
    settings = load_settings()
    acknowledged_at = str(settings.get(_ACKNOWLEDGED_AT) or "")
    if acknowledged_at:
        return {"outside_library": True, **status()}
    if not settings.get(_PENDING):
        save_settings({_PENDING: True, _PENDING_SINCE: _stamp()})
    return {"outside_library": True, **status()}


def acknowledge(*, include_external_pack_warning: bool = False) -> dict:
    """Record the notice, including the pre-write guard only when shown together."""
    changes = {
        _ACKNOWLEDGED_AT: _stamp(),
        _ACKNOWLEDGED_VERSION: NOTICE_VERSION,
        _PENDING: False,
        _PENDING_SINCE: "",
    }
    if include_external_pack_warning:
        changes[EXPORT_WARNING_SETTING] = True
    save_settings(changes)
    return status()


__all__ = [
    "NOTICE_VERSION",
    "POINTS",
    "SUMMARY",
    "TITLE",
    "acknowledge",
    "note_export_written",
    "status",
    "strip_extended_prefix",
]
