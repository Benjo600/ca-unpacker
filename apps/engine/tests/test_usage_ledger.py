"""Usage recording must never lose a charge or fake a dead session."""

from __future__ import annotations

import base64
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


def _signed_in(tmp_path, monkeypatch, access_token='header.payload.sig'):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth

    auth.login_via_tokens(access_token, "refresh-token")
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


def test_older_backend_leaves_batch_pending_instead_of_retrying_without_a_key(tmp_path, monkeypatch):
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

    assert len(calls) == 1
    assert calls[0]["operation_id"]
    assert result["files_used"] == 34
    assert auth.pending_files_used() == 27


def test_held_usage_is_sent_on_the_next_sync(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)
    auth._queue_usage(9, auth.get_session())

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
    auth._queue_usage(9, auth.get_session())

    def boom(name, body, session):
        raise httpx.RequestError("offline")

    monkeypatch.setattr(auth, "_call_function", boom)

    assert auth.flush_pending_usage() is False
    assert auth.pending_files_used() == 9


def test_quota_rejection_keeps_the_already_imported_batch_pending(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)

    def reject(name, body, session):
        raise httpx.HTTPStatusError(
            "conflict",
            request=httpx.Request("POST", "https://x"),
            response=_response(409, {"error": "Monthly file allowance reached"}),
        )

    monkeypatch.setattr(auth, "_call_function", reject)

    assert auth.record_usage(5)["files_used"] == 12
    assert auth.pending_files_used() == 5


def test_saved_login_is_reported_when_it_cannot_be_unlocked(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    from apps.engine import auth, settings

    assert auth.saved_login_unreadable() is False

    settings.save_settings(
        {"auth_refresh_token_enc": "not-a-real-token", "auth_access_token_enc": ""}
    )

    assert auth.saved_login_unreadable() is True
    assert auth.get_auth_state()["saved_login_unreadable"] is True


def test_committed_but_unacknowledged_batch_reuses_id_without_losing_next_import(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)
    committed = {}
    attempts = []

    def post(name, body, session):
        assert name == "record-usage"
        key = body["operation_id"]
        attempts.append(key)
        committed.setdefault(key, body["files_processed"])
        if len(attempts) == 1:
            raise httpx.RequestError("response lost")
        return {"files_used": 7 + sum(committed.values()), "file_limit": 100, "plan": "starter"}

    monkeypatch.setattr(auth, "_call_function", post)
    assert auth.record_usage(5)["files_used"] == 12
    assert auth.pending_files_used() == 5
    assert auth.record_usage(9)["files_used"] == 21
    assert list(committed.values()) == [5, 9]
    assert attempts[0] == attempts[1] != attempts[2]
    assert auth.pending_files_used() == 0


def test_month_rollover_does_not_move_unsynced_charges(tmp_path, monkeypatch):
    auth = _signed_in(tmp_path, monkeypatch)
    monkeypatch.setattr(auth, "_usage_month", lambda: "2026-12")
    auth.save_quota_cache({"files_used": 7, "file_limit": 100})
    monkeypatch.setattr(auth, "_network_available", lambda: False)
    assert auth.record_usage(5)["files_used"] == 12
    monkeypatch.setattr(auth, "_usage_month", lambda: "2027-01")
    assert auth.get_auth_state()["files_used"] == 0
    assert auth.get_auth_state()["usage_pending"] == 5
    monkeypatch.setattr(auth, "_call_function", lambda *args: pytest.fail("Do not backdate or mischarge"))
    assert auth.flush_pending_usage()
    assert len(auth._outbox()) == 1


def test_two_desktop_caches_converge_after_offline_queue_and_lost_ack(tmp_path, monkeypatch):
    subject = "00000000-0000-4000-8000-000000000093"
    claims = base64.urlsafe_b64encode(f'{{"sub":"{subject}"}}'.encode()).decode().rstrip("=")
    fake_token = f"header.{claims}.sig"
    auth = _signed_in(tmp_path / "device-a", monkeypatch, fake_token)
    month = "2026-12"
    receipts: dict[str, int] = {}
    attempts: list[str] = []
    used = 0
    lost_ack = False

    monkeypatch.setattr(auth, "_usage_month", lambda: month)

    def call(name, body, session):
        nonlocal used, lost_ack
        assert auth._usage_owner(session) == subject
        if name == "check-quota":
            return {"files_used": used, "file_limit": 100, "plan": "starter", "month": month}
        assert name == "record-usage"
        assert body["usage_month"] == month
        receipt = body["operation_id"]
        count = body["files_processed"]
        attempts.append(receipt)
        if receipt not in receipts:
            receipts[receipt] = count
            used += count
        else:
            assert receipts[receipt] == count
        if count == 2 and not lost_ack:
            lost_ack = True
            raise httpx.RequestError("response lost after commit")
        return {"files_used": used, "file_limit": 100, "plan": "starter"}

    monkeypatch.setattr(auth, "_call_function", call)
    # Each settings directory stands in for an independent desktop. The
    # backend below is shared between them, but there's no hosted account.
    auth.fetch_quota()
    monkeypatch.setattr(auth, "_network_available", lambda: False)
    assert auth.record_usage(2)["files_used"] == 2
    assert auth.get_auth_state()["usage_pending"] == 2
    assert used == 0

    _signed_in(tmp_path / "device-b", monkeypatch, fake_token)
    auth.fetch_quota()
    assert auth.record_usage(3)["files_used"] == 3
    assert auth.get_auth_state()["usage_pending"] == 0
    assert used == 3

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "device-a"))
    auth.fetch_quota()
    assert used == 5
    assert auth.get_auth_state()["usage_pending"] == 2

    auth.fetch_quota()
    assert auth.get_auth_state()["files_used"] == 5
    assert auth.get_auth_state()["usage_pending"] == 0
    assert attempts[0] != attempts[1] == attempts[2]
    assert sorted(receipts.values()) == [2, 3]

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "device-b"))
    auth.fetch_quota()
    assert auth.get_auth_state()["files_used"] == 5
    assert auth.get_auth_state()["usage_pending"] == 0
    assert len(attempts) == 3
