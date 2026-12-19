from __future__ import annotations

import base64
import hashlib
import json
import platform
import secrets
import sys
import threading
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any

from apps.engine.auth_config import (
    CA_UNPACKER_AUTH_URL,
    SUPABASE_ANON_KEY,
    SUPABASE_URL,
)
from apps.engine.license import STARTER_LIMIT, _QUOTA_MESSAGE
from apps.engine.settings import load_settings, save_settings
from apps.engine import security_log
from apps.version import APP_VERSION

# ``httpx`` and ``cryptography`` are imported inside the functions that talk to
# the network or open an encrypted token. A cold start on a signed-out machine
# never does either, and those two libraries are most of a second of import
# time, so the first paint must not pay for them.

OFFLINE_GRACE_DAYS = 7
_AUTH_LOCK = threading.RLock()
_REFRESH_LOCK = threading.Lock()
_USAGE_SYNC_LOCK = threading.RLock()
_SIGN_IN_AGAIN = "Your session ended. Sign in again before processing more files."

# "Keep me signed in" left unticked: the session lives in this process only, so
# restarting asks for the password again and no token ever reaches the disk.
_memory_session: dict | None = None

# Settings keys that belong to the login, not to client data. The wipe/Reset
# flow snapshots these so "Delete everything" clears the library without
# signing the user out.
_AUTH_SETTING_KEYS = (
    "auth_salt",
    "auth_access_token",
    "auth_access_token_enc",
    "auth_refresh_token_enc",
    "auth_email",
    "auth_generation",
    "auth_quota_cache",
    "auth_usage_outbox",
    "auth_pending_usage",
    "auth_session_created_at",
)

_BANNED_BODY_KEYS = frozenset(
    {
        "document",
        "documents",
        "pdf",
        "content",
        "payload",
        "invoice",
        "gstin",
        "rows",
        "file_path",
        "path",
        "data",
        "extracted",
        "transactions",
    }
)
_OFFLINE_EXPIRED = (
    "Connect to the internet to verify your plan before processing more files."
)
_SUSPENDED_MESSAGE = "Account suspended — contact support."
_INVALID_CREDENTIALS_MESSAGE = "Email or password is incorrect."
_EMAIL_TAKEN_MESSAGE = "An account with this email already exists. Log in instead."
_WEAK_PASSWORD_MESSAGE = "Password must be at least 6 characters."
_RATE_LIMITED_MESSAGE = "Too many attempts. Wait a minute and try again."
_NO_CONNECTION_MESSAGE = "Could not reach the server. Check your internet connection."
_HTTP_TIMEOUT = 12.0
_EXISTING_USER_HINTS = ("already registered", "already exists", "user_already_exists")
_WEAK_PASSWORD_HINTS = ("weak_password", "should be at least", "password is too short")

# --- Phase 2 session and sign-in limits -------------------------------------
# A token whose expiry is further away than this is not a token the auth server
# issued with the reviewed configuration. Treating it as expired forces a
# refresh, which the server must accept before the session is used again. This
# refuses a locally fabricated "valid for a year" token without trusting the
# JWT signature at all.
_MAX_ACCESS_TOKEN_LIFETIME_SECONDS = 24 * 3600
# Absolute lifetime of a saved sign-in, regardless of refresh-token rotation.
# "Keep me signed in" should not mean "signed in for ever" on a machine a
# colleague may later use.
SESSION_ABSOLUTE_DAYS = 30
# Local brute-force backoff: after this many definitive rejections, the app
# waits before trying the server again. It is defence in depth, not a
# replacement for the auth server's own rate limit.
LOCAL_FAILURE_LIMIT = 5
_LOCAL_BACKOFF_BASE_SECONDS = 15.0
_LOCAL_BACKOFF_MAX_SECONDS = 900.0
_LOCAL_BACKOFF_MEMORY_HOURS = 24
_THROTTLE_FILE = "login_throttle.json"
_FAILURE_LOCK = threading.Lock()


def _now() -> float:
    """Clock indirection so tests can move time without sleeping."""
    return time.time()


def _attempt_key(email: str) -> str:
    return hashlib.sha256((email or "").strip().lower().encode("utf-8")).hexdigest()


def _throttle_path():
    from apps.engine.settings import get_library_path

    return get_library_path() / _THROTTLE_FILE


def _load_failures() -> dict[str, dict]:
    """Attempt history survives a restart; stale accounts are forgotten."""
    import json

    try:
        data = json.loads(_throttle_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    now = _now()
    clean: dict[str, dict] = {}
    for key, entry in data.items():
        if not isinstance(entry, dict):
            continue
        try:
            seen = float(entry.get("seen", 0.0))
        except (TypeError, ValueError):
            continue
        if now - seen > _LOCAL_BACKOFF_MEMORY_HOURS * 3600:
            continue
        clean[str(key)[:64]] = entry
    return clean


def _save_failures(state: dict[str, dict]) -> None:
    import json
    import os

    try:
        path = _throttle_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        # Keep the file bounded even if many addresses were tried.
        if len(state) > 100:
            newest = sorted(
                state.items(), key=lambda item: float(item[1].get("seen", 0.0)),
                reverse=True,
            )[:100]
            state = dict(newest)
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(state, sort_keys=True), encoding="utf-8")
        os.replace(temp, path)
    except OSError:
        # No disk is not a reason to skip the in-process wait below.
        return


def _backoff_remaining(email: str) -> float:
    key = _attempt_key(email)
    with _FAILURE_LOCK:
        entry = _load_failures().get(key)
        if not entry:
            return 0.0
        return max(0.0, float(entry.get("next_at", 0.0)) - _now())


def _note_failure(email: str) -> None:
    key = _attempt_key(email)
    with _FAILURE_LOCK:
        state = _load_failures()
        entry = state.setdefault(key, {"count": 0.0, "next_at": 0.0, "seen": 0.0})
        entry["count"] = float(entry.get("count", 0.0)) + 1
        entry["seen"] = _now()
        if entry["count"] >= LOCAL_FAILURE_LIMIT:
            over = entry["count"] - LOCAL_FAILURE_LIMIT
            delay = min(
                _LOCAL_BACKOFF_BASE_SECONDS * (2 ** min(over, 6)),
                _LOCAL_BACKOFF_MAX_SECONDS,
            )
            entry["next_at"] = _now() + delay
        _save_failures(state)


def _clear_failures(email: str) -> None:
    with _FAILURE_LOCK:
        state = _load_failures()
        if state.pop(_attempt_key(email), None) is not None:
            _save_failures(state)


def reset_failure_state() -> None:
    """Tests and a successful sign-in use this to forget attempt history."""
    with _FAILURE_LOCK:
        try:
            _throttle_path().unlink()
        except OSError:
            pass

