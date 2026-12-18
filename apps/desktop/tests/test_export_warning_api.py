"""Bridge contract for the one-time external export warning (E-07)."""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.desktop import app, workspace_access
from apps.engine import auth, dump, settings
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.periods import create_period
from apps.engine.tests.test_stage3_bank import write_hdfc


@pytest.fixture
def library(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(workspace_access, "_require_cloud_auth", lambda: False)
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(app.updates, "assert_update_allows_ingest", lambda: None)
    monkeypatch.setattr(app, "assert_can_ingest", lambda _: None)
    monkeypatch.setattr(dump, "assert_can_ingest", lambda _: None)
    monkeypatch.setattr(app, "_run_job_thread", lambda _, run: run())
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def _period():
    client = create_client("Synthetic export client")
    return create_period(client["id"], "Jul 2026")["id"]


def _first_external_pack(library):
    api = app.DesktopApi()
    external = library / "exports"
    assert api.set_output_folder(str(external))["ok"]
    source_dir = library / "source"
    source_dir.mkdir()
    source = write_hdfc(source_dir)
    api._grant_paths([source])
    period_id = _period()

    status = api.get_export_warning_status()
    assert status["ok"] is True
    assert status["required"] is True
    assert status["outside_library"] is True
    assert status["acknowledged"] is False
    assert status["guidance"]

    first = api.start_dump(period_id, [str(source)])
    assert first["ok"] is False
    assert first["export_warning_required"] is True
    again = api.start_dump(period_id, [str(source)])
    assert again["ok"] is False and again["export_warning_required"] is True
    assert list(external.rglob("*")) == []
    assert api.get_period_desk(period_id)["files"] == []

    acknowledged = api.acknowledge_export_warning()
    assert acknowledged["ok"] is True
    assert acknowledged["required"] is False

    started = api.start_dump(period_id, [str(source)])
    assert started["ok"] is True, started
    pack = api.get_period_desk(period_id)["pack"]
    assert pack and pack["exists"] is True
    assert Path(pack["path"]).is_relative_to(external)
    assert (Path(pack["path"]) / "pack_summary.json").is_file()
    assert api.get_export_warning_status()["required"] is False
    notice = api.get_export_notice()
    assert notice["acknowledged"] is True
    assert notice["pending"] is False

    return api, period_id


def test_external_pack_write_waits_for_acknowledgement_once(library):
    _first_external_pack(library)


def test_later_writes_do_not_ask_again(library):
    api, period_id = _first_external_pack(library)
    rebuilt = api.reparse_period(period_id)
    assert rebuilt["ok"] is True, rebuilt


def test_pack_inside_the_library_needs_no_warning(library):
    api = app.DesktopApi()
    source_dir = library / "source"
    source_dir.mkdir()
    source = write_hdfc(source_dir)
    api._grant_paths([source])
    period_id = _period()

    started = api.start_dump(period_id, [str(source)])
    assert started["ok"] is True, started
    pack = api.get_period_desk(period_id)["pack"]
    assert pack and pack["exists"] is True
    assert Path(pack["path"]).is_relative_to(settings.get_library_path())
    assert api.get_export_warning_status()["required"] is False


def test_post_write_notice_cannot_waive_pre_write_consent(library):
    api = app.DesktopApi()
    assert api.set_output_folder(str(library / "exports"))["ok"]
    assert api.acknowledge_export_notice()["acknowledged"] is True
    assert api.get_export_warning_status()["required"] is True
