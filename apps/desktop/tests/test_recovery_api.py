"""Bridge contract for the Recovery key screen."""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.desktop import app as desktop_app
from apps.engine import crypto, recovery_key
from apps.engine.db import reset_engine


class FakeWindow:
    def __init__(self, result):
        self.result = result
        self.calls: list[dict] = []

    def create_file_dialog(self, dialog_type, **options):
        self.calls.append({"type": dialog_type, **options})
        return self.result


@pytest.fixture
def library(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def _use_window(monkeypatch, result):
    window = FakeWindow(result)
    monkeypatch.setattr(desktop_app, "_WINDOW", window)
    return window


def test_status_reports_no_export_yet(library):
    result = desktop_app.DesktopApi().get_recovery_status()
    assert result["ok"] is True
    assert result["keyring_ok"] is True
    assert result["exported_at"] == ""
    assert result["needs_export"] is True


def test_export_uses_the_save_dialog_and_records_the_file(library, monkeypatch):
    dest = library / "recovery.carecovery"
    window = _use_window(monkeypatch, [str(dest)])
    result = desktop_app.DesktopApi().export_recovery_key("a long passphrase")
    assert result["ok"] is True, result
    assert Path(result["path"]) == dest
    assert dest.is_file()
    assert dest.read_bytes().startswith(crypto.MAGIC)
    assert result["keys"] == 1
    assert any(call.get("save_filename") for call in window.calls)

    status = desktop_app.DesktopApi().get_recovery_status()
    assert status["export_present"] is True
    assert status["needs_export"] is False


def test_a_short_passphrase_stops_before_the_dialog(library, monkeypatch):
    window = _use_window(monkeypatch, [str(library / "recovery.carecovery")])
    result = desktop_app.DesktopApi().export_recovery_key("short")
    assert result["ok"] is False
    assert "12 characters" in result["error"]
    assert window.calls == []
    assert not (library / "recovery.carecovery").exists()


def test_a_cancelled_save_is_not_an_error(library, monkeypatch):
    _use_window(monkeypatch, None)
    result = desktop_app.DesktopApi().export_recovery_key("a long passphrase")
    assert result == {"ok": False, "cancelled": True}


def test_restore_requires_a_file_chosen_in_this_window(library):
    source = library / "recovery.carecovery"
    source.write_bytes(crypto.export_recovery("a long passphrase"))
    result = desktop_app.DesktopApi().verify_recovery_file(
        str(source), "a long passphrase"
    )
    assert result["ok"] is False
    assert "Choose the recovery key file again" in result["error"]


def test_pick_check_and_restore_on_a_fresh_profile(library, monkeypatch):
    api = desktop_app.DesktopApi()
    secret = crypto.encrypt(b"old client document")
    source = library / "recovery.carecovery"
    source.write_bytes(crypto.export_recovery("a long passphrase"))

    # A copied library on a new profile: the key file exists but cannot open.
    crypto._key_path().write_text("sealed on another profile", encoding="utf-8")
    assert api.get_recovery_status()["keyring_ok"] is False

    _use_window(monkeypatch, [str(source)])
    picked = api.pick_recovery_file()
    assert picked == {"ok": True, "path": str(source)}

    checked = api.verify_recovery_file(str(source), "a long passphrase")
    assert checked["ok"] is True, checked
    assert checked["local_keyring_readable"] is False

    restored = api.import_recovery_file(str(source), "a long passphrase")
    assert restored["ok"] is True, restored
    assert restored["replaced"] is True
    assert crypto.decrypt(secret) == b"old client document"
    assert api.get_recovery_status()["restored_at"]


def test_a_different_library_needs_the_replace_flag(library, monkeypatch):
    api = desktop_app.DesktopApi()
    secret = crypto.encrypt(b"other library document")
    source = library / "recovery.carecovery"
    source.write_bytes(crypto.export_recovery("a long passphrase"))
    crypto._key_path().unlink()
    crypto.keyring()  # an unrelated, readable keyring

    _use_window(monkeypatch, [str(source)])
    assert api.pick_recovery_file()["ok"] is True
    checked = api.verify_recovery_file(str(source), "a long passphrase")
    assert checked["ok"] is True
    assert checked["needs_replace"] is True

    refused = api.import_recovery_file(str(source), "a long passphrase")
    assert refused["ok"] is False
    assert "different library" in refused["error"]

    restored = api.import_recovery_file(
        str(source), "a long passphrase", replace=True
    )
    assert restored["ok"] is True
    assert restored["replaced"] is True
    assert crypto.decrypt(secret) == b"other library document"


def test_a_wrong_passphrase_is_refused(library, monkeypatch):
    api = desktop_app.DesktopApi()
    source = library / "recovery.carecovery"
    source.write_bytes(crypto.export_recovery("the correct passphrase"))
    _use_window(monkeypatch, [str(source)])
    assert api.pick_recovery_file()["ok"] is True

    result = api.verify_recovery_file(str(source), "the wrong passphrase")
    assert result["ok"] is False
    assert "does not open" in result["error"]

    result = api.import_recovery_file(str(source), "the wrong passphrase")
    assert result["ok"] is False


def test_suggested_name_uses_the_recovery_suffix(library):
    name = recovery_key.suggested_filename()
    assert name.endswith(recovery_key.RECOVERY_SUFFIX)
    assert name.startswith("CA Unpacker recovery key")