# Two-factor (authenticator app) messages. Every one of these is read by a CA
# on the sign-in screen, so each says what to do next and nothing else.
_MFA_DEFAULT_NAME = "Authenticator app"
_MFA_SIGN_IN_REQUIRED = "Sign in to manage two-factor authentication."
_MFA_START_AGAIN = (
    "Start signing in again, then enter the code from your authenticator app."
)
_MFA_CODE_REQUIRED = "Enter the 6-digit code from your authenticator app."
_MFA_WRONG_CODE = "That code was not accepted. Check the code and try again."
_MFA_EXPIRED_CODE = (
    "That code has expired. Use the current code from your authenticator app."
)
_MFA_SESSION_EXPIRED = "Your sign-in timed out. Sign in again."
_MFA_FACTOR_MISSING = "That authenticator app is no longer on this account."
_MFA_NEEDS_VERIFY = "Confirm a code from your authenticator app before changing it."
_MFA_TOO_MANY = (
    "You already have an authenticator app. Remove it before adding another."
)
_MFA_SETUP_FAILED = "The authenticator app could not be set up. Try again."


def device_fingerprint() -> str:
    parts = [
        platform.node(),
        platform.system(),
        platform.machine(),
        platform.processor() or "",
        str(uuid.getnode()),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def _fernet() -> Fernet:
    from cryptography.fernet import Fernet

    data = load_settings()
    salt = data.get("auth_salt")
    if not salt:
        salt = secrets.token_hex(16)
        save_settings({"auth_salt": salt})
    digest = hashlib.sha256(f"{device_fingerprint()}:{salt}".encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


_WINDOWS_TOKEN_PREFIX = "dpapi:"


def _encrypt_refresh_token(token: str) -> str:
    if sys.platform == "win32":
        from apps.engine.windows_secrets import protect

        try:
            return _WINDOWS_TOKEN_PREFIX + base64.b64encode(protect(token.encode("utf-8"))).decode("ascii")
        except OSError as exc:
            raise ValueError("Windows could not protect this sign-in session.") from exc
    # The old fingerprint+salt fallback stored its key beside the ciphertext;
    # it was obfuscation, not protection. Refuse new persistence off Windows
    # while still allowing legacy ciphertext to be read.
    raise ValueError("Protected local secret storage requires Windows DPAPI.")


def _decrypt_refresh_token(token_enc: str) -> str | None:
    return _decrypt_token(token_enc)


def _encrypt_access_token(token: str) -> str:
    return _encrypt_refresh_token(token)


def _decrypt_token(token_enc: str) -> str | None:
    if not token_enc:
        return None
    if token_enc.startswith(_WINDOWS_TOKEN_PREFIX):
        from apps.engine.windows_secrets import unprotect

        try:
            return unprotect(base64.b64decode(token_enc[len(_WINDOWS_TOKEN_PREFIX):], validate=True)).decode("utf-8")
        except (OSError, ValueError):
            return None
    from cryptography.fernet import InvalidToken

    try:
        return _fernet().decrypt(token_enc.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError):
        return None


def encrypt_for_storage(text: str) -> str:
    """Encrypt any secret for storage on this machine (DPAPI, user scope)."""

    return _encrypt_refresh_token(text)


def decrypt_from_storage(text_enc: str) -> str | None:
    return _decrypt_token(text_enc)


def _decrypt_and_upgrade(stored: str, key: str) -> str | None:
    value = _decrypt_token(stored)
    if value and sys.platform == "win32" and not stored.startswith(_WINDOWS_TOKEN_PREFIX):
        try:
            save_settings({key: _encrypt_refresh_token(value)})
        except (OSError, ValueError):
            return None
    return value


def _read_access_token(data: dict) -> str:
    """The access token, encrypted at rest. Older builds stored it in the clear.

    A plaintext value found on disk is re-encrypted in place, so an existing
    install upgrades itself on first read instead of staying exposed.
    """
    encrypted = str(data.get("auth_access_token_enc") or "").strip()
    if encrypted:
        return (_decrypt_and_upgrade(encrypted, "auth_access_token_enc") or "").strip()
    legacy = str(data.get("auth_access_token") or "").strip()
    if legacy:
        save_settings(
            {
                "auth_access_token": "",
                "auth_access_token_enc": _encrypt_access_token(legacy),
            }
        )
    return legacy


def _email_from_jwt(access_token: str) -> str | None:
    """The email claimed by an access token, for display only.

    The payload is read without checking a signature: tokens arrive through a
    deep link as well as from the server, so this value is a display hint, not
    evidence of who signed in.  Nothing is authorised by it — the account is
    whatever the server accepts the *tokens* against, and a forged token dies
    at the first quota call.
    """

    try:
        payload = access_token.split(".")[1]
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        email = data.get("email")
        return str(email) if email else None
    except Exception:
        return None


def _jwt_exp(access_token: str) -> float | None:
    try:
        payload = access_token.split(".")[1]
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        exp = data.get("exp")
        return float(exp) if exp is not None else None
    except Exception:
        return None


def _access_expired(access_token: str, leeway_seconds: int = 60) -> bool:
    exp = _jwt_exp(access_token)
    if exp is None:
        return True
    now = _now()
    if exp - now > _MAX_ACCESS_TOKEN_LIFETIME_SECONDS:
        # Implausible lifetime: not trusted, so a refresh is required.
        return True
    return now >= exp - leeway_seconds


def get_session() -> dict | None:
    global _memory_session
    with _AUTH_LOCK:
        if _memory_session is not None:
            session = dict(_memory_session)
            if _session_too_old(session.get("created_at")):
                _memory_session = None
                security_log.record(security_log.SESSION_EXPIRED, reason="absolute_age")
                return None
            return session
        session = _get_session_unlocked()
    if session is None:
        return None
    if _session_too_old(session.get("created_at")):
        with _AUTH_LOCK:
            _clear_session()
        security_log.record(security_log.SESSION_EXPIRED, email=session.get("email", ""),
                            reason="absolute_age")
        return None
    return session


def _session_too_old(created_at: object) -> bool:
    """A saved sign-in older than the absolute limit must not be reused."""
    if not created_at:
        return False
    try:
        stamp = float(created_at)
    except (TypeError, ValueError):
        return False
    return _now() - stamp > SESSION_ABSOLUTE_DAYS * 86400


def _get_session_unlocked() -> dict | None:
    data = load_settings()
    access = _read_access_token(data)
    refresh_enc = (data.get("auth_refresh_token_enc") or "").strip()
    refresh = _decrypt_and_upgrade(refresh_enc, "auth_refresh_token_enc")
    if not access or not refresh:
        return None
    generation = str(data.get("auth_generation") or "")
    if not generation:
        # Do not inherit an old, account-independent entitlement on upgrade.
        generation = uuid.uuid4().hex
        save_settings({"auth_generation": generation, "auth_quota_cache": {}})
    email = (data.get("auth_email") or "").strip() or _email_from_jwt(access)
    created_at = data.get("auth_session_created_at")
    if not created_at:
        # A session saved by an older build gets a start time now: nobody is
        # signed out by upgrading, and the limit applies from here on.
        created_at = _now()
        save_settings({"auth_session_created_at": created_at})
    return {
        "access_token": access,
        "refresh_token": refresh,
        "email": email,
        "generation": generation,
        "created_at": created_at,
    }


def _session_is_current(session: dict) -> bool:
    if session.get("ephemeral"):
        # An in-memory login has no saved generation to compare with; it is
        # current only while it is still the session this process holds.
        return session == _memory_session
    generation = session.get("generation")
    return bool(generation and generation == load_settings().get("auth_generation"))


def _clear_session() -> None:
    global _memory_session
    with _AUTH_LOCK:
        _memory_session = None
        save_settings(
            {
                "auth_access_token": "",
                "auth_access_token_enc": "",
                "auth_refresh_token_enc": "",
                "auth_email": "",
                "auth_generation": "",
                "auth_quota_cache": {},
            }
        )


_MFA_LOCK = threading.Lock()
_pending_mfa_login: dict[str, Any] | None = None


def _remember_pending_mfa(
    access: str, refresh: str, email: str, factor_id: str, remember: bool = True
) -> None:
    global _pending_mfa_login
    with _MFA_LOCK:
        _pending_mfa_login = {
            "access_token": access,
            "refresh_token": refresh,
            "email": email,
            "factor_id": factor_id,
            # The choice made on the sign-in screen has to survive the code
            # step, otherwise the second half of the login would always save.
            "remember": bool(remember),
        }


def _pending_mfa() -> dict[str, Any] | None:
    with _MFA_LOCK:
        pending = _pending_mfa_login
    return dict(pending) if pending else None


def _clear_pending_mfa() -> None:
    global _pending_mfa_login
    with _MFA_LOCK:
        _pending_mfa_login = None


def snapshot_auth_settings() -> dict:
    """Copy the login-related settings before the library folder is wiped."""
    with _AUTH_LOCK:
        data = load_settings()
        return {key: data[key] for key in _AUTH_SETTING_KEYS if key in data}


def restore_auth_settings(snapshot: dict) -> None:
    """Put the login back after a wipe, so Delete does not sign the user out."""
    if not isinstance(snapshot, dict):
        return
    payload = {
        key: value for key, value in snapshot.items() if key in _AUTH_SETTING_KEYS
    }
    if payload:
        with _AUTH_LOCK:
            save_settings(payload)


def login_via_tokens(
    access_token: str, refresh_token: str, remember: bool = True
) -> dict:
    global _memory_session
    access = (access_token or "").strip()
    refresh = (refresh_token or "").strip()
    if not access or not refresh:
        raise ValueError("Sign-in did not return a valid session.")
    email = _email_from_jwt(access) or ""
    with _AUTH_LOCK:
        if remember:
            _memory_session = None
            save_settings(
                {
                    "auth_access_token": "",
                    "auth_access_token_enc": _encrypt_access_token(access),
                    "auth_refresh_token_enc": _encrypt_refresh_token(refresh),
                    "auth_email": email,
                    "auth_generation": uuid.uuid4().hex,
                    "auth_session_created_at": _now(),
                    "auth_quota_cache": {},
                }
            )
        else:
            # Never written to disk, and any earlier saved login is cleared, so
            # "keep me signed in" unticked means a restart asks for the password.
            _memory_session = {
                "access_token": access,
                "refresh_token": refresh,
                "email": email,
                "generation": uuid.uuid4().hex,
                "ephemeral": True,
                "created_at": _now(),
            }
            save_settings(
                {
                    "auth_access_token": "",
                    "auth_access_token_enc": "",
                    "auth_refresh_token_enc": "",
                    "auth_email": "",
                    "auth_generation": "",
                    "auth_quota_cache": {},
                }
            )
    # A completed sign-in replaces any half-finished attempt.
    _clear_pending_mfa()
    _clear_failures(email)
    security_log.record(security_log.LOGIN_SUCCEEDED, email=email)
    return get_auth_state()


def sign_in_with_password(
    email: str, password: str, remember: bool = True
) -> dict:
    """Password sign-in, stopping at the second factor when one is enrolled.

    A password grant returns an AAL1 session. When the account has a verified
    authenticator app that is not a finished sign-in, so the session is held in
    memory and the caller is asked for the code instead. An account with no
    second factor signs in exactly as it always has.
    """
    address = (email or "").strip()
    secret = password or ""
    if not address or not secret:
        security_log.record(security_log.LOGIN_FAILED, email=address, reason="missing_fields")
        raise ValueError(_INVALID_CREDENTIALS_MESSAGE)
    remaining = _backoff_remaining(address)
    if remaining > 0:
        security_log.record(
            security_log.LOGIN_BLOCKED, email=address, reason="local_backoff",
            detail=f"wait {int(remaining)}s",
        )
        raise ValueError(_RATE_LIMITED_MESSAGE)
    _clear_pending_mfa()
    try:
        payload = _post_password_auth(
            "/auth/v1/token?grant_type=password",
            {"email": address, "password": secret},
        )
    except ValueError as exc:
        message = str(exc)
        if message == _INVALID_CREDENTIALS_MESSAGE:
            _note_failure(address)
            security_log.record(security_log.LOGIN_FAILED, email=address,
                                reason="invalid_credentials")
        elif message == _RATE_LIMITED_MESSAGE:
            security_log.record(security_log.LOGIN_BLOCKED, email=address,
                                reason="server_rate_limit")
        raise
    tokens = _session_tokens(payload)
    if tokens is None:
        raise ValueError(_INVALID_CREDENTIALS_MESSAGE)
    verified = [
        factor
        for factor in _sign_in_factors(payload, tokens[0])
        if factor["verified"]
    ]
    if not verified:
        return login_via_tokens(tokens[0], tokens[1], remember)
    _remember_pending_mfa(tokens[0], tokens[1], address, verified[0]["id"], remember)
    return {
        "signed_in": False,
        "mfa_required": True,
        "email": address,
        "factors": [
            {"id": factor["id"], "name": factor["name"]} for factor in verified
        ],
    }


def _sign_in_factors(payload: dict, access_token: str) -> list[dict[str, Any]]:
    """The account's authenticator factors, read with the new AAL1 token.

    GoTrue returns the user, factors included, in the password-grant response,
    which saves a round trip. A response that carries the user but leaves the
    factors out is read back from ``/auth/v1/user``. A failed read must never
    turn a correct password into an error, so it falls back to "no second
    factor" and the login behaves as it did before two-factor existed.
    """
    user = payload.get("user")
    if not isinstance(user, dict):
        # GoTrue always returns the user with the session. A response without
        # one cannot be read for factors, and guessing would either lock people
        # out or invent a second factor they never set up.
        return []
    if isinstance(user.get("factors"), list):
        return _factor_list(user["factors"])
    try:
        return _read_user_factors({"access_token": access_token})
    except Exception:
        return []


def sign_up_with_password(email: str, password: str) -> dict:
    address = (email or "").strip()
    secret = password or ""
    if not address:
        raise ValueError(_INVALID_CREDENTIALS_MESSAGE)
    if len(secret) < 6:
        raise ValueError(_WEAK_PASSWORD_MESSAGE)
    payload = _post_password_auth(
        "/auth/v1/signup",
        {"email": address, "password": secret},
        signup=True,
    )
    tokens = _session_tokens(payload)
    if tokens is None:
        return {
            "signed_in": False,
            "confirmation_required": True,
            "email": address,
        }
    state = login_via_tokens(tokens[0], tokens[1])
    state["confirmation_required"] = False
    return state


def send_password_reset(email: str) -> None:
    import httpx

    address = (email or "").strip()
    if not address:
        return None
    security_log.record(security_log.PASSWORD_RESET_REQUESTED, email=address)
    try:
        from urllib.parse import urlencode

        query = urlencode({"redirect_to": f"{CA_UNPACKER_AUTH_URL}/reset-password"})
        _post_auth(f"/auth/v1/recover?{query}", {"email": address})
    except httpx.RequestError:
        raise ValueError(_NO_CONNECTION_MESSAGE) from None
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise ValueError(_RATE_LIMITED_MESSAGE) from None
        if exc.response.status_code >= 500:
            raise ValueError(_NO_CONNECTION_MESSAGE) from None
        # Never reveal whether the address is registered.
    except ValueError:
        # Responses that are not actionable without knowing account membership.
        pass


def _session_tokens(payload: dict) -> tuple[str, str] | None:
    source: dict[str, Any] = payload
    nested = payload.get("session")
    if not payload.get("access_token") and isinstance(nested, dict):
        source = nested
    access = str(source.get("access_token") or "").strip()
    refresh = str(source.get("refresh_token") or "").strip()
    if not access or not refresh:
        return None
    return access, refresh


def _auth_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except Exception:
        return response.text or ""
    if not isinstance(payload, dict):
        return str(payload)
    fields = (
        "error_code",
        "error",
        "error_description",
        "code",
        "msg",
        "message",
    )
    parts = [str(payload.get(field)) for field in fields if payload.get(field)]
    return " ".join(parts)


def _password_auth_error(exc: httpx.HTTPStatusError, signup: bool) -> ValueError:
    status = exc.response.status_code
    detail = _auth_error_detail(exc.response).lower()
    if status == 429 or "rate limit" in detail or "over_email_send_rate" in detail:
        return ValueError(_RATE_LIMITED_MESSAGE)
    if any(hint in detail for hint in _EXISTING_USER_HINTS):
        return ValueError(_EMAIL_TAKEN_MESSAGE)
    if any(hint in detail for hint in _WEAK_PASSWORD_HINTS):
        return ValueError(_WEAK_PASSWORD_MESSAGE)
    if status == 422:
        return ValueError(_WEAK_PASSWORD_MESSAGE)
    if status == 400:
        if signup:
            return ValueError(_EMAIL_TAKEN_MESSAGE)
        return ValueError(_INVALID_CREDENTIALS_MESSAGE)
    return ValueError(_NO_CONNECTION_MESSAGE)


def _post_password_auth(path: str, body: dict[str, Any], signup: bool = False) -> dict:
    import httpx

    try:
        return _post_auth(path, body)
    except httpx.HTTPStatusError as exc:
        raise _password_auth_error(exc, signup) from None
    except httpx.RequestError:
        raise ValueError(_NO_CONNECTION_MESSAGE) from None


def login_with_password(email: str, password: str, remember: bool = True) -> dict:
    """Compatibility API used by the current desktop UI."""
    state = sign_in_with_password(email, password, remember)
    if state.get("mfa_required"):
        # There is no session yet, so quota and heartbeat have nothing to run
        # against; reporting the second factor is the whole answer.
        return state
    try:
        fetch_quota()
        send_heartbeat()
    except Exception:
        pass
    return state | get_auth_state()


def verify_mfa_code(code: str) -> dict:
    """Finish a sign-in that stopped for a second factor.

    The pending AAL1 session is kept until a code is accepted, so a mistyped
    code can simply be retyped. A wrong or expired code raises a sentence the
    sign-in screen can show as it is.
    """
    pending = _pending_mfa()
    if pending is None:
        raise ValueError(_MFA_START_AGAIN)
    digits = _clean_code(code)
    if not digits:
        raise ValueError(_MFA_CODE_REQUIRED)
    session = {
        "access_token": pending["access_token"],
        "refresh_token": pending["refresh_token"],
    }
    try:
        access, refresh = _challenge_and_verify(pending["factor_id"], digits, session)
    except ValueError as exc:
        security_log.record(security_log.MFA_FAILED, email=pending.get("email", ""),
                            reason="code_rejected")
        raise
    security_log.record(security_log.MFA_VERIFIED, email=pending.get("email", ""))
    remember = bool(pending.get("remember", True))
    _clear_pending_mfa()
    return login_via_tokens(access, refresh, remember)


def mfa_status() -> dict:
    """Whether a code is needed at sign-in, and which apps are enrolled."""
    session = get_session()
    if session is None:
        raise ValueError(_MFA_SIGN_IN_REQUIRED)
    factors = _read_user_factors(session)
    return {
        "enabled": any(factor["verified"] for factor in factors),
        "factors": factors,
    }


def mfa_enroll(friendly_name: str = _MFA_DEFAULT_NAME) -> dict:
    """Start enrolment; the caller shows ``qr_code`` and ``secret`` as given.

    ``qr_code`` is an SVG data URI meant for an <img> tag, passed through
    untouched so the UI never has to rebuild it.
    """
    session = get_session()
    if session is None:
        raise ValueError(_MFA_SIGN_IN_REQUIRED)
    name = (friendly_name or "").strip() or _MFA_DEFAULT_NAME
    status, payload = _auth_request(
        "POST",
        "/auth/v1/factors",
        {"factor_type": "totp", "friendly_name": name},
        session,
    )
    if status >= 400:
        raise _mfa_error(status, payload, enrolling=True)
    totp = payload.get("totp")
    totp = totp if isinstance(totp, dict) else {}
    factor_id = str(payload.get("id") or "").strip()
    secret = str(totp.get("secret") or "")
    if not factor_id or not secret:
        raise ValueError(_MFA_SETUP_FAILED)
    return {
        "factor_id": factor_id,
        "qr_code": str(totp.get("qr_code") or ""),
        "secret": secret,
        "uri": str(totp.get("uri") or ""),
    }


def mfa_enroll_confirm(factor_id: str, code: str) -> dict:
    """Prove the new authenticator works, then keep the upgraded session."""
    session = get_session()
    if session is None:
        raise ValueError(_MFA_SIGN_IN_REQUIRED)
    factor = str(factor_id or "").strip()
    if not factor:
        raise ValueError(_MFA_FACTOR_MISSING)
    digits = _clean_code(code)
    if not digits:
        raise ValueError(_MFA_CODE_REQUIRED)
    access, refresh = _challenge_and_verify(factor, digits, session)
    result = login_via_tokens(access, refresh)
    security_log.record(security_log.MFA_ENROLLED, email=session.get("email", ""))
    return result


def mfa_disable(factor_id: str) -> dict:
    """Remove an authenticator app, then report what is left."""
    session = get_session()
    if session is None:
        raise ValueError(_MFA_SIGN_IN_REQUIRED)
    factor = str(factor_id or "").strip()
    if not factor:
        raise ValueError(_MFA_FACTOR_MISSING)
    status, payload = _auth_request(
        "DELETE", f"/auth/v1/factors/{factor}", None, session
    )
    if status >= 400 and status != 404:
        # 404 means it is already gone, which is the outcome asked for.
        raise _mfa_error(status, payload)
    security_log.record(security_log.MFA_DISABLED, email=session.get("email", ""))
    return mfa_status()


def recovery_note() -> str:
    """Plain-English warning about the missing recovery codes. Never raises."""
    return (
        "Authenticator apps have no backup codes. If you lose the phone or remove "
        "the app, the way back in is to remove the authenticator from another "
        "device that is still signed in, or from the Supabase dashboard. Until it "
        "is removed you cannot sign in, so keep a second signed-in device."
    )


def _clean_code(code: str) -> str:
    """Six digits, minus the spaces a copied code is usually carrying."""
    return "".join(
        character for character in str(code or "") if not character.isspace()
    )


def _challenge_and_verify(
    factor_id: str, code: str, session: dict
) -> tuple[str, str]:
    """One TOTP challenge and its answer; returns the upgraded session tokens."""
    status, payload = _auth_request(
        "POST", f"/auth/v1/factors/{factor_id}/challenge", {}, session
    )
    if status >= 400:
        raise _mfa_error(status, payload)
    challenge_id = str(payload.get("id") or "").strip()
    if not challenge_id:
        raise ValueError(_MFA_SETUP_FAILED)
    status, payload = _auth_request(
        "POST",
        f"/auth/v1/factors/{factor_id}/verify",
        {"challenge_id": challenge_id, "code": code},
        session,
    )
    if status >= 400:
        raise _mfa_error(status, payload)
    tokens = _session_tokens(payload)
    if tokens is None:
        raise ValueError(_MFA_SETUP_FAILED)
    return tokens


def _read_user_factors(session: dict) -> list[dict[str, Any]]:
    status, payload = _auth_request("GET", "/auth/v1/user", None, session)
    if status >= 400:
        raise _mfa_error(status, payload)
    user = payload.get("user")
    user = user if isinstance(user, dict) else payload
    return _factor_list(user.get("factors"))


def _factor_list(raw: Any) -> list[dict[str, Any]]:
    """Keep only authenticator factors, in the fields this app reads."""
    factors: list[dict[str, Any]] = []
    if not isinstance(raw, list):
        return factors
    for factor in raw:
        if not isinstance(factor, dict):
            continue
        factor_id = str(factor.get("id") or "").strip()
        kind = (
            str(factor.get("factor_type") or factor.get("type") or "totp")
            .strip()
            .lower()
        )
        if not factor_id or kind != "totp":
            continue
        factors.append(
            {
                "id": factor_id,
                "name": str(factor.get("friendly_name") or _MFA_DEFAULT_NAME),
                "verified": str(factor.get("status") or "").strip().lower()
                == "verified",
            }
        )
    return factors


def _mfa_error_detail(payload: dict) -> str:
    fields = ("error_code", "error", "error_description", "code", "msg", "message")
    return " ".join(str(payload[field]) for field in fields if payload.get(field))


def _mfa_error(status: int, payload: dict, enrolling: bool = False) -> ValueError:
    """Turn a GoTrue MFA rejection into one sentence a person can act on."""
    detail = _mfa_error_detail(payload).lower()
    if status == 429 or "rate limit" in detail:
        return ValueError(_RATE_LIMITED_MESSAGE)
    if "suspend" in detail:
        return ValueError(_SUSPENDED_MESSAGE)
    if status == 404 or "not found" in detail or "factor_not_found" in detail:
        return ValueError(_MFA_FACTOR_MISSING)
    if enrolling:
        if "too_many" in detail or "already" in detail:
            return ValueError(_MFA_TOO_MANY)
        if status in (400, 403, 409, 422):
            return ValueError(_MFA_SETUP_FAILED)
        return ValueError(_NO_CONNECTION_MESSAGE)
    if status == 401:
        return ValueError(_MFA_SESSION_EXPIRED)
    if "aal" in detail or "assurance" in detail:
        return ValueError(_MFA_NEEDS_VERIFY)
    if "expire" in detail:
        return ValueError(_MFA_EXPIRED_CODE)
    if status in (400, 403, 409, 422):
        return ValueError(_MFA_WRONG_CODE)
    return ValueError(_NO_CONNECTION_MESSAGE)


def logout() -> None:
    _clear_pending_mfa()
    from apps.engine.pdf_passwords import clear_all_passwords

    clear_all_passwords()
    with _AUTH_LOCK:
        session = get_session()
        _clear_session()
    security_log.record(security_log.LOGOUT, email=(session or {}).get("email", ""))
    if session and _network_available():
        try:
            _post_auth(
                "/auth/v1/logout?scope=local",
                {"refresh_token": session["refresh_token"]},
                session=session,
            )
        except Exception:
            # Revoking server-side is best effort. A rejected or expired token
            # (403 raises ValueError, not HTTPError) must never strand the user
            # signed in locally, so the session is cleared either way.
            pass


def refresh_session(expected: dict | None = None) -> dict | None:
    """Single-flight refresh. A late server response must not resurrect an old login."""
    with _REFRESH_LOCK:
        return _refresh_session(expected)


def _refresh_session(expected: dict | None) -> dict | None:
    """Refresh the stored session only when the access token is expiring.

    A failed refresh must almost never destroy the saved login: a dropped
    connection or a server hiccup is not proof the account is invalid, and
    logging the CA out on every hiccup is exactly what they complain about.
    The session is cleared only when the server explicitly rejects the
    refresh token (revoked / reused / invalid), or when the user logs out.
    """
    import httpx

    session = get_session()
    if session is None or (expected is not None and session.get("generation") != expected.get("generation")):
        return None
    # A caller may already have received a definitive 401 before the local
    # expiry timer. Don't retry the same rejected token in that case.
    force = expected is not None and session["access_token"] == expected["access_token"]
    if not force and not _access_expired(session["access_token"]):
        return session
    if not _network_available():
        # Processing already runs on the offline grace timer until the next
        # successful refresh; signing out here would be a false positive.
        return session
    try:
        payload = _post_auth(
            "/auth/v1/token?grant_type=refresh_token",
            {"refresh_token": session["refresh_token"]},
        )
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code in (400, 401):
            # Supabase answers an invalid / revoked / reused refresh token
            # with 400 invalid_grant. Only then is signing out correct — and
            # only if this process did not rotate the token itself.
            with _AUTH_LOCK:
                current = get_session()
                # 400 means "that token was already used": when the stored
                # session has since moved on, this caller lost a rotation race
                # and adopts the winner. A 401 (expired/revoked) is a real
                # rejection, and a session saved in the meantime stands.
                if (
                    exc.response.status_code == 400
                    and current is not None
                    and current["refresh_token"] != session["refresh_token"]
                ):
                    return current
                if _session_is_current(session):
                    _clear_session()
            return None
        # 429 and 5xx are server trouble — keep the session and let quota
        # callers fall back to the offline grace path.
        return session
    except httpx.HTTPError:
        # Network broke mid-refresh. The rotation may or may not have landed
        # server-side; keeping the local session is the safer answer, and
        # Supabase's refresh-token reuse window covers the retry.
        return session
    access = str(payload.get("access_token") or "").strip()
    refresh = str(payload.get("refresh_token") or session["refresh_token"]).strip()
    with _AUTH_LOCK:
        if not _session_is_current(session):
            return None
        if not access:
            _clear_session()
            return None
        email = _email_from_jwt(access) or session.get("email") or ""
        global _memory_session
        if session.get("ephemeral") and _memory_session is not None:
            # Keep an unticked "keep me signed in" session off the disk.
            _memory_session = {
                "access_token": access,
                "refresh_token": refresh,
                "email": email,
                "generation": session.get("generation") or uuid.uuid4().hex,
                "ephemeral": True,
            }
            return get_session()
        save_settings(
            {
                "auth_access_token": "",
                "auth_access_token_enc": _encrypt_access_token(access),
                "auth_refresh_token_enc": _encrypt_refresh_token(refresh),
                "auth_email": email,
            }
        )
        return get_session()


def call_authenticated_function(name: str, body: dict[str, Any]) -> dict:
    """Call a Supabase Edge Function as the signed-in user.

    An expired access token is refreshed once and the call retried. Tokens are
    never logged. Document keys are still rejected by ``_call_function``.
    """

    session = get_session()
    if session is None:
        raise ValueError("Sign in to check for updates.")
    try:
        return _call_function(name, body, session)
    except _InvalidSession:
        raise ValueError("Sign in again to check for updates.") from None


class _InvalidSession(ValueError):
    pass


class _SuspendedSession(ValueError):
    pass


def _validated_paid_through(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return value if parsed.year >= 2000 and parsed.isoformat() == value else None


def _paid_through_notice(value: Any, *, today: date | None = None, stale: bool = False) -> str | None:
    paid_through = _validated_paid_through(value)
    if not paid_through:
        return None
    days = (date.fromisoformat(paid_through) - (today or datetime.now(timezone.utc).date())).days
    if days > 7:
        return None
    if stale:
        return f"Last saved paid-through date: {paid_through} (UTC). Connect to check for renewal."
    if days < 0:
        return f"Your recorded plan term ended on {paid_through} (UTC). Contact support about renewal."
    if days == 0:
        return f"Your recorded plan term ends today ({paid_through}, UTC)."
    unit = "day" if days == 1 else "days"
    return f"Your recorded plan term ends in {days} {unit} ({paid_through}, UTC)."


def _save_current_quota(session: dict, cache: dict) -> dict:
    with _AUTH_LOCK:
        if not _session_is_current(session):
            raise _InvalidSession(_SIGN_IN_AGAIN)
        return save_quota_cache(_with_cached_paid_through(cache))


def _with_cached_paid_through(cache: dict) -> dict:
    if "plan_paid_through" in cache:
        return cache
    # Usage acknowledgements and older servers can omit the date. Omission
    # differs from an explicit null, which clears an admin-set date.
    previous = load_quota_cache().get("plan_paid_through")
    return {**cache, "plan_paid_through": previous} if previous else cache


def load_quota_cache() -> dict:
    data = load_settings()
    cache = data.get("auth_quota_cache")
    if not isinstance(cache, dict) or not data.get("auth_generation"):
        return {}
    if cache.get("generation") != data["auth_generation"]:
        return {}
    return {key: value for key, value in cache.items() if key != "generation"}


def _quota_payload(cache: dict) -> dict:
    payload = {
        "month": cache.get("month") or _usage_month(),
        "files_used": int(cache.get("files_used") or 0),
        "file_limit": cache.get("file_limit"),
        "plan": str(cache.get("plan") or "starter"),
        "synced_at": str(cache.get("synced_at") or datetime.now(timezone.utc).isoformat(timespec="seconds")),
    }
    if "plan_paid_through" in cache:
        value = _validated_paid_through(cache["plan_paid_through"])
        if value is not None:
            payload["plan_paid_through"] = value
    if payload["file_limit"] is not None:
        payload["file_limit"] = int(payload["file_limit"])
    return payload


def save_quota_cache(cache: dict) -> dict:
    payload = _quota_payload(cache)
    with _AUTH_LOCK:
        generation = load_settings().get("auth_generation")
        if generation:
            save_settings({"auth_quota_cache": {**payload, "generation": generation}})
    return payload


def _save_suspended_quota(session: dict) -> dict:
    return _save_current_quota(
        session,
        {
            "files_used": load_quota_cache().get("files_used", 0),
            "file_limit": 0,
            "plan": "suspended",
        },
    )


# Keep immutable batch IDs until the authenticated server acknowledges them.
_USAGE_OUTBOX = "auth_usage_outbox"


def _usage_month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


def _usage_owner(session: dict) -> str:
    # This is only a local partition key. The server authorizes the token,
    # never this decoded (unverified) claim or any value in the queue.
    try:
        token = str(session["access_token"]).split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)))
        return str(uuid.UUID(claims["sub"]))
    except (ValueError, TypeError, KeyError, IndexError):
        return "session:" + str(session.get("generation") or "")


