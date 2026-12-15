"""Bridge contract for the one-time export notice."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from apps.desktop import app as desktop_app
from apps.engine import export_notice
from apps.engine.db import reset_engine


@pytest.fixture
def library(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def test_status_is_clean_before_any_external_export(library):
    api = desktop_app.DesktopApi()
    result = api.get_export_notice()
    assert result["ok"] is True
    assert result["pending"] is False
    assert result["acknowledged"] is False
    assert result["points"]


def test_pending_notice_is_acknowledged_once(library):
    api = desktop_app.DesktopApi()
    export_notice.note_export_written(library / "exports" / "Acme" / "Jul")
    pending = api.get_export_notice()
    assert pending["ok"] is True
    assert pending["pending"] is True
    assert "encrypted" in pending["summary"].lower()

    acknowledged = api.acknowledge_export_notice()
    assert acknowledged["ok"] is True
    assert acknowledged["acknowledged"] is True
    assert acknowledged["pending"] is False
    assert acknowledged["acknowledged_at"]
    assert api.get_export_notice()["pending"] is False


def test_bridge_exposes_no_file_or_client_details(library):
    api = desktop_app.DesktopApi()
    export_notice.note_export_written(library / "exports" / "Acme" / "Jul")
    result = api.get_export_notice()
    assert "Acme" not in str(result)
    assert str(library) not in str(result)
