from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _isolated_login(tmp_path, monkeypatch):
    """Its own settings file per test, and no half-finished login carried over."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    monkeypatch.setattr(auth, "_network_cache", None)
    auth._clear_pending_mfa()
    yield
    auth._clear_pending_mfa()


def _jwt(email: str = "owner@example.com", aal: str = "aal1") -> str:
    claims = {"email": email, "aal": aal, "exp": 4102444800}
    payload = base64.urlsafe_b64encode(json.dumps(claims).encode("utf-8"))
    return "header." + payload.decode("ascii").rstrip("=") + ".sig"


def _factor(
    factor_id: str = "factor-1",
    name: str = "Priya's phone",
    status: str = "verified",
) -> dict:
    return {
        "id": factor_id,
        "factor_type": "totp",
        "status": status,
        "friendly_name": name,
    }


def _grant(factors: list | None = None, email: str = "owner@example.com") -> dict:
    """A password-grant response shaped like GoTrue's."""
    payload: dict = {
        "access_token": _jwt(email),
        "refresh_token": "refresh-aal1",
    }
    if factors is not None:
        payload["user"] = {"id": "user-1", "email": email, "factors": factors}
    return payload


def _grant_without_factors(email: str = "owner@example.com") -> dict:
    """GoTrue's user, but with the factors left out of the response."""
    return {
        "access_token": _jwt(email),
        "refresh_token": "refresh-aal1",
        "user": {"id": "user-1", "email": email},
    }


class _Gateway:
    """Stands in for GoTrue's MFA endpoints and records what was called."""

    def __init__(self, routes: dict):
        self.routes = routes
        self.calls: list[tuple[str, str, object]] = []
        self.sessions: list[dict] = []

    def __call__(self, method, path, body, session):
        self.calls.append((method, path, body))
        self.sessions.append(dict(session or {}))
        try:
            answer = self.routes[(method, path)]
        except KeyError:
            raise AssertionError(f"unexpected call {method} {path}") from None
        return answer() if callable(answer) else answer

    def paths(self) -> list[str]:
        return [call[1] for call in self.calls]


def _start_pending_sign_in(monkeypatch, email: str = "owner@example.com") -> dict:
    """Take a sign-in as far as the code prompt."""
    from apps.engine import auth

    monkeypatch.setattr(
        auth,
        "_post_auth",
        lambda path, body, session=None: _grant([_factor()], email=email),
    )
    return auth.sign_in_with_password(email, "hunter22")


def _signed_in(monkeypatch) -> None:
    from apps.engine import auth

    auth.login_via_tokens(_jwt(), "refresh-aal1")


def test_sign_in_without_a_second_factor_behaves_as_before(monkeypatch):
    from apps.engine import auth
    from apps.engine.settings import load_settings

    monkeypatch.setattr(
        auth, "_post_auth", lambda path, body, session=None: _grant([])
    )
    gateway = _Gateway({})
    monkeypatch.setattr(auth, "_auth_request", gateway)

    state = auth.sign_in_with_password("owner@example.com", "hunter22")

    assert state["signed_in"] is True
    assert "mfa_required" not in state
    assert auth.get_session() is not None
    assert load_settings().get("auth_refresh_token_enc")
    # The factors arrived with the token response, so no extra round trip.
    assert gateway.calls == []


def test_sign_in_with_a_verified_factor_stops_for_the_code(monkeypatch):
    from apps.engine import auth
    from apps.engine.settings import load_settings

    state = _start_pending_sign_in(monkeypatch)

    assert state == {
        "signed_in": False,
        "mfa_required": True,
        "email": "owner@example.com",
        "factors": [{"id": "factor-1", "name": "Priya's phone"}],
    }
    # A login that never passed the second step must not reach the disk.
    stored = load_settings()
    assert not stored.get("auth_access_token")
    assert not stored.get("auth_access_token_enc")
    assert not stored.get("auth_refresh_token_enc")
    assert auth.get_session() is None
    assert auth.get_auth_state()["signed_in"] is False
    # It is held in memory instead, ready for the code.
    pending = auth._pending_mfa()
    assert pending is not None
    assert pending["refresh_token"] == "refresh-aal1"
    assert pending["factor_id"] == "factor-1"