def _outbox() -> list[dict]:
    rows = load_settings().get(_USAGE_OUTBOX)
    return [r for r in rows if isinstance(r, dict)
            and isinstance(r.get("id"), str) and type(r.get("files")) is int
            and 1 <= r["files"] <= 400] if isinstance(rows, list) else []


def _usage_pending_counts(session: dict | None, month: str) -> tuple[int, int]:
    if not session:
        return 0, 0
    owner = _usage_owner(session)
    current = other = 0
    for row in _outbox():
        if row.get("owner") != owner:
            continue
        if row.get("month") == month:
            current += row["files"]
        else:
            other += row["files"]
    return current, other


def pending_files_used(*, all_months: bool = False) -> int:
    """Local count awaiting confirmation; other accounts' rows are excluded."""
    current, other = _usage_pending_counts(get_session(), _usage_month())
    return current + other if all_months else current


def _cached_files_used(cache: dict, month: str) -> int:
    cached_month = cache.get("month") or str(cache.get("synced_at") or "")[:7]
    if cached_month != month:
        return 0
    try:
        return int(cache.get("files_used") or 0)
    except (TypeError, ValueError):
        return 0


def effective_files_used(cache: dict | None = None) -> int:
    data = load_quota_cache() if cache is None else cache
    month = _usage_month()
    current, _ = _usage_pending_counts(get_session(), month)
    return _cached_files_used(data, month) + current


