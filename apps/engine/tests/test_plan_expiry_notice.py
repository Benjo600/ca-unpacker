from datetime import date

import pytest

from apps.engine import auth


@pytest.mark.parametrize(
    ("end", "expected"),
    [
        (None, None),
        ("2026-02-30", None),
        ("20261207", None),
        ("2026-12-15", None),
        ("2026-12-14", "in 7 days"),
        ("2026-12-08", "in 1 day"),
        ("2026-12-07", "ends today"),
        ("2026-12-06", "ended on"),
    ],
)
def test_notice_checks_calendar_day(end, expected):
    result = auth._paid_through_notice(end, today=date(2026, 12, 7))
    if expected is None:
        assert result is None
    else:
        assert result is not None and expected in result


def test_offline_never_calls_cached_date_current():
    text = auth._paid_through_notice(
        "2026-12-06", today=date(2026, 12, 7), stale=True,
    )
    assert text and "Last saved" in text and "Connect to check" in text


def test_explicit_clear_and_usage_refresh(monkeypatch):
    settings = {"auth_generation": "one"}
    monkeypatch.setattr(auth, "load_settings", lambda: dict(settings))
    monkeypatch.setattr(auth, "save_settings", settings.update)
    monkeypatch.setattr(auth, "_session_is_current", lambda session: session["generation"] == settings["auth_generation"])
    session = {"generation": "one"}
    auth._save_current_quota(session, {"plan": "starter", "plan_paid_through": "2026-12-31"})
    assert auth._save_current_quota(session, {"files_used": 3})["plan_paid_through"] == "2026-12-31"
    assert "plan_paid_through" not in auth._save_current_quota(session, {"plan_paid_through": None})
    auth._save_current_quota(session, {"plan_paid_through": "2026-12-31"})
    settings["auth_generation"] = "two"
    assert auth.load_quota_cache() == {}
    with pytest.raises(auth._InvalidSession):
        auth._save_current_quota(session, {"plan_paid_through": "2026-12-31"})