def test_a_token_response_without_a_user_signs_in_as_before(monkeypatch):
    """GoTrue always sends the user; a stripped response must not lock anyone out."""
    from apps.engine import auth

    monkeypatch.setattr(
        auth, "_post_auth", lambda path, body, session=None: _grant()
    )
    gateway = _Gateway({})
    monkeypatch.setattr(auth, "_auth_request", gateway)

    state = auth.sign_in_with_password("owner@example.com", "hunter22")

    assert state["signed_in"] is True
    assert gateway.calls == []


def test_an_unverified_factor_does_not_block_sign_in(monkeypatch):
    from apps.engine import auth

    monkeypatch.setattr(
        auth,
        "_post_auth",
        lambda path, body, session=None: _grant([_factor(status="unverified")]),
    )

    state = auth.sign_in_with_password("owner@example.com", "hunter22")

    assert state["signed_in"] is True
    assert auth._pending_mfa() is None


def test_factors_are_read_with_the_new_aal1_token_when_the_grant_omits_them(
    monkeypatch,
):
    from apps.engine import auth

    monkeypatch.setattr(
        auth,
        "_post_auth",
        lambda path, body, session=None: _grant_without_factors(),
    )
    gateway = _Gateway(
        {("GET", "/auth/v1/user"): (200, {"id": "user-1", "factors": [_factor()]})}
    )
    monkeypatch.setattr(auth, "_auth_request", gateway)

    state = auth.sign_in_with_password("owner@example.com", "hunter22")

    assert state["mfa_required"] is True
    assert gateway.paths() == ["/auth/v1/user"]
    assert gateway.sessions[0]["access_token"] == _jwt()


def test_a_failed_factor_read_does_not_block_sign_in(monkeypatch):
    """Offline on the read must not turn a correct password into an error."""
    from apps.engine import auth

    monkeypatch.setattr(
        auth,
        "_post_auth",
        lambda path, body, session=None: _grant_without_factors(),
    )

    def offline(method, path, body, session):
        raise ValueError(auth._NO_CONNECTION_MESSAGE)

    monkeypatch.setattr(auth, "_auth_request", offline)

    state = auth.sign_in_with_password("owner@example.com", "hunter22")

    assert state["signed_in"] is True
    assert auth.get_session() is not None


def test_correct_code_finishes_the_sign_in_with_the_upgraded_session(monkeypatch):
    from apps.engine import auth
    from apps.engine.settings import load_settings

    _start_pending_sign_in(monkeypatch)
    gateway = _Gateway(
        {
            ("POST", "/auth/v1/factors/factor-1/challenge"): (200, {"id": "challenge-1"}),
            ("POST", "/auth/v1/factors/factor-1/verify"): (
                200,
                {
                    "access_token": _jwt(aal="aal2"),
                    "refresh_token": "refresh-aal2",
                },
            ),
        }
    )
    monkeypatch.setattr(auth, "_auth_request", gateway)

    state = auth.verify_mfa_code("123 456")

    assert state["signed_in"] is True
    assert state["email"] == "owner@example.com"
    session = auth.get_session()
    assert session is not None
    assert session["refresh_token"] == "refresh-aal2"
    assert gateway.calls[1][2] == {"challenge_id": "challenge-1", "code": "123456"}
    assert auth._pending_mfa() is None
    # The code was used once and is nowhere on disk.
    assert "123456" not in json.dumps(load_settings())


def test_a_wrong_code_keeps_the_pending_login_for_a_retry(monkeypatch):
    from apps.engine import auth

    _start_pending_sign_in(monkeypatch)
    wrong = _Gateway(
        {
            ("POST", "/auth/v1/factors/factor-1/challenge"): (200, {"id": "challenge-1"}),
            ("POST", "/auth/v1/factors/factor-1/verify"): (
                403,
                {
                    "error_code": "mfa_verification_failed",
                    "msg": "Invalid TOTP code entered",
                },
            ),
        }
    )
    monkeypatch.setattr(auth, "_auth_request", wrong)

    with pytest.raises(ValueError, match="not accepted"):
        auth.verify_mfa_code("000000")

    assert auth._pending_mfa() is not None
    assert auth.get_session() is None

    # The same pending login still works on the next, correct attempt.
    monkeypatch.setattr(
        auth,
        "_auth_request",
        _Gateway(
            {
                ("POST", "/auth/v1/factors/factor-1/challenge"): (
                    200,
                    {"id": "challenge-2"},
                ),
                ("POST", "/auth/v1/factors/factor-1/verify"): (
                    200,
                    {
                        "access_token": _jwt(aal="aal2"),
                        "refresh_token": "refresh-aal2",
                    },
                ),
            }
        ),
    )
    assert auth.verify_mfa_code("123456")["signed_in"] is True