def saved_login_unreadable() -> bool:
    """A saved login exists on disk but cannot be opened on this PC.

    The tokens are sealed to this machine. When that identity changes the stored
    login can no longer be decrypted, and the app used to show a bare sign-in
    card as if the account had been forgotten. Saying it out loud is the
    difference between "this thing lost my account" and "sign in once more".
    """
    data = load_settings()
    refresh_enc = str(data.get("auth_refresh_token_enc") or "").strip()
    access_enc = str(data.get("auth_access_token_enc") or "").strip()
    if not refresh_enc and not access_enc:
        return False
    return _decrypt_token(refresh_enc) is None and _decrypt_token(access_enc) is None


def _queue_usage(
    count: int, session: dict, *, allow_previous_session: bool = False,
    receipt_id: str | None = None,
) -> None:
    with _AUTH_LOCK:
        if not allow_previous_session and not _session_is_current(session):
            raise _InvalidSession(_SIGN_IN_AGAIN)
        rows = _outbox()
        if receipt_id:
            if not any(row.get("id") == receipt_id for row in rows):
                rows.append({
                    "owner": _usage_owner(session), "month": _usage_month(),
                    "files": count, "id": receipt_id,
                })
        else:
            for delta in range(0, count, 400):
                rows.append({
                    "owner": _usage_owner(session), "month": _usage_month(),
                    "files": min(400, count - delta), "id": str(uuid.uuid4()),
                })
        save_settings({_USAGE_OUTBOX: rows})


