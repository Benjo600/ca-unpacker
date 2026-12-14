"""Phase 2: session limits, local brute-force backoff, security events.

These exercise the desktop sign-in path directly. Nothing here weakens a check
to make a test pass; each test asserts a real refusal or a real stored value.
"""

from __future__ import annotations

import base64
import json
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def isolated_app(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth, security_log

    monkeypatch.setattr(auth, "_network_cache", None)
    auth._memory_session = None
    auth.reset_failure_state()
    auth._clear_pending_mfa()
    yield
    auth._memory_session = None
    auth.reset_failure_state()
    auth._clear_pending_mfa()


def _jwt(exp_offset: int = 3600, email: str = "owner@example.com", **claims) -> str:
    body = {"email": email, "exp": int(time.time()) + exp_offset, **claims}
    payload = base64.urlsafe_b64encode(json.dumps(body).encode("utf-8"))
    return "header." + payload.decode("ascii").rstrip("=") + ".sig"


def _grant(email: str = "owner@example.com") -> dict:
    return {
        "access_token": _jwt(3600, email),
        "refresh_token": "refresh-token",
        "user": {"id": "user-1", "email": email, "factors": []},
    }


def _settings() -> dict:
    from apps.engine.settings import load_settings

    return load_settings()


def _events(event: str | None = None) -> list[dict]:
    from apps.engine import security_log

    entries = security_log.read_events(200)
    return [e for e in entries if event is None or e.get("event") == event]


class TestSignInEventTests:
    def test_success_is_logged_without_storing_the_address_or_tokens(
        self, monkeypatch
    ) -> None:
        from apps.engine import auth, security_log

        monkeypatch.setattr(auth, "_post_password_auth", lambda *a, **k: _grant())
        auth.sign_in_with_password("Owner@Example.com", "correct horse")
        entries = _events(security_log.LOGIN_SUCCEEDED)
        assert len(entries) == 1
        assert entries[0]["account"] == security_log.account_fingerprint(
            "owner@example.com"
        )
        text = security_log.log_path().read_text(encoding="utf-8")
        assert "owner@example.com" not in text.lower()
        assert "refresh-token" not in text
        assert "correct horse" not in text
        assert auth.get_session() is not None

    def test_invalid_credentials_are_logged_and_store_no_session(
        self, monkeypatch
    ) -> None:
        from apps.engine import auth, security_log

        def refuse(*a, **k):
            raise ValueError(auth._INVALID_CREDENTIALS_MESSAGE)

        monkeypatch.setattr(auth, "_post_password_auth", refuse)
        with pytest.raises(ValueError, match="incorrect"):
            auth.sign_in_with_password("owner@example.com", "wrong")
        assert auth.get_session() is None
        assert _events(security_log.LOGIN_FAILED)[0]["reason"] == "invalid_credentials"

    def test_missing_fields_are_logged_without_a_network_call(
        self, monkeypatch
    ) -> None:
        from apps.engine import auth, security_log

        monkeypatch.setattr(
            auth, "_post_password_auth",
            lambda *a, **k: pytest.fail("must not call the server"),
        )
        with pytest.raises(ValueError):
            auth.sign_in_with_password("", "")
        assert _events(security_log.LOGIN_FAILED)[0]["reason"] == "missing_fields"

    def test_server_rate_limit_is_logged_and_surfaced(self, monkeypatch) -> None:
        from apps.engine import auth, security_log

        def limited(*a, **k):
            raise ValueError(auth._RATE_LIMITED_MESSAGE)

        monkeypatch.setattr(auth, "_post_password_auth", limited)
        with pytest.raises(ValueError, match="Too many attempts"):
            auth.sign_in_with_password("owner@example.com", "x")
        assert _events(security_log.LOGIN_BLOCKED)[0]["reason"] == "server_rate_limit"


class TestLocalBackoffTests:
    def test_five_rejections_then_a_local_wait_without_calling_the_server(
        self, monkeypatch
    ) -> None:
        from apps.engine import auth

        clock = {"now": 1_000_000.0}
        monkeypatch.setattr(auth, "_now", lambda: clock["now"])
        calls = {"n": 0}

        def refuse(*a, **k):
            calls["n"] += 1
            raise ValueError(auth._INVALID_CREDENTIALS_MESSAGE)

        monkeypatch.setattr(auth, "_post_password_auth", refuse)
        for _ in range(auth.LOCAL_FAILURE_LIMIT):
            with pytest.raises(ValueError, match="incorrect"):
                auth.sign_in_with_password("owner@example.com", "wrong")
        assert calls["n"] == auth.LOCAL_FAILURE_LIMIT

        with pytest.raises(ValueError, match="Too many attempts"):
            auth.sign_in_with_password("owner@example.com", "wrong")
        assert calls["n"] == auth.LOCAL_FAILURE_LIMIT, "the server was not called"
        assert auth._backoff_remaining("owner@example.com") > 0

    def test_the_wait_ends_and_a_correct_password_signs_in(
        self, monkeypatch
    ) -> None:
        from apps.engine import auth

        clock = {"now": 2_000_000.0}
        monkeypatch.setattr(auth, "_now", lambda: clock["now"])
        for _ in range(auth.LOCAL_FAILURE_LIMIT):
            auth._note_failure("owner@example.com")
        assert auth._backoff_remaining("owner@example.com") > 0

        clock["now"] += auth._LOCAL_BACKOFF_BASE_SECONDS + 1
        monkeypatch.setattr(auth, "_post_password_auth", lambda *a, **k: _grant())
        auth.sign_in_with_password("owner@example.com", "right")
        assert auth.get_session() is not None
        assert auth._backoff_remaining("owner@example.com") == 0.0

    def test_a_success_clears_earlier_failures(self, monkeypatch) -> None:
        from apps.engine import auth

        for _ in range(3):
            auth._note_failure("owner@example.com")
        monkeypatch.setattr(auth, "_post_password_auth", lambda *a, **k: _grant())
        auth.sign_in_with_password("owner@example.com", "right")
        auth.logout()
        for _ in range(auth.LOCAL_FAILURE_LIMIT - 1):
            auth._note_failure("owner@example.com")
        assert auth._backoff_remaining("owner@example.com") == 0.0

    def test_backoff_is_per_account(self, monkeypatch) -> None:
        from apps.engine import auth

        for _ in range(auth.LOCAL_FAILURE_LIMIT):
            auth._note_failure("first@example.com")
        assert auth._backoff_remaining("first@example.com") > 0
        assert auth._backoff_remaining("second@example.com") == 0.0

    def test_the_rejection_history_survives_an_application_restart(self) -> None:
        import os
        import subprocess
        import sys

        from apps.engine import auth

        env = dict(os.environ)
        env["LOCALAPPDATA"] = env.get("LOCALAPPDATA", "")
        first = (
            "from apps.engine import auth\n"
            "for _ in range(auth.LOCAL_FAILURE_LIMIT):\n"
            "    auth._note_failure('owner@example.com')\n"
            "print(int(auth._backoff_remaining('owner@example.com') > 0))\n"
        )
        second = (
            "from apps.engine import auth\n"
            "print(int(auth._backoff_remaining('owner@example.com') > 0))\n"
        )
        one = subprocess.run(
            [sys.executable, "-c", first], cwd=str(ROOT), env=env,
            capture_output=True, text=True, timeout=60,
        )
        two = subprocess.run(
            [sys.executable, "-c", second], cwd=str(ROOT), env=env,
            capture_output=True, text=True, timeout=60,
        )
        assert one.stdout.strip() == "1", one.stderr
        assert two.stdout.strip() == "1", (
            "a restart must not clear the wait; " + two.stderr
        )
        assert auth._throttle_path().is_file()


class TestTokenSanityTests:
    def test_an_implausibly_long_lived_token_requires_a_refresh(self) -> None:
        from apps.engine import auth

        assert auth._access_expired(_jwt(30 * 86400)) is True
        assert auth._access_expired(_jwt(3600)) is False
        assert auth._access_expired(_jwt(-1)) is True
        assert auth._access_expired("not-a-token") is True


class TestSessionAgeTests:
    def test_a_saved_session_past_its_absolute_age_is_cleared(
        self, monkeypatch
    ) -> None:
        from apps.engine import auth, security_log
        from apps.engine.settings import save_settings

        auth.login_via_tokens(_jwt(3600), "refresh-token", remember=True)
        save_settings(
            {"auth_session_created_at": time.time() - (auth.SESSION_ABSOLUTE_DAYS + 1) * 86400}
        )
        assert auth.get_session() is None
        assert not _settings().get("auth_refresh_token_enc")
        assert _events(security_log.SESSION_EXPIRED)[0]["reason"] == "absolute_age"

    def test_a_recent_session_is_kept(self) -> None:
        from apps.engine import auth

        auth.login_via_tokens(_jwt(3600), "refresh-token", remember=True)
        assert auth.get_session() is not None

    def test_a_legacy_session_gains_a_start_time_instead_of_being_signed_out(
        self,
    ) -> None:
        from apps.engine import auth
        from apps.engine.settings import load_settings, save_settings

        auth.login_via_tokens(_jwt(3600), "refresh-token", remember=True)
        data = load_settings()
        data.pop("auth_session_created_at", None)
        save_settings({"auth_session_created_at": ""})
        session = auth.get_session()
        assert session is not None
        assert load_settings().get("auth_session_created_at")

    def test_migration_keeps_the_same_account_and_tokens(self) -> None:
        from apps.engine import auth
        from apps.engine.settings import load_settings, save_settings

        token = _jwt(3600, "owner@example.com")
        auth.login_via_tokens(token, "refresh-keep", remember=True)
        save_settings({"auth_session_created_at": ""})
        session = auth.get_session()
        assert session is not None
        assert session["refresh_token"] == "refresh-keep"
        assert session["email"] == "owner@example.com"
        stamp = float(load_settings()["auth_session_created_at"])
        assert abs(stamp - time.time()) < 60

    def test_an_ephemeral_session_expires_too(self) -> None:
        from apps.engine import auth

        auth.login_via_tokens(_jwt(3600), "refresh-token", remember=False)
        assert auth.get_session() is not None
        auth._memory_session["created_at"] = time.time() - (
            auth.SESSION_ABSOLUTE_DAYS + 1
        ) * 86400
        assert auth.get_session() is None


class TestLogoutTests:
    def test_logout_revokes_the_server_session_and_logs_it(self, monkeypatch) -> None:
        from apps.engine import auth, security_log

        auth.login_via_tokens(_jwt(3600), "refresh-token")
        seen: list[tuple] = []
        monkeypatch.setattr(
            auth, "_network_available", lambda: True
        )
        def fake_post(path, body, session=None):
            seen.append((path, body))
            return {}

        monkeypatch.setattr(auth, "_post_auth", fake_post)
        auth.logout()
        assert auth.get_session() is None
        assert seen and seen[0][0].startswith("/auth/v1/logout")
        assert seen[0][1]["refresh_token"] == "refresh-token"
        assert len(_events(security_log.LOGOUT)) == 1

    def test_logout_still_clears_locally_when_revocation_fails(self, monkeypatch) -> None:
        from apps.engine import auth

        auth.login_via_tokens(_jwt(3600), "refresh-token")
        monkeypatch.setattr(auth, "_network_available", lambda: True)

        def broken(*a, **k):
            raise ValueError("server said no")

        monkeypatch.setattr(auth, "_post_auth", broken)
        auth.logout()
        assert auth.get_session() is None


class TestMfaEventTests:
    def test_a_rejected_code_is_logged_and_no_session_is_stored(
        self, monkeypatch
    ) -> None:
        from apps.engine import auth, security_log

        auth._remember_pending_mfa(
            _jwt(3600), "refresh-aal1", "owner@example.com", "factor-1", True
        )

        def reject(*a, **k):
            raise ValueError(auth._MFA_WRONG_CODE)

        monkeypatch.setattr(auth, "_challenge_and_verify", reject)
        with pytest.raises(ValueError, match="not accepted"):
            auth.verify_mfa_code("123456")
        assert auth.get_session() is None
        assert len(_events(security_log.MFA_FAILED)) == 1


class TestPasswordResetTests:
    def test_a_reset_request_is_logged(self, monkeypatch) -> None:
        from apps.engine import auth, security_log

        monkeypatch.setattr(auth, "_post_auth", lambda *a, **k: {})
        auth.send_password_reset("Owner@Example.com")
        assert len(_events(security_log.PASSWORD_RESET_REQUESTED)) == 1


class TestSecurityLogTests:
    def test_a_rotation_keeps_the_log_bounded(self) -> None:
        from apps.engine import security_log

        path = security_log.log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x" * (security_log.MAX_BYTES + 10), encoding="utf-8")
        security_log.record(security_log.LOGIN_FAILED, reason="test")
        backup = path.with_suffix(path.suffix + ".1")
        assert backup.is_file()
        assert path.stat().st_size < security_log.MAX_BYTES

    def test_an_unwritable_location_never_raises(self, monkeypatch, tmp_path) -> None:
        from apps.engine import security_log

        monkeypatch.setattr(security_log, "log_path", lambda: tmp_path)  # a directory
        security_log.record(security_log.LOGIN_FAILED, reason="disk full")

    def test_the_account_tag_is_stable_and_not_the_address(self) -> None:
        from apps.engine import security_log

        one = security_log.account_fingerprint("Owner@Example.com")
        two = security_log.account_fingerprint("owner@example.com")
        assert one == two and len(one) == 12
        assert "example" not in one

    def test_events_are_json_lines(self) -> None:
        from apps.engine import security_log

        security_log.record(security_log.LOGOUT, email="owner@example.com")
        line = security_log.log_path().read_text(encoding="utf-8").splitlines()[-1]
        entry = json.loads(line)
        assert entry["event"] == security_log.LOGOUT
        assert set(entry) == {
            "at", "event", "account", "reason", "detail", "app_version",
            "prev", "hash",
        }

    def test_redaction_strips_addresses_tokens_and_password_fields(self) -> None:
        from apps.engine import security_log

        security_log.record(
            security_log.LOGIN_FAILED,
            reason="password=hunter22",
            detail=(
                "owner@example.com tried eyJhbGciOiJIUzI1NiJ9."
                "eyJzdWIiOiIxMjM0In0.c2lnbmF0dXJl with "
                + "a" * 40
            ),
        )
        text = security_log.log_path().read_text(encoding="utf-8")
        assert "owner@example.com" not in text
        assert "hunter22" not in text
        assert "eyJhbGci" not in text
        assert "a" * 40 not in text
        assert "[email]" in text and "[token]" in text

    def test_the_chain_verifies_when_untouched(self) -> None:
        from apps.engine import security_log

        for event in (security_log.LOGIN_SUCCEEDED, security_log.LOGOUT):
            security_log.record(event, email="owner@example.com")
        ok, checked, reason = security_log.verify_chain()
        assert ok, reason
        assert checked == 2

    def test_editing_an_entry_breaks_the_chain(self) -> None:
        from apps.engine import security_log

        security_log.record(security_log.LOGIN_FAILED, reason="one")
        security_log.record(security_log.LOGIN_FAILED, reason="two")
        path = security_log.log_path()
        lines = path.read_text(encoding="utf-8").splitlines()
        lines[0] = lines[0].replace('"one"', '"three"')
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        ok, _checked, reason = security_log.verify_chain()
        assert not ok and "line 1" in reason

    def test_deleting_an_entry_breaks_the_chain(self) -> None:
        from apps.engine import security_log

        for reason in ("one", "two", "three"):
            security_log.record(security_log.LOGIN_FAILED, reason=reason)
        path = security_log.log_path()
        lines = path.read_text(encoding="utf-8").splitlines()
        del lines[1]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        ok, _checked, reason = security_log.verify_chain()
        assert not ok and "does not follow" in reason

    def test_appending_a_forged_entry_breaks_the_chain(self) -> None:
        from apps.engine import security_log

        security_log.record(security_log.LOGIN_FAILED, reason="one")
        path = security_log.log_path()
        forged = {
            "at": "2026-01-01T00:00:00Z", "event": "login_succeeded",
            "account": "", "reason": "", "detail": "", "app_version": "0.11.0",
            "prev": "0" * 64, "hash": "0" * 64,
        }
        path.write_text(
            path.read_text(encoding="utf-8") + json.dumps(forged) + "\n",
            encoding="utf-8",
        )
        ok, _checked, reason = security_log.verify_chain()
        assert not ok
        assert "line 2" in reason
