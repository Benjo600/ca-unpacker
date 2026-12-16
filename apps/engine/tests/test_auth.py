from __future__ import annotations

import os
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _clean_network_cache(monkeypatch):
    """Stop a recorded network answer leaking from one test into the next."""
    from apps.engine import auth

    monkeypatch.setattr(auth, "_network_cache", None)


def test_offline_grace_allows_within_seven_days(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("header.payload.sig", "refresh-token")
    auth.save_quota_cache(
        {
            "files_used": 10,
            "file_limit": 100,
            "plan": "starter",
            "synced_at": "2026-09-01T10:00:00",
        }
    )
    auth.check_can_ingest_offline(5, today=date(2026, 9, 7))


def test_offline_grace_blocks_after_seven_days(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("header.payload.sig", "refresh-token")
    auth.save_quota_cache(
        {
            "files_used": 10,
            "file_limit": 100,
            "plan": "starter",
            "synced_at": "2026-08-25T10:00:00",
        }
    )
    with pytest.raises(ValueError, match="Connect to the internet"):
        auth.check_can_ingest_offline(1, today=date(2026, 9, 3))


def test_non_windows_refuses_to_persist_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth
    from apps.engine.settings import load_settings

    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(ValueError, match="requires Windows"):
        auth.login_via_tokens("header.payload.sig", "refresh-token")
    with pytest.raises(ValueError, match="requires Windows"):
        auth.encrypt_for_storage("secret")
    assert "auth_refresh_token_enc" not in load_settings()


def test_fingerprint_is_stable(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine.auth import device_fingerprint

    assert device_fingerprint() == device_fingerprint()
    assert len(device_fingerprint()) == 64


def test_license_delegates_when_session_present(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(
        "apps.engine.auth.get_auth_state",
        lambda: {
            "signed_in": True,
            "plan": "pro",
            "files_used": 0,
            "file_limit": None,
            "email": "owner@example.com",
            "offline": False,
            "last_sync_at": "2026-09-01T10:00:00",
        },
    )
    from apps.engine.license import get_license_status

    status = get_license_status()
    assert status["plan"] == "pro"
    assert status["auth_mode"] == "supabase"


def test_refresh_token_is_encrypted_in_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine.auth import get_session, login_via_tokens
    from apps.engine.settings import load_settings

    login_via_tokens("header.payload.sig", "refresh-token-plain")
    stored = load_settings()
    assert stored.get("auth_refresh_token_enc")
    assert stored.get("auth_refresh_token_enc") != "refresh-token-plain"
    session = get_session()
    assert session is not None
    assert session["refresh_token"] == "refresh-token-plain"


def test_access_token_is_also_encrypted_in_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine.auth import get_session, login_via_tokens
    from apps.engine.settings import load_settings

    access = "header.payload.sig"
    login_via_tokens(access, "refresh-token-plain")
    stored = load_settings()
    # A readable bearer token in the settings table is one shared-PC away from
    # being someone else's session.
    assert not stored.get("auth_access_token")
    assert stored.get("auth_access_token_enc")
    assert stored.get("auth_access_token_enc") != access
    session = get_session()
    assert session is not None
    assert session["access_token"] == access


def test_plaintext_access_token_from_an_older_build_is_migrated(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine.auth import _encrypt_refresh_token, get_session
    from apps.engine.settings import load_settings, save_settings

    save_settings(
        {
            "auth_access_token": "legacy-plain-token",
            "auth_refresh_token_enc": _encrypt_refresh_token("refresh-token"),
            "auth_email": "owner@example.com",
        }
    )
    session = get_session()
    assert session is not None
    assert session["access_token"] == "legacy-plain-token"

    stored = load_settings()
    assert not stored.get("auth_access_token")
    assert stored.get("auth_access_token_enc")
    # The session still works after the upgrade.
    again = get_session()
    assert again is not None
    assert again["access_token"] == "legacy-plain-token"


def test_rejects_document_keys_in_request_body(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine.auth import _reject_document_keys

    with pytest.raises(ValueError, match="document"):
        _reject_document_keys({"file_count": 1, "invoice_rows": []})


def _fake_access_token(email: str = "owner@example.com") -> str:
    import base64
    import json

    payload = base64.urlsafe_b64encode(json.dumps({"email": email}).encode("utf-8"))
    return "header." + payload.decode("ascii").rstrip("=") + ".sig"


def _expiring_access_token(offset_seconds: int, email: str = "owner@example.com") -> str:
    """A JWT-shaped token whose exp claim is now + offset_seconds."""
    import base64
    import json
    import time

    payload = base64.urlsafe_b64encode(
        json.dumps(
            {"email": email, "exp": int(time.time()) + offset_seconds}
        ).encode("utf-8")
    )
    return "header." + payload.decode("ascii").rstrip("=") + ".sig"


def _http_status_error(status_code: int, payload: dict):
    import httpx

    request = httpx.Request("POST", "https://example.supabase.co/auth/v1/token")
    response = httpx.Response(status_code, json=payload, request=request)
    return httpx.HTTPStatusError("boom", request=request, response=response)


def test_password_body_is_not_rejected_as_document_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine.auth import _reject_document_keys

    _reject_document_keys({"email": "owner@example.com", "password": "hunter22"})


def test_sign_in_with_password_stores_encrypted_refresh_token(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth
    from apps.engine.settings import load_settings

    calls: list[tuple[str, dict]] = []

    def fake_post(path, body, session=None):
        calls.append((path, body))
        return {
            "access_token": _fake_access_token("owner@example.com"),
            "refresh_token": "refresh-token-plain",
        }

    monkeypatch.setattr(auth, "_post_auth", fake_post)
    monkeypatch.setattr(auth, "_network_available", lambda: True)

    state = auth.sign_in_with_password("owner@example.com", "hunter22")

    assert state["signed_in"] is True
    assert state["email"] == "owner@example.com"
    assert calls[0][0] == "/auth/v1/token?grant_type=password"
    assert calls[0][1] == {"email": "owner@example.com", "password": "hunter22"}
    stored = load_settings()
    assert stored.get("auth_refresh_token_enc")
    assert stored.get("auth_refresh_token_enc") != "refresh-token-plain"


def test_sign_in_with_wrong_password_raises_plain_message(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    def fake_post(path, body, session=None):
        raise _http_status_error(
            400,
            {"error": "invalid_grant", "error_description": "Invalid login credentials"},
        )

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    with pytest.raises(ValueError, match="Email or password is incorrect."):
        auth.sign_in_with_password("owner@example.com", "wrong")


def test_sign_in_rate_limited_message(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    def fake_post(path, body, session=None):
        raise _http_status_error(429, {"message": "Request rate limit reached"})

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    with pytest.raises(ValueError, match="Too many attempts"):
        auth.sign_in_with_password("owner@example.com", "hunter22")


def test_sign_in_network_error_surfaces_connection_message(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    import httpx

    from apps.engine import auth

    def fake_post(path, body, session=None):
        raise httpx.ConnectError("no route to host")

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    with pytest.raises(ValueError, match="Could not reach the server"):
        auth.sign_in_with_password("owner@example.com", "hunter22")


def test_sign_up_without_tokens_requires_confirmation(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    def fake_post(path, body, session=None):
        assert path == "/auth/v1/signup"
        return {"user": {"id": "abc", "email": "new@example.com"}, "session": None}

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    result = auth.sign_up_with_password("new@example.com", "hunter22")

    assert result["confirmation_required"] is True
    assert result["signed_in"] is False
    assert result["email"] == "new@example.com"
    assert auth.get_session() is None


def test_sign_up_with_tokens_signs_in(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    def fake_post(path, body, session=None):
        return {
            "access_token": _fake_access_token("new@example.com"),
            "refresh_token": "refresh-token-plain",
        }

    monkeypatch.setattr(auth, "_post_auth", fake_post)
    monkeypatch.setattr(auth, "_network_available", lambda: True)

    result = auth.sign_up_with_password("new@example.com", "hunter22")

    assert result["signed_in"] is True
    assert result.get("confirmation_required") is not True
    assert result["email"] == "new@example.com"


def test_sign_up_existing_user_message(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    def fake_post(path, body, session=None):
        raise _http_status_error(400, {"msg": "User already registered"})

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    with pytest.raises(ValueError, match="already exists"):
        auth.sign_up_with_password("owner@example.com", "hunter22")


def test_sign_up_weak_password_message(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    def fake_post(path, body, session=None):
        raise _http_status_error(
            422, {"msg": "Password should be at least 6 characters"}
        )

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    with pytest.raises(ValueError, match="at least 6 characters"):
        auth.sign_up_with_password("owner@example.com", "abc")


def test_send_password_reset_is_silent_for_unknown_email(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    calls: list[tuple[str, dict]] = []

    def fake_post(path, body, session=None):
        calls.append((path, body))
        raise _http_status_error(400, {"msg": "User not found"})

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    assert auth.send_password_reset("nobody@example.com") is None
    from urllib.parse import parse_qs, urlsplit
    path = urlsplit(calls[0][0])
    assert path.path == "/auth/v1/recover"
    assert parse_qs(path.query) == {"redirect_to": [f"{auth.CA_UNPACKER_AUTH_URL}/reset-password"]}
    assert calls[0][1] == {"email": "nobody@example.com"}


def test_send_password_reset_reports_network_error(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    import httpx

    from apps.engine import auth

    def fake_post(path, body, session=None):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    with pytest.raises(ValueError, match="Check your internet connection"):
        auth.send_password_reset("nobody@example.com")


def test_suspended_account_message_passes_through(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    def fake_post(path, body, session=None):
        raise ValueError(auth._SUSPENDED_MESSAGE)

    monkeypatch.setattr(auth, "_post_auth", fake_post)

    with pytest.raises(ValueError, match="suspended"):
        auth.sign_in_with_password("owner@example.com", "hunter22")


def test_logout_clears_session_even_when_server_rejects_token(tmp_path, monkeypatch):
    """A 403 from the server must not strand the user in a signed-in state."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("a.b.c", "refresh-token")
    assert auth.get_auth_state()["signed_in"] is True

    def _reject(*args, **kwargs):
        raise ValueError("Account suspended — contact support.")

    monkeypatch.setattr(auth, "_network_available", lambda: True)
    monkeypatch.setattr(auth, "_post_auth", _reject)

    auth.logout()
    assert auth.get_auth_state()["signed_in"] is False


def test_logout_clears_session_when_network_errors(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    import httpx

    from apps.engine import auth

    auth.login_via_tokens("a.b.c", "refresh-token")

    def _boom(*args, **kwargs):
        raise httpx.ConnectError("no route")

    monkeypatch.setattr(auth, "_network_available", lambda: True)
    monkeypatch.setattr(auth, "_post_auth", _boom)

    auth.logout()
    assert auth.get_auth_state()["signed_in"] is False


def test_refresh_session_skipped_while_access_token_valid(tmp_path, monkeypatch):
    """Remember-me: a valid token must not churn (and rotate) at every launch."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(3600), "refresh-token")

    calls: list[tuple] = []

    def fake_post(path, body, session=None):
        calls.append((path, body))
        return {}

    monkeypatch.setattr(auth, "_post_auth", fake_post)
    monkeypatch.setattr(auth, "_network_available", lambda: True)

    assert auth.refresh_session() is not None
    assert calls == []
    assert auth.get_auth_state()["signed_in"] is True


def test_refresh_session_survives_network_drop(tmp_path, monkeypatch):
    """A network error mid-refresh must never sign the user out."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    import httpx

    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(-3600), "refresh-token")

    def boom(path, body, session=None):
        raise httpx.ConnectError("connection reset")

    monkeypatch.setattr(auth, "_post_auth", boom)
    monkeypatch.setattr(auth, "_network_available", lambda: True)

    session = auth.refresh_session()
    assert session is not None
    assert auth.get_auth_state()["signed_in"] is True


def test_refresh_session_offline_keeps_login(tmp_path, monkeypatch):
    """Expired token + no internet = stay signed in under the offline grace."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(-3600), "refresh-token")
    monkeypatch.setattr(auth, "_network_available", lambda: False)

    assert auth.refresh_session() is not None
    assert auth.get_auth_state()["signed_in"] is True


def test_refresh_session_kept_on_server_error(tmp_path, monkeypatch):
    """429 / 5xx are server trouble, not proof the account is invalid."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(-3600), "refresh-token")

    monkeypatch.setattr(auth, "_network_available", lambda: True)
    monkeypatch.setattr(
        auth, "_post_auth", lambda *a, **k: (_ for _ in ()).throw(
            _http_status_error(500, {"message": "database overloaded"})
        )
    )

    assert auth.refresh_session() is not None
    assert auth.get_auth_state()["signed_in"] is True


def test_refresh_session_cleared_only_when_server_rejects_token(tmp_path, monkeypatch):
    """invalid_grant is the one refresh failure that means logged out."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(-3600), "revoked-refresh")

    monkeypatch.setattr(auth, "_network_available", lambda: True)
    monkeypatch.setattr(
        auth, "_post_auth", lambda *a, **k: (_ for _ in ()).throw(
            _http_status_error(400, {"error": "invalid_grant", "error_description": "Invalid Refresh Token"})
        )
    )

    assert auth.refresh_session() is None
    assert auth.get_auth_state()["signed_in"] is False


def test_refresh_adopts_a_token_another_caller_already_rotated(tmp_path, monkeypatch):
    """Losing the rotation race must not look like a revoked login.

    Two callers refresh together; the provider retires the first token and
    rejects the second as already used. The second must adopt the session that
    was already stored rather than signing the CA out — that rejection is what
    kept sending people back to the password screen.
    """
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(-3600), "spent-refresh")
    monkeypatch.setattr(auth, "_network_available", lambda: True)

    def post(path, body, session=None):
        # Another caller wins the race while this request is in flight.
        auth.login_via_tokens(_expiring_access_token(3600), "rotated-refresh")
        raise _http_status_error(400, {"error": "invalid_grant"})

    monkeypatch.setattr(auth, "_post_auth", post)

    session = auth.refresh_session()
    assert session is not None
    assert session["refresh_token"] == "rotated-refresh"
    assert auth.get_auth_state()["signed_in"] is True


def test_remember_off_never_writes_the_session_to_disk(tmp_path, monkeypatch):
    """Unticking "keep me signed in" means a restart asks for the password."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(3600), "refresh-token", remember=False)
    assert auth.get_auth_state()["signed_in"] is True

    stored = auth.load_settings()
    assert not stored.get("auth_refresh_token_enc")
    assert not stored.get("auth_access_token_enc")

    # A restart drops the in-process session, and with it the login.
    auth._memory_session = None
    assert auth.get_session() is None
    assert auth.get_auth_state()["signed_in"] is False


def test_remember_on_writes_the_session_to_disk(tmp_path, monkeypatch):
    """The default must still survive a restart, as it always has."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(3600), "refresh-token")
    stored = auth.load_settings()
    assert stored.get("auth_refresh_token_enc")
    auth._memory_session = None
    assert auth.get_session() is not None


def test_call_function_refreshes_once_after_401(tmp_path, monkeypatch):
    """A token that expires mid-session refreshes itself and retries once."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(_expiring_access_token(-3600), "refresh-token")
    monkeypatch.setattr(auth, "_network_available", lambda: True)
    monkeypatch.setattr(
        auth,
        "_post_auth",
        lambda path, body, session=None: {
            "access_token": _expiring_access_token(3600),
            "refresh_token": "rotated-refresh",
        },
    )

    calls: list[str] = []

    def fake_post_function(name, body, session):
        calls.append(session["access_token"])
        if len(calls) == 1:
            raise _http_status_error(401, {"msg": "JWT expired"})
        return {"allowed": True, "files_used": 3, "file_limit": 100, "plan": "starter"}

    monkeypatch.setattr(auth, "_post_function", fake_post_function)

    result = auth._call_function("check-quota", {"file_count": 1}, auth.get_session())

    assert result["allowed"] is True
    assert len(calls) == 2
    assert calls[0] != calls[1]  # the retry used the refreshed token


def test_snapshot_and_restore_of_auth_settings(tmp_path, monkeypatch):
    """The wipe flow must be able to carry the login across a library delete."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth
    from apps.engine.settings import load_settings

    auth.login_via_tokens(_expiring_access_token(3600), "refresh-token")
    auth.save_quota_cache(
        {"files_used": 4, "file_limit": 100, "plan": "starter", "synced_at": "2026-10-21T10:00:00"}
    )

    snapshot = auth.snapshot_auth_settings()
    auth._clear_session()
    assert auth.get_auth_state()["signed_in"] is False

    auth.restore_auth_settings(snapshot)
    session = auth.get_session()
    assert session is not None
    assert session["refresh_token"] == "refresh-token"
    assert auth.load_quota_cache()["files_used"] == 4
    assert load_settings().get("auth_quota_cache", {}).get("files_used") == 4


def test_heartbeat_reports_the_real_app_version(tmp_path, monkeypatch):
    """The heartbeat must carry apps.version.APP_VERSION, not the 0.1.0 default.

    The admin console tells builds apart by this number, so a stale constant
    here made every installed app look identical.
    """
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth
    from apps.version import APP_VERSION

    monkeypatch.setattr(auth, "get_session", lambda: {"access_token": "t", "refresh_token": "r"})
    monkeypatch.setattr(auth, "_network_available", lambda: True)

    sent: list[tuple] = []

    def fake_call_function(name, body, session):
        sent.append((name, body, session))
        return {"ok": True}

    monkeypatch.setattr(auth, "_call_function", fake_call_function)

    assert auth.send_heartbeat() == {"ok": True}
    assert sent[0][0] == "heartbeat"
    assert sent[0][1]["app_version"] == APP_VERSION


def test_state_read_never_probes_the_network(tmp_path, monkeypatch):
    """The first paint must not wait on a request that may take 3s to fail."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("header.payload.sig", "refresh-token")

    def must_not_probe():
        raise AssertionError("get_auth_state must not probe the network")

    monkeypatch.setattr(auth, "_network_available", must_not_probe)
    monkeypatch.setattr(auth, "_probe_network", must_not_probe)

    state = auth.get_auth_state()

    assert state["signed_in"] is True
    # Nothing recorded yet, so the desk is described as online rather than
    # showing an offline banner it has no evidence for.
    assert state["offline"] is False


def test_state_read_reports_offline_from_the_recorded_probe(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("header.payload.sig", "refresh-token")
    monkeypatch.setattr(auth, "_probe_network", lambda: False)

    assert auth._network_available() is False  # the probe records the answer
    assert auth.get_auth_state()["offline"] is True


def test_state_read_ignores_a_stale_offline_record(tmp_path, monkeypatch):
    """A CA whose connection came back must not stay marked offline forever."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("header.payload.sig", "refresh-token")
    monkeypatch.setattr(
        auth, "_network_cache", (False, time.monotonic() - 10_000.0)
    )

    assert auth._network_available_cached() is None
    assert auth.get_auth_state()["offline"] is False


def test_quota_gate_still_probes_the_network(tmp_path, monkeypatch):
    """The quota path and the offline grace keep their live probe."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("header.payload.sig", "refresh-token")
    probes: list[int] = []

    def fake_probe() -> bool:
        probes.append(1)
        return True

    monkeypatch.setattr(auth, "_probe_network", fake_probe)
    monkeypatch.setattr(
        auth,
        "_call_function",
        lambda name, body, session: {
            "allowed": True,
            "files_used": 1,
            "file_limit": 100,
            "plan": "starter",
        },
    )

    auth.check_can_ingest(1)

    assert probes, "check_can_ingest must still ask the network"


@pytest.mark.parametrize("server_rejects", [False, True])
def test_delayed_refresh_cannot_change_new_session(tmp_path, monkeypatch, server_rejects):
    from threading import Event, Thread
    from apps.engine import auth

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(auth, "_network_available", lambda: True)
    auth.login_via_tokens(_expiring_access_token(-3600), "first-refresh")
    started = Event()
    complete = Event()
    result = []

    def fake_post(path, body, session=None):
        started.set()
        assert complete.wait(2)
        if server_rejects:
            raise _http_status_error(401, {"msg": "Session expired"})
        return {"access_token": _expiring_access_token(7200), "refresh_token": "first-rotated"}

    monkeypatch.setattr(auth, "_post_auth", fake_post)
    worker = Thread(target=lambda: result.append(auth.refresh_session()), daemon=True)
    worker.start()
    assert started.wait(2)
    try:
        auth.login_via_tokens(_expiring_access_token(3600), "second-refresh")
    finally:
        complete.set()
        worker.join(2)
    assert result == [None]
    assert auth.get_session()["refresh_token"] == "second-refresh"


def test_session_change_clears_offline_entitlement(tmp_path, monkeypatch):
    from apps.engine import auth

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(auth, "_network_available", lambda: False)
    auth.login_via_tokens(_expiring_access_token(3600), "first-token")
    auth.save_quota_cache({"plan": "pro", "file_limit": None})
    auth.check_can_ingest(1)

    auth.login_via_tokens(_expiring_access_token(3600), "second-token")
    assert auth.load_quota_cache() == {}
    with pytest.raises(ValueError, match="Connect to the internet"):
        auth.check_can_ingest(1)


def test_explicit_auth_rejection_never_uses_offline_entitlement(tmp_path, monkeypatch):
    from apps.engine import auth

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(auth, "_network_available", lambda: True)
    auth.login_via_tokens(_expiring_access_token(3600), "refresh-token")
    auth.save_quota_cache({"plan": "pro", "file_limit": None})

    def rejected(*args, **kwargs):
        raise _http_status_error(401, {"msg": "Session ended"})

    monkeypatch.setattr(auth, "_post_auth", rejected)
    monkeypatch.setattr(auth, "_post_function", rejected)
    with pytest.raises(ValueError, match="Sign in again"):
        auth.check_can_ingest(1)
    assert auth.get_session() is None
    assert auth.load_quota_cache() == {}


def test_inflight_quota_response_is_discarded_after_account_switch(tmp_path, monkeypatch):
    from apps.engine import auth

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(auth, "_network_available", lambda: True)
    auth.login_via_tokens(_expiring_access_token(3600), "first-token")

    def switch_then_return_old_quota(name, body, session):
        auth.login_via_tokens(_expiring_access_token(3600), "second-token")
        return {"allowed": True, "plan": "pro", "files_used": 0, "file_limit": None}

    monkeypatch.setattr(auth, "_call_function", switch_then_return_old_quota)
    with pytest.raises(ValueError, match="Sign in again"):
        auth.check_can_ingest(1)
    assert auth.load_quota_cache() == {}
    assert auth.get_session()["refresh_token"] == "second-token"


def test_suspended_account_cannot_return_to_cached_pro_offline(tmp_path, monkeypatch):
    from apps.engine import auth

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(auth, "_network_available", lambda: True)
    auth.login_via_tokens(_expiring_access_token(3600), "refresh-token")
    auth.save_quota_cache({"plan": "pro", "file_limit": None})

    def suspension(*args, **kwargs):
        raise auth._SuspendedSession("Account suspended")

    monkeypatch.setattr(auth, "_post_function", suspension)
    with pytest.raises(ValueError, match="suspended"):
        auth.check_can_ingest(1)
    monkeypatch.setattr(auth, "_network_available", lambda: False)
    with pytest.raises(ValueError, match="suspended"):
        auth.check_can_ingest(1)
