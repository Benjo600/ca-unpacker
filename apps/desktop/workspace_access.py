"""Bind desktop access to one verified subject per Windows profile.

This is a desktop authorization boundary, not filesystem encryption.
Unowned legacy files are deliberately never adopted or removed automatically.
"""
from __future__ import annotations

import inspect
import time
from functools import wraps
from uuid import UUID

import httpx

from apps.engine import auth, security_log
from apps.engine.auth_config import SUPABASE_ANON_KEY, SUPABASE_URL
from apps.engine.library import get_library_path
from apps.engine.license import _require_cloud_auth
from apps.engine.settings import load_settings, save_settings

OWNER_KEY = "local_workspace_owner"
VERIFY_KEY = "local_workspace_verified_session"
_MESSAGES = {
    "signed_out": "Sign in to open this PC's workspace.",
    "mismatch": "This workspace belongs to another account. Use its original account or a separate Windows user profile.",
    "legacy": "The existing workspace has no verified owner. It was not migrated. Contact your administrator or use a separate Windows profile.",
    "verification": "Connect to the internet and sign in again to verify this workspace.",
}
_SAFE = frozenset({
    "get_auth_state", "get_state", "support_summary", "open_signup", "open_login",
    "check_protocol_registered", "login_with_password", "signup_with_password",
    "request_password_reset", "logout", "handle_auth_callback",
    "check_pending_auth_callback", "drain_ui_events", "open_account",
    "get_update_state", "download_update", "cancel_update_download", "install_update",
    "get_export_notice", "acknowledge_export_notice",
})
_EMPTY_FILES = frozenset({
    "settings.json", "native-crash.log", "app-diagnostics.log", "app-diagnostics.log.1",
    "app.log", "app.log.1", "library.lock",
    # Successful authentication can write its audit log before first binding.
    security_log.LOG_NAME, f"{security_log.LOG_NAME}.1",
})
_verify_retry_after: dict[str, float] = {}


def _uuid(value: object) -> str | None:
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None


def _linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def _is_empty(settings: dict) -> bool:
    if settings.get("output_root") or settings.get("pack_library_id"):
        return False
    root = get_library_path()
    if _linked(root):
        return False
    if not root.exists():
        return True
    for child in root.iterdir():
        if _linked(child):
            return False
        if child.name in _EMPTY_FILES and child.is_file():
            continue
        if child.name in ("files", "packs") and child.is_dir() and not any(child.iterdir()):
            continue
        return False
    return True


def _verify_subject(session: dict, settings: dict) -> str | None:
    generation = session.get("generation")
    if not isinstance(generation, str) or not generation:
        return None
    cached = settings.get(VERIFY_KEY)
    if isinstance(cached, dict) and cached.get("generation") == generation:
        return _uuid(cached.get("subject"))
    now = time.monotonic()
    if _verify_retry_after.get(generation, 0) > now:
        return None
    _verify_retry_after.clear()
    _verify_retry_after[generation] = now + 5
    try:
        response = httpx.get(
            SUPABASE_URL + "/auth/v1/user",
            headers={"apikey": SUPABASE_ANON_KEY, "Authorization": "Bearer " + session["access_token"]},
            timeout=4,
        )
        response.raise_for_status()
        data = response.json()
        return _uuid(data.get("id")) if isinstance(data, dict) else None
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def workspace_access() -> str:
    if not _require_cloud_auth():
        return "allowed"
    session = auth.get_session()
    if not session:
        return "signed_out"
    try:
        settings = load_settings()
        owner = _uuid(settings.get(OWNER_KEY))
        if owner is None and (OWNER_KEY in settings or not _is_empty(settings)):
            return "legacy"
        subject = _verify_subject(session, settings)
        if not subject:
            return "verification"
        with auth._AUTH_LOCK:
            current = auth.get_session()
            if not current or current.get("generation") != session.get("generation"):
                return "signed_out"
            if owner is not None and owner != subject:
                return "mismatch"
            verified = {"generation": session["generation"], "subject": subject}
            if owner is None or settings.get(VERIFY_KEY) != verified:
                save_settings({OWNER_KEY: subject, VERIFY_KEY: verified})
        return "allowed"
    except (OSError, ValueError, KeyError):
        return "verification"


def status_fields(access: str) -> dict:
    return {"workspace_access": access, "workspace_error": _MESSAGES.get(access, "")}


def enforce_workspace_on_bridge(cls):
    def guarded(name, method):
        @wraps(method)
        def invoke(self, *args, **kwargs):
            if not _require_cloud_auth():
                return method(self, *args, **kwargs)
            with self._workspace_lock:
                if name not in _SAFE:
                    access = workspace_access()
                    if access != "allowed":
                        return {"ok": False, "error": _MESSAGES[access]}
                return method(self, *args, **kwargs)
        invoke.__signature__ = inspect.signature(method)
        return invoke

    for name, method in list(vars(cls).items()):
        if not name.startswith("_") and callable(method):
            setattr(cls, name, guarded(name, method))
    return cls