def test_an_expired_code_reads_differently_from_a_wrong_one(monkeypatch):
    from apps.engine import auth

    _start_pending_sign_in(monkeypatch)
    monkeypatch.setattr(
        auth,
        "_auth_request",
        _Gateway(
            {
                ("POST", "/auth/v1/factors/factor-1/challenge"): (
                    200,
                    {"id": "challenge-1"},
                ),
                ("POST", "/auth/v1/factors/factor-1/verify"): (
                    422,
                    {
                        "error_code": "mfa_challenge_expired",
                        "msg": "MFA challenge has expired",
                    },
                ),
            }
        ),
    )

    with pytest.raises(ValueError) as expired:
        auth.verify_mfa_code("123456")

    assert "expired" in str(expired.value)
    assert str(expired.value) != auth._MFA_WRONG_CODE
    assert auth._pending_mfa() is not None


def test_a_code_with_no_sign_in_in_progress_asks_the_user_to_start_again():
    from apps.engine import auth

    with pytest.raises(ValueError, match="Start signing in again"):
        auth.verify_mfa_code("123456")


def test_a_code_is_required():
    from apps.engine import auth

    auth._remember_pending_mfa(_jwt(), "refresh-aal1", "owner@example.com", "factor-1")

    with pytest.raises(ValueError, match="6-digit code"):
        auth.verify_mfa_code("   ")


def test_mfa_enroll_returns_the_qr_and_secret_untouched(monkeypatch):
    from apps.engine import auth

    _signed_in(monkeypatch)
    qr = "data:image/svg+xml;utf-8,<svg xmlns='http://www.w3.org/2000/svg'></svg>"
    gateway = _Gateway(
        {
            ("POST", "/auth/v1/factors"): (
                200,
                {
                    "id": "factor-9",
                    "type": "totp",
                    "totp": {
                        "qr_code": qr,
                        "secret": "ABCDEF123456",
                        "uri": "otpauth://totp/CA%20Unpacker?secret=ABCDEF123456",
                    },
                },
            )
        }
    )
    monkeypatch.setattr(auth, "_auth_request", gateway)

    result = auth.mfa_enroll("Priya's phone")

    assert result["factor_id"] == "factor-9"
    assert result["qr_code"] == qr
    assert result["secret"] == "ABCDEF123456"
    assert result["uri"].startswith("otpauth://")
    assert gateway.calls[0][2] == {
        "factor_type": "totp",
        "friendly_name": "Priya's phone",
    }


def test_mfa_enroll_confirm_needs_the_right_code(monkeypatch):
    from apps.engine import auth

    _signed_in(monkeypatch)
    monkeypatch.setattr(
        auth,
        "_auth_request",
        _Gateway(
            {
                ("POST", "/auth/v1/factors/factor-9/challenge"): (
                    200,
                    {"id": "challenge-1"},
                ),
                ("POST", "/auth/v1/factors/factor-9/verify"): (
                    422,
                    {
                        "error_code": "mfa_verification_failed",
                        "msg": "Invalid TOTP code entered",
                    },
                ),
            }
        ),
    )

    with pytest.raises(ValueError, match="not accepted"):
        auth.mfa_enroll_confirm("factor-9", "111111")

    session = auth.get_session()
    assert session is not None
    assert session["refresh_token"] == "refresh-aal1"


def test_mfa_enroll_confirm_persists_the_upgraded_session(monkeypatch):
    from apps.engine import auth

    _signed_in(monkeypatch)
    monkeypatch.setattr(
        auth,
        "_auth_request",
        _Gateway(
            {
                ("POST", "/auth/v1/factors/factor-9/challenge"): (
                    200,
                    {"id": "challenge-1"},
                ),
                ("POST", "/auth/v1/factors/factor-9/verify"): (
                    200,
                    {
                        "access_token": _jwt(aal="aal2"),
                        "refresh_token": "refresh-aal2",
                    },
                ),
            }
        ),
    )

    state = auth.mfa_enroll_confirm("factor-9", "123456")

    assert state["signed_in"] is True
    assert auth.get_session()["refresh_token"] == "refresh-aal2"


