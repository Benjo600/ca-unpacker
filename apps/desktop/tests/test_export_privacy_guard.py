"""Plain-text client exports must never leave the library before consent.

Regression coverage for the reconciliation export consent bypass: every bridge
export path refuses with ``export_warning_required`` before writing anything,
an in-library export never prompts, and a post-write notice acknowledgement
cannot waive the pre-write consent.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.desktop import app, workspace_access
from apps.engine import auth, settings
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period


@pytest.fixture
def library(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(workspace_access, "_require_cloud_auth", lambda: False)
    monkeypatch.setattr(auth, "get_session", lambda: None)
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def _period():
    save_firm("Synthetic privacy firm")
    client = create_client("Synthetic privacy client", "27AAPFU0939F1ZV")
    return create_period(client["id"], "Jul 2026")["id"]


def test_external_recon_run_export_refuses_before_writing_until_acknowledged(
    library, monkeypatch
):
    period_id = _period()
    api = app.DesktopApi()
    external = library / "exports"
    assert api.set_output_folder(str(external))["ok"]

    calls: list[int] = []

    def fake_export(run_id: int) -> dict:
        calls.append(run_id)
        target = external / "Reconciliation" / "Reconciliation.xlsx"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("plaintext client workbook", encoding="utf-8")
        return {"xlsx": str(target), "folder": str(target.parent)}

    monkeypatch.setattr(app, "export_reconciliation", fake_export)
    status = api.get_export_warning_status()
    assert status["required"] is True
    assert status["acknowledged"] is False
    assert status["outside_library"] is True

    refused = api.export_recon_run(7)
    assert refused["ok"] is False
    assert refused["export_warning_required"] is True
    assert calls == []
    assert list(external.rglob("*")) == []
    assert api.get_export_notice()["pending"] is False

    # Accepting only the post-write notice must not waive the pre-write guard.
    assert api.acknowledge_export_notice()["acknowledged"] is True
    assert api.get_export_warning_status()["required"] is True
    repeated = api.export_recon_run(7)
    assert repeated["ok"] is False
    assert repeated["export_warning_required"] is True
    assert calls == []
    assert list(external.rglob("*")) == []

    assert api.acknowledge_export_warning()["ok"] is True
    assert api.get_export_warning_status()["required"] is False
    allowed = api.export_recon_run(7)
    assert allowed["ok"] is True, allowed
    assert calls == [7]
    assert (external / "Reconciliation" / "Reconciliation.xlsx").is_file()
    assert api.get_export_notice()["pending"] is False


def test_external_pack_recon_file_exports_refuse_before_writing(library, monkeypatch):
    period_id = _period()
    api = app.DesktopApi()
    external = library / "exports"
    assert api.set_output_folder(str(external))["ok"]
    pack_folder = external / "Synthetic privacy client" / "Jul 2026"

    written: list[Path] = []

    def fake_writer(path, **_kwargs):
        written.append(Path(path))
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text("plaintext client workbook", encoding="utf-8")
        return Path(path)

    monkeypatch.setattr(app, "get_period_pack", lambda _pid: {
        "path": str(pack_folder),
        "recon": {"counts": {}, "rows": []},
    })
    monkeypatch.setattr(app, "write_exceptions_workbook", fake_writer)
    monkeypatch.setattr(app, "write_audit_summary", fake_writer)
    monkeypatch.setattr(app, "_open_path", lambda _path: None)

    for method in (api.export_recon_exceptions, api.export_recon_audit_summary):
        refused = method(period_id)
        assert refused["ok"] is False
        assert refused["export_warning_required"] is True
    assert written == []
    assert list(external.rglob("*")) == []
    assert api.get_export_notice()["pending"] is False

    assert api.acknowledge_export_warning()["ok"] is True
    allowed = api.export_recon_exceptions(period_id)
    assert allowed["ok"] is True, allowed
    assert len(written) == 1
    assert written[0].is_file()
    assert written[0].is_relative_to(external)


def test_in_library_recon_exports_never_prompt(library, monkeypatch):
    period_id = _period()
    api = app.DesktopApi()
    inside = settings.get_library_path() / "packs" / "Synthetic privacy client" / "Jul 2026"
    assert settings.pack_export_warning_required() is False

    def fake_export(run_id: int) -> dict:
        inside.mkdir(parents=True, exist_ok=True)
        target = inside / "Reconciliation.xlsx"
        target.write_text("client workbook", encoding="utf-8")
        return {"xlsx": str(target), "folder": str(inside)}

    monkeypatch.setattr(app, "export_reconciliation", fake_export)
    monkeypatch.setattr(app, "get_period_pack", lambda _pid: {
        "path": str(inside),
        "recon": {"counts": {}, "rows": []},
    })

    def fake_writer(path, **_kwargs):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text("client workbook", encoding="utf-8")
        return Path(path)

    monkeypatch.setattr(app, "write_exceptions_workbook", fake_writer)
    monkeypatch.setattr(app, "write_audit_summary", fake_writer)
    monkeypatch.setattr(app, "_open_path", lambda _path: None)

    assert api.export_recon_run(7)["ok"] is True
    assert api.export_recon_exceptions(period_id)["ok"] is True
    assert api.export_recon_audit_summary(period_id)["ok"] is True
    assert api.get_export_notice()["pending"] is False
    assert settings.pack_export_warning_required() is False
