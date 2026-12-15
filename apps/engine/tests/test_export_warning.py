from __future__ import annotations

import pytest

from apps.engine import settings
from apps.engine.db import reset_engine


@pytest.fixture
def library(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def test_no_external_output_folder_needs_no_warning(library):
    assert settings.output_writes_outside_library() is False
    assert settings.pack_export_warning_required() is False


def test_external_output_warns_until_acknowledged_and_can_be_reset(library):
    chosen = library / "chosen-exports"
    settings.set_output_root(str(chosen))

    assert settings.output_writes_outside_library() is True
    assert settings.pack_export_warning_required() is True
    assert settings.is_export_warning_acknowledged() is False

    settings.acknowledge_export_warning()
    assert settings.is_export_warning_acknowledged() is True
    assert settings.pack_export_warning_required() is False

    settings.reset_export_warning_acknowledgement()
    assert settings.pack_export_warning_required() is True


def test_output_folder_inside_the_library_does_not_warn(library):
    inside = settings.get_library_path() / "packs"
    settings.set_output_root(str(inside))

    assert settings.output_writes_outside_library() is False
    assert settings.pack_export_warning_required() is False


def test_acknowledgement_is_per_profile(library, monkeypatch, tmp_path):
    settings.set_output_root(str(library / "chosen-exports"))
    settings.acknowledge_export_warning()
    assert settings.pack_export_warning_required() is False

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "other-profile"))
    reset_engine()
    settings.set_output_root(str(tmp_path / "other-exports"))

    assert settings.pack_export_warning_required() is True


def test_only_a_real_true_acknowledgement_counted(library):
    settings.set_output_root(str(library / "chosen-exports"))
    settings.save_settings({settings.EXPORT_WARNING_SETTING: "yes"})
    assert settings.pack_export_warning_required() is True
    settings.save_settings({settings.EXPORT_WARNING_SETTING: False})
    assert settings.pack_export_warning_required() is True