def test_mfa_disable_removes_the_factor_and_reports_the_new_status(monkeypatch):
    from apps.engine import auth

    _signed_in(monkeypatch)
    gateway = _Gateway(
        {
            ("DELETE", "/auth/v1/factors/factor-1"): (200, {}),
            ("GET", "/auth/v1/user"): (200, {"id": "user-1", "factors": []}),
        }
    )
    monkeypatch.setattr(auth, "_auth_request", gateway)

    assert auth.mfa_disable("factor-1") == {"enabled": False, "factors": []}
    assert gateway.paths() == ["/auth/v1/factors/factor-1", "/auth/v1/user"]


def test_mfa_disable_needs_a_factor_id(monkeypatch):
    from apps.engine import auth

    _signed_in(monkeypatch)
    called = _Gateway({})
    monkeypatch.setattr(auth, "_auth_request", called)

    with pytest.raises(ValueError, match="no longer on this account"):
        auth.mfa_disable("  ")

    assert called.calls == []


def test_mfa_status_lists_the_enrolled_apps(monkeypatch):
    from apps.engine import auth

    _signed_in(monkeypatch)
    gateway = _Gateway(
        {
            ("GET", "/auth/v1/user"): (
                200,
                {
                    "id": "user-1",
                    "factors": [
                        _factor(),
                        _factor(factor_id="factor-2", name="Old tablet"),
                        _factor(factor_id="factor-3", status="unverified"),
                    ],
                },
            )
        }
    )
    monkeypatch.setattr(auth, "_auth_request", gateway)

    status = auth.mfa_status()

    assert status["enabled"] is True
    assert [factor["id"] for factor in status["factors"]] == [
        "factor-1",
        "factor-2",
        "factor-3",
    ]
    assert set(status["factors"][0]) == {"id", "name", "verified"}
    # No secrets or codes ever leave this function.
    assert "secret" not in json.dumps(status)


def test_managing_two_factor_needs_a_session():
    from apps.engine import auth

    for call in (
        auth.mfa_status,
        auth.mfa_enroll,
        lambda: auth.mfa_enroll_confirm("factor-1", "123456"),
        lambda: auth.mfa_disable("factor-1"),
    ):
        with pytest.raises(ValueError, match="Sign in to manage"):
            call()


def test_offline_offers_the_connection_message(monkeypatch):
    import httpx

    from apps.engine import auth

    class _OfflineClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def request(self, *args, **kwargs):
            raise httpx.ConnectError("no route to host")

        def get(self, *args, **kwargs):
            raise httpx.ConnectError("no route to host")

        def post(self, *args, **kwargs):
            raise httpx.ConnectError("no route to host")

        def delete(self, *args, **kwargs):
            raise httpx.ConnectError("no route to host")

    monkeypatch.setattr(httpx, "Client", _OfflineClient)
    _signed_in(monkeypatch)

    with pytest.raises(ValueError, match="Could not reach the server"):
        auth.mfa_status()
    with pytest.raises(ValueError, match="Could not reach the server"):
        auth.mfa_enroll()

    auth._remember_pending_mfa(
        _jwt(), "refresh-aal1", "owner@example.com", "factor-1"
    )
    with pytest.raises(ValueError, match="Could not reach the server"):
        auth.verify_mfa_code("123456")

    # The half-finished login survives a dropped connection for the retry.
    assert auth._pending_mfa() is not None


def test_login_with_password_also_stops_for_the_second_factor(monkeypatch):
    from apps.engine import auth

    monkeypatch.setattr(
        auth,
        "_post_auth",
        lambda path, body, session=None: _grant([_factor()]),
    )
    monkeypatch.setattr(
        auth, "fetch_quota", lambda: pytest.fail("no session to fetch quota for")
    )
    monkeypatch.setattr(
        auth, "send_heartbeat", lambda: pytest.fail("no session to heartbeat for")
    )

    state = auth.login_with_password("owner@example.com", "hunter22")

    assert state["signed_in"] is False
    assert state["mfa_required"] is True
    assert auth.get_session() is None


def test_logout_forgets_a_half_finished_login(monkeypatch):
    from apps.engine import auth

    auth._remember_pending_mfa(
        _jwt(), "refresh-aal1", "owner@example.com", "factor-1"
    )
    monkeypatch.setattr(auth, "_network_available", lambda: False)

    auth.logout()

    assert auth._pending_mfa() is None
    with pytest.raises(ValueError, match="Start signing in again"):
        auth.verify_mfa_code("123456")


def test_recovery_note_is_a_plain_sentence():
    from apps.engine import auth

    note = auth.recovery_note()

    assert isinstance(note, str)
    assert "backup codes" in note
    assert "another device" in note
    assert "dashboard" in note
