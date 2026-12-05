"""Usage recording must never lose a charge or fake a dead session."""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(autouse=True)
def _clean_network_cache(monkeypatch):
    from apps.engine import auth

    monkeypatch.setattr(auth, "_network_cache", None)


def _signed_in(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens("header.payload.sig", "refresh-token")
    auth.save_quota_cache(
        {
            "files_used": 7,
            "file_limit": 100,
            "plan": "starter",
            "synced_at": auth.datetime.now(auth.timezone.utc).isoformat(timespec="seconds"),
        }
    )
    monkeypatch.setattr(auth, "_network_available", lambda: True)
    return auth


def _response(status: int, body: dict) -> httpx.Response:
    return httpx.Response(
        status,
        json=body,
        request=httpx.Request("POST", "https://example.test/functions/v1/record-usage"),
    )


def test_a_rejected_batch_is_held_not_reported_as_a_dead_session(tmp_path, monkeypatch):
    """A 400 about the request shape used to read as "your session ended"."""
    auth = _signed_in(tmp_path, monkeypatch)

    def reject(name, body, session):
        raise httpx.HTTPStatusError(
            "bad request", request=httpx.Request("POST", "https://x"), response=_response(400, {"error": "Unexpected field"})
        )

    monkeypatch.setattr(auth, "_call_function", reject)

    result = auth.record_usage(27)

    assert result["files_used"] == 34, "the allowance must move even when the send fails"
    assert auth.pending_files_used() == 27
    assert auth.get_auth_state()["files_used"] == 34


def test_the_older_request_shape_is_retried_without_the_idempotency_key(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)
    calls: list[dict] = []

    def post(name, body, session):
        calls.append(dict(body))
        if "operation_id" in body:
            raise httpx.HTTPStatusError(
                "bad request",
                request=httpx.Request("POST", "https://x"),
                response=_response(400, {"error": "Unexpected field: operation_id"}),
            )
        return {"files_used": 34, "file_limit": 100, "plan": "starter"}

    monkeypatch.setattr(auth, "_call_function", post)

    result = auth.record_usage(27)

    assert [sorted(call) for call in calls] == [
        ["files_processed", "operation_id"],
        ["files_processed"],
    ]
    assert result["files_used"] == 34
    assert auth.pending_files_used() == 0


def test_held_usage_is_sent_on_the_next_sync(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)
    auth._set_pending_files_used(9)

    sent: list[int] = []

    def post(name, body, session):
        sent.append(body["files_processed"])
        return {"files_used": 16, "file_limit": 100, "plan": "starter"}

    monkeypatch.setattr(auth, "_call_function", post)

    assert auth.flush_pending_usage() is True
    assert sent == [9]
    assert auth.pending_files_used() == 0
    assert auth.get_auth_state()["files_used"] == 16


def test_a_failed_flush_keeps_the_held_usage(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)
    auth._set_pending_files_used(9)

    def boom(name, body, session):
        raise httpx.RequestError("offline")

    monkeypatch.setattr(auth, "_call_function", boom)

    assert auth.flush_pending_usage() is False
    assert auth.pending_files_used() == 9


def test_a_quota_rejection_still_raises_the_allowance_message(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)

    def reject(name, body, session):
        raise httpx.HTTPStatusError(
            "conflict",
            request=httpx.Request("POST", "https://x"),
            response=_response(409, {"error": "Monthly file allowance reached"}),
        )

    monkeypatch.setattr(auth, "_call_function", reject)

    with pytest.raises(ValueError, match="over that limit"):
        auth.record_usage(5)


def test_saved_login_is_reported_when_it_cannot_be_unlocked(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth, settings

    assert auth.saved_login_unreadable() is False

    settings.save_settings(
        {"auth_refresh_token_enc": "not-a-real-token", "auth_access_token_enc": ""}
    )

    assert auth.saved_login_unreadable() is True
    assert auth.get_auth_state()["saved_login_unreadable"] is True
