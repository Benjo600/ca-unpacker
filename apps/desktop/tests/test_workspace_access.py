from types import SimpleNamespace

from apps.desktop import workspace_access as guard

A = "00000000-0000-4000-8000-000000000001"
B = "00000000-0000-4000-8000-000000000002"


def setup_fixture(monkeypatch, tmp_path):
    monkeypatch.setattr(guard, "_require_cloud_auth", lambda: True)
    monkeypatch.setattr(guard, "get_library_path", lambda: tmp_path)
    settings = {}
    monkeypatch.setattr(guard, "load_settings", lambda: dict(settings))
    monkeypatch.setattr(guard, "save_settings", settings.update)
    session = {"generation": "a", "access_token": "test only"}
    monkeypatch.setattr(guard.auth, "get_session", lambda: dict(session) if session else None)
    monkeypatch.setattr(guard, "_verify_retry_after", {})
    return settings, session


def test_verified_empty_workspace_is_not_assigned_to_a_second_account(monkeypatch, tmp_path):
    settings, session = setup_fixture(monkeypatch, tmp_path)
    monkeypatch.setattr(guard.httpx, "get", lambda *_a, **_kw: SimpleNamespace(
        raise_for_status=lambda: None, json=lambda: {"id": A if session["generation"] == "a" else B}
    ))
    assert guard.workspace_access() == "allowed"
    assert settings[guard.OWNER_KEY] == A
    assert guard.workspace_access() == "allowed"
    session["generation"] = "b"
    assert guard.workspace_access() == "mismatch"
    assert settings[guard.OWNER_KEY] == A
    session.clear()
    assert guard.workspace_access() == "signed_out"


def test_legacy_database_is_preserved_and_never_bound_automatically(monkeypatch, tmp_path):
    settings, _ = setup_fixture(monkeypatch, tmp_path)
    (tmp_path / "app.db").write_bytes(b"synthetic workspace data")

    def unexpected(*_a, **_kw):
        raise AssertionError("legacy custody must be checked before auth network access")

    monkeypatch.setattr(guard.httpx, "get", unexpected)
    assert guard.workspace_access() == "legacy"
    assert guard.OWNER_KEY not in settings
    assert (tmp_path / "app.db").read_bytes() == b"synthetic workspace data"


def test_signed_out_bridge_denies_all_non_allowlisted_calls(monkeypatch, tmp_path):
    import inspect
    from apps.desktop.app import DesktopApi

    _, session = setup_fixture(monkeypatch, tmp_path)
    session.clear()
    api = DesktopApi()
    assert not api.get_dashboard()["ok"]
    assert not api.wipe_and_reset()["ok"]
    assert "period_id" in inspect.getfullargspec(DesktopApi.get_period_desk).args


def test_library_source_names_are_relative_regular_files(monkeypatch, tmp_path):
    import pytest
    from apps.engine import library

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    base = library.files_root()
    source = base / "work" / "invoice.pdf"
    source.parent.mkdir()
    source.write_bytes(b"synthetic")
    assert library.resolve_storage_key("work/invoice.pdf") == source
    for name in ("", "/work/invoice.pdf", "D:/invoice.pdf", "work/"):
        with pytest.raises(ValueError):
            library.resolve_storage_key(name)

def test_first_signin_audit_log_does_not_make_new_workspace_legacy(monkeypatch, tmp_path):
    from apps.engine import security_log

    settings, _ = setup_fixture(monkeypatch, tmp_path)
    monkeypatch.setattr(security_log, "get_library_path", lambda: tmp_path)
    monkeypatch.setattr(security_log, "MAX_BYTES", 1)
    security_log.record(security_log.LOGIN_FAILED, email="synthetic@example.test")
    security_log.record(security_log.LOGIN_SUCCEEDED, email="synthetic@example.test")
    assert (tmp_path / "security.log").is_file()
    assert (tmp_path / "security.log.1").is_file()
    monkeypatch.setattr(guard.httpx, "get", lambda *_a, **_kw: SimpleNamespace(
        raise_for_status=lambda: None, json=lambda: {"id": A}
    ))

    assert guard.workspace_access() == "allowed"
    assert settings[guard.OWNER_KEY] == A
    assert (tmp_path / "security.log.1").is_file()