def flush_pending_usage(session: dict | None = None) -> bool:
    """Replay only same-account batches with their original receipt IDs."""
    import httpx

    with _USAGE_SYNC_LOCK:
        active = session or get_session()
        if active is None:
            return False
        owner = _usage_owner(active)
        with _AUTH_LOCK:
            if not _session_is_current(active):
                return False
            # A previous build saved a month/count without an owner or a
            # receipt. Keep it on disk, but never guess whose batch it was or
            # risk posting a second charge.
            rows = [r for r in _outbox()
                    if r.get("owner") == owner and r.get("month") == _usage_month()]
        if not rows:
            return True
        if not _network_available():
            return False
        for row in rows:
            with _AUTH_LOCK:
                if not _session_is_current(active) or row["month"] != _usage_month():
                    return False
            try:
                result = _call_function("record-usage", {
                    "files_processed": row["files"], "operation_id": row["id"],
                    "usage_month": row["month"],
                }, active)
            except _SuspendedSession:
                try:
                    _save_suspended_quota(active)
                except _InvalidSession:
                    pass
                return False
            except (httpx.HTTPError, ValueError):
                # Never retry without the idempotency key (including on an
                # older server), and never erase a batch on an uncertain send.
                return False
            with _AUTH_LOCK:
                if not _session_is_current(active):
                    return False
                remaining = [item for item in _outbox() if item.get("id") != row["id"]]
                generation = load_settings().get("auth_generation")
                patch = {_USAGE_OUTBOX: remaining}
                if generation and row["month"] == _usage_month():
                    patch["auth_quota_cache"] = {
                        **_quota_payload(_with_cached_paid_through({**result, "month": row["month"]})),
                        "generation": generation,
                    }
                save_settings(patch)
        return True


