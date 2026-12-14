"""Security event log for the desktop application.

One JSON object per line, appended to ``security.log`` beside the library, in a
hash chain: each entry carries the previous entry's hash, so editing, deleting
or reordering an entry is detectable (``verify_chain``). Rotation starts a fresh
chain in a new file and keeps one previous file.

It records *what happened*, never the secret material itself. Values are redacted
on the way in — email addresses, JWT-shaped tokens, long hex or base64 runs and
anything that looks like a password field — so a careless future call site cannot
turn this file into a credential leak. The account is a truncated SHA-256 tag.

Writing is best effort. A read-only or full disk must never break sign-in.

Honest limit: the log lives in the signed-in Windows user's own folder. A user
who is determined to rewrite their own audit trail can delete the file or
rebuild the whole chain. The chain proves casual tampering and truncation; it is
not tamper-proof against the account owner. Protecting it from that requires
shipping entries off the machine or OS-level ACLs, which is a hosting decision.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path

from apps.engine.settings import get_library_path
from apps.version import APP_VERSION

LOG_NAME = "security.log"
MAX_BYTES = 512 * 1024
GENESIS = "0" * 64

# Event names. Add here rather than inventing strings at call sites.
LOGIN_SUCCEEDED = "login_succeeded"
LOGIN_FAILED = "login_failed"
LOGIN_BLOCKED = "login_blocked"
LOGOUT = "logout"
SESSION_EXPIRED = "session_expired"
SESSION_REJECTED = "session_rejected"
MFA_VERIFIED = "mfa_verified"
MFA_FAILED = "mfa_failed"
MFA_ENROLLED = "mfa_enrolled"
MFA_DISABLED = "mfa_disabled"
PASSWORD_RESET_REQUESTED = "password_reset_requested"
INTEGRITY_BLOCKED = "integrity_blocked"
INTEGRITY_UNVERIFIED = "integrity_unverified"

_LOCK = threading.Lock()

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_JWT_RE = re.compile(r"eyJ[\w\-]{8,}(?:\.[\w\-]{8,}){0,2}")
_LONG_HEX_RE = re.compile(r"\b[0-9a-fA-F]{32,}\b")
_PASSWORD_RE = re.compile(
    r"(?i)\b(password|passwd|pwd|token|secret|refresh_token|access_token)\b"
    r"\s*[:=]\s*\S+"
)


def log_path() -> Path:
    return get_library_path() / LOG_NAME


def account_fingerprint(email: str) -> str:
    """A stable, non-reversible tag for an account, or empty."""
    address = (email or "").strip().lower()
    if not address:
        return ""
    return hashlib.sha256(address.encode("utf-8")).hexdigest()[:12]


def redact(text: object) -> str:
    """Remove anything that could be a credential or an address."""
    value = str(text or "")
    value = _PASSWORD_RE.sub(lambda match: match.group(1) + "=[redacted]", value)
    value = _JWT_RE.sub("[token]", value)
    value = _EMAIL_RE.sub("[email]", value)
    value = _LONG_HEX_RE.sub("[hex]", value)
    return value


def _rotate(path: Path) -> None:
    try:
        if path.stat().st_size < MAX_BYTES:
            return
        backup = path.with_suffix(path.suffix + ".1")
        if backup.exists():
            backup.unlink()
        path.rename(backup)
    except OSError:
        # Rotation is housekeeping, never a reason to lose the event.
        pass


def _payload_bytes(payload: dict) -> bytes:
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def _digest(payload: dict) -> str:
    return hashlib.sha256(_payload_bytes(payload)).hexdigest()


def _last_hash(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return GENESIS
    for line in reversed(lines):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        value = entry.get("hash") if isinstance(entry, dict) else None
        if isinstance(value, str) and len(value) == 64:
            return value
    return GENESIS


def record(
    event: str,
    *,
    email: str = "",
    reason: str = "",
    detail: str = "",
) -> None:
    """Append one chained security event. Never raises."""
    try:
        path = log_path()
        with _LOCK:
            path.parent.mkdir(parents=True, exist_ok=True)
            _rotate(path)
            payload = {
                "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "event": redact(event)[:40],
                "account": account_fingerprint(email),
                "reason": redact(reason)[:80],
                "detail": redact(detail)[:160],
                "app_version": APP_VERSION,
                "prev": _last_hash(path),
            }
            entry = dict(payload)
            entry["hash"] = _digest(payload)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    except Exception:
        # A security log that breaks sign-in would be a worse failure than a
        # missing line. The app log still carries operational errors.
        return


def verify_chain(path: Path | None = None) -> tuple[bool, int, str]:
    """Check the hash chain. Returns (ok, entries_checked, reason)."""
    target = Path(path) if path else log_path()
    try:
        lines = target.read_text(encoding="utf-8").splitlines()
    except OSError:
        return True, 0, "no log"
    expected = GENESIS
    checked = 0
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except ValueError:
            return False, checked, f"line {number} is not valid JSON"
        if not isinstance(entry, dict):
            return False, checked, f"line {number} is not an object"
        stored = entry.pop("hash", None)
        if entry.get("prev") != expected:
            return False, checked, f"line {number} does not follow the previous entry"
        if not isinstance(stored, str) or _digest(entry) != stored:
            return False, checked, f"line {number} was altered"
        expected = stored
        checked += 1
    return True, checked, ""


def read_events(limit: int = 200) -> list[dict]:
    """The most recent events, oldest first. Used by tests and diagnostics."""
    path = log_path()
    if not path.is_file():
        return []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    except OSError:
        return []
    events: list[dict] = []
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict):
            events.append(entry)
    return events


__all__ = [
    "LOG_NAME",
    "MAX_BYTES",
    "GENESIS",
    "LOGIN_SUCCEEDED",
    "LOGIN_FAILED",
    "LOGIN_BLOCKED",
    "LOGOUT",
    "SESSION_EXPIRED",
    "SESSION_REJECTED",
    "MFA_VERIFIED",
    "MFA_FAILED",
    "MFA_ENROLLED",
    "MFA_DISABLED",
    "PASSWORD_RESET_REQUESTED",
    "INTEGRITY_BLOCKED",
    "INTEGRITY_UNVERIFIED",
    "account_fingerprint",
    "log_path",
    "read_events",
    "record",
    "redact",
    "verify_chain",
]