def fetch_quota() -> dict:
    with _USAGE_SYNC_LOCK:
        return _fetch_quota_locked()


def _fetch_quota_locked() -> dict:
    import httpx

    session = get_session()
    if session is None:
        return load_quota_cache()
    if not _network_available():
        return load_quota_cache()
    # Anything held back from an earlier import goes out before the read, so the
    # number that comes back is the whole truth rather than a stale one.
    if not flush_pending_usage(session):
        return load_quota_cache()
    try:
        result = _call_function("check-quota", {"file_count": 0}, session)
    except httpx.HTTPError:
        return load_quota_cache()
    except _SuspendedSession:
        return _save_suspended_quota(session)
    except _InvalidSession:
        return load_quota_cache()
    cache = _save_current_quota(
        session, {
            "month": result.get("month"),
            "files_used": result.get("files_used", 0),
            "file_limit": result.get("file_limit"),
            "plan": result.get("plan", "starter"),
            **({"plan_paid_through": result["plan_paid_through"]} if "plan_paid_through" in result else {}),
            "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
    )
    return cache


def send_heartbeat() -> dict | None:
    import httpx

    session = get_session()
    if session is None or not _network_available():
        return None
    try:
        return _call_function(
            "heartbeat",
            {
                "app_version": APP_VERSION,
                "device_label": platform.node() or "Windows PC",
                "fingerprint_sha256": device_fingerprint(),
            },
            session,
        )
    except (httpx.HTTPError, ValueError):
        return None


def check_can_ingest_offline(file_count: int, today: date | None = None) -> None:
    count = int(file_count or 0)
    if count <= 0:
        return
    cache = load_quota_cache()
    if cache.get("plan") == "suspended":
        raise ValueError(_SUSPENDED_MESSAGE)
    synced_raw = str(cache.get("synced_at") or "").strip()
    if not synced_raw:
        raise ValueError(_OFFLINE_EXPIRED)
    try:
        synced_at = datetime.fromisoformat(synced_raw)
    except ValueError:
        raise ValueError(_OFFLINE_EXPIRED) from None
    when = today or datetime.now(timezone.utc).date()
    if not timedelta(0) <= when - synced_at.date() <= timedelta(days=OFFLINE_GRACE_DAYS):
        raise ValueError(_OFFLINE_EXPIRED)
    limit = cache.get("file_limit")
    used = effective_files_used(cache)
    if limit is None:
        return
    if used + count > int(limit):
        raise ValueError(_QUOTA_MESSAGE)


def check_can_ingest(file_count: int, today: date | None = None) -> None:
    with _USAGE_SYNC_LOCK:
        return _check_can_ingest_locked(file_count, today)


def _check_can_ingest_locked(
    file_count: int, today: date | None = None, *, session: dict | None = None
) -> None:
    import httpx

    count = int(file_count or 0)
    if count <= 0:
        return
    session = session or get_session()
    if session is None:
        raise _InvalidSession(_SIGN_IN_AGAIN)
    if _network_available() and flush_pending_usage(session):
        try:
            result = _call_function("check-quota", {"file_count": count}, session)
        except _SuspendedSession:
            _save_suspended_quota(session)
            raise
        except httpx.HTTPStatusError:
            # A refusal about the shape of the request is not proof that the
            # login is dead. Fall back to the recorded allowance instead of
            # telling the CA to sign in again.
            _check_current_offline(session, count, today)
            return
        except httpx.RequestError:
            _check_current_offline(session, count, today)
            return
        _save_current_quota(
            session, {
                "month": result.get("month"),
                "files_used": result.get("files_used", 0),
                "file_limit": result.get("file_limit"),
                "plan": result.get("plan", "starter"),
                **({"plan_paid_through": result["plan_paid_through"]} if "plan_paid_through" in result else {}),
                "synced_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            }
        )
        if not result.get("allowed", False):
            raise ValueError(_QUOTA_MESSAGE)
        return
    _check_current_offline(session, count, today)


def _check_current_offline(session: dict, count: int, today: date | None) -> None:
    with _AUTH_LOCK:
        if not _session_is_current(session):
            raise _InvalidSession(_SIGN_IN_AGAIN)
        check_can_ingest_offline(count, today=today)


def _check_charge_quota(
    session: dict, count: int, today: date | None = None
) -> None:
    """Enforce the allowance at charge time under the usage lock.

    Two imports can both pass admission at 95/100 and only charge later. The
    check and the queue write happen inside the same ``_USAGE_SYNC_LOCK``
    critical section in ``record_usage``, so the second charge sees the first
    one's pending outbox batch (offline) or the server's updated count (online)
    and is refused instead of overflowing the plan.
    """
    if _session_is_current(session):
        _check_can_ingest_locked(count, today, session=session)
        return
    # A charge for a session that ended mid-import still must not overrun the
    # recorded allowance; count this owner's pending batches too.
    cache = load_quota_cache()
    if cache.get("plan") == "suspended":
        raise ValueError(_SUSPENDED_MESSAGE)
    month = _usage_month()
    pending, _ = _usage_pending_counts(session, month)
    used = _cached_files_used(cache, month) + pending
    limit = cache.get("file_limit")
    if limit is not None and used + count > int(limit):
        raise ValueError(_QUOTA_MESSAGE)


def record_usage(
    file_count: int, *, import_session: dict | None = None,
    receipt_id: str | None = None, enforce_quota: bool = False,
    today: date | None = None,
) -> dict:
    count = int(file_count or 0)
    if count <= 0:
        return load_quota_cache()
    with _USAGE_SYNC_LOCK:
        session = import_session or get_session()
        if session is None:
            raise _InvalidSession(_SIGN_IN_AGAIN)
        if enforce_quota and count > 0:
            already_queued = False
            if receipt_id:
                with _AUTH_LOCK:
                    owner = _usage_owner(session)
                    already_queued = any(
                        row.get("id") == receipt_id and row.get("owner") == owner
                        for row in _outbox()
                    )
            if not already_queued:
                _check_charge_quota(session, count, today=today)
        # Persist first: a timeout can mean the server already committed.
        _queue_usage(
            count, session, allow_previous_session=import_session is not None,
            receipt_id=receipt_id,
        )
        if not _session_is_current(session):
            return {}
        flush_pending_usage(session)
        with _AUTH_LOCK:
            cache = load_quota_cache()
            return {**cache, "files_used": effective_files_used(cache)}


def get_auth_state() -> dict:
    with _AUTH_LOCK:
        return _get_auth_state_locked()


def _get_auth_state_locked() -> dict:
    session = get_session()
    cache = load_quota_cache()
    # This runs on the first paint, so it must never wait on a network round
    # trip: it reads the last recorded probe result instead of probing. With
    # nothing recorded yet the desk is treated as online; the startup auth sync,
    # a quota call or a heartbeat records the truth moments later.
    offline = session is not None and _network_available_cached() is False
    plan = str(cache.get("plan") or "starter")
    month = _usage_month()
    pending_current, pending_other = _usage_pending_counts(session, month)
    files_used = _cached_files_used(cache, month) + pending_current
    file_limit = cache.get("file_limit")
    if file_limit is not None:
        file_limit = int(file_limit)
    elif plan == "starter" and not cache:
        file_limit = STARTER_LIMIT
    remaining = None if file_limit is None else max(0, int(file_limit) - files_used)
    return {
        "signed_in": session is not None,
        "email": session.get("email") if session else None,
        "plan": plan,
        "files_used": files_used,
        "usage_month": month,
        "usage_pending": pending_current + pending_other,
        "usage_previous_month_pending": pending_other,
        "file_limit": file_limit,
        "files_remaining": remaining,
        "offline": offline,
        "saved_login_unreadable": session is None and saved_login_unreadable(),
        "last_sync_at": cache.get("synced_at"),
        "plan_expiry_notice": _paid_through_notice(
            cache.get("plan_paid_through"), stale=offline,
        ) if session and plan != "suspended" else None,
        "auth_url": CA_UNPACKER_AUTH_URL,
        "dashboard_url": f"{CA_UNPACKER_AUTH_URL}/app",
    }


# How long a recorded probe answer is trusted. Short enough that a CA who was
# offline five minutes ago is not still described as offline, long enough that
# the desk never re-probes on its own.
_NETWORK_CACHE_MAX_AGE = 300.0
_NETWORK_CACHE_LOCK = threading.Lock()
#: ``(available, recorded_at)`` from the last real probe, or None.
_network_cache: tuple[bool, float] | None = None


def _record_network_available(available: bool) -> bool:
    """Remember a probe result so the next state read does not probe again."""
    global _network_cache
    with _NETWORK_CACHE_LOCK:
        _network_cache = (bool(available), time.monotonic())
    return bool(available)


def _network_available_cached(
    max_age: float = _NETWORK_CACHE_MAX_AGE,
) -> bool | None:
    """The last recorded answer, without touching the network.

    ``None`` means nothing recent is known. Callers on the boot path treat that
    as "assume online" and let the background sync correct it, rather than make
    the window wait for a request that may take seconds to time out.
    """
    with _NETWORK_CACHE_LOCK:
        cached = _network_cache
    if cached is None:
        return None
    available, recorded_at = cached
    if time.monotonic() - recorded_at > max_age:
        return None
    return available


def _probe_network() -> bool:
    """One live request. Never called from the state read."""
    import httpx

    try:
        with httpx.Client(timeout=3.0) as client:
            response = client.head(f"{SUPABASE_URL}/rest/v1/")
            return response.status_code < 500
    except httpx.HTTPError:
        return False


def _network_available() -> bool:
    """Probe the network and remember the answer for the non-blocking readers."""
    return _record_network_available(_probe_network())


def _reject_document_keys(body: dict[str, Any]) -> None:
    for key in body:
        lowered = key.lower()
        if lowered in _BANNED_BODY_KEYS or any(
            banned in lowered for banned in ("document", "invoice", "gstin", "pdf")
        ):
            raise ValueError("Request must not include client document data.")


def _auth_headers(session: dict | None = None) -> dict[str, str]:
    headers = {
        "apikey": SUPABASE_ANON_KEY,
        "Content-Type": "application/json",
    }
    if session and session.get("access_token"):
        headers["Authorization"] = f"Bearer {session['access_token']}"
    return headers


def _post_auth(path: str, body: dict[str, Any], session: dict | None = None) -> dict:
    import httpx

    _reject_document_keys(body)
    with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
        response = client.post(
            f"{SUPABASE_URL}{path}",
            headers=_auth_headers(session),
            json=body,
        )
    if response.status_code == 403:
        raise ValueError(_SUSPENDED_MESSAGE)
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, dict) else {}


def _auth_request(
    method: str,
    path: str,
    body: dict[str, Any] | None,
    session: dict | None,
) -> tuple[int, dict]:
    """One GoTrue call that reports its status instead of raising on it.

    The two-factor endpoints use 4xx to mean "that code was wrong" and 404 to
    mean "that factor is gone". ``_post_auth`` turns every 403 into the
    suspended-account message, which would hide both, so the status comes back
    to the caller and it picks the sentence. Secrets (the TOTP code) travel in
    the request body only and are never stored or logged here.
    """
    import httpx

    if body is not None:
        _reject_document_keys(body)
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
            response = client.request(
                method,
                f"{SUPABASE_URL}{path}",
                headers=_auth_headers(session),
                json=body,
            )
    except httpx.RequestError:
        raise ValueError(_NO_CONNECTION_MESSAGE) from None
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    return response.status_code, payload if isinstance(payload, dict) else {}


def _post_function(name: str, body: dict[str, Any], session: dict | None) -> dict:
    import httpx

    with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
        response = client.post(
            f"{SUPABASE_URL}/functions/v1/{name}",
            headers=_auth_headers(session),
            json=body,
        )
    if response.status_code == 403:
        raise _SuspendedSession(_SUSPENDED_MESSAGE)
    response.raise_for_status()
    data = response.json()
    return data if isinstance(data, dict) else {}


def _call_function(name: str, body: dict[str, Any], session: dict) -> dict:
    import httpx

    _reject_document_keys(body)
    try:
        return _post_function(name, body, session)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code != 401:
            raise
        # Never retry an old account's request with a newer account's token.
        refreshed = refresh_session(expected=session)
        if refreshed is None:
            raise _InvalidSession(_SIGN_IN_AGAIN) from None
        try:
            return _post_function(name, body, refreshed)
        except httpx.HTTPStatusError as retry_error:
            if retry_error.response.status_code != 401:
                raise
            with _AUTH_LOCK:
                if _session_is_current(session):
                    _clear_session()
            raise _InvalidSession(_SIGN_IN_AGAIN) from None
