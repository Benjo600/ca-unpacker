import os
import time

from apps.engine import private_staging, privacy_logs


def test_diagnostics_exclude_exception_values_and_frame_paths():
    def fails():
        try:
            raise OSError("could not load C:/Clients/Private Name.pdf with PDF-PASSWORD")
        except OSError as cause:
            raise RuntimeError("case notes with account 987654321") from cause

    try:
        fails()
    except RuntimeError as exc:
        result = privacy_logs.diagnostic("job", exc)
    assert "event=job" in result
    assert "exception=RuntimeError" in result
    assert "exception=OSError" in result
    for secret in ("Private Name", "PDF-PASSWORD", "987654321", __file__):
        assert secret not in result


def test_temporary_staging_lives_under_library_and_cleans_normally(tmp_path, monkeypatch):
    from pathlib import Path

    library = tmp_path / "library"
    monkeypatch.setattr(private_staging, "get_library_path", lambda: library)
    with private_staging.TemporaryDirectory("raster") as raw:
        path = Path(raw)
        assert path.parent == library / ".private-staging-v1"
        assert private_staging._DIRECTORY.fullmatch(path.name)
        (path / "document").write_text("synthetic")
    assert not path.exists()


def test_startup_sweeps_only_owned_stale_directories(tmp_path, monkeypatch):
    library = tmp_path / "library"
    root = library / ".private-staging-v1"
    root.mkdir(parents=True)
    monkeypatch.setattr(private_staging, "get_library_path", lambda: library)
    monkeypatch.setattr(private_staging, "_pid_alive", lambda pid: pid == 9876)
    expired = root / "archive-1234-aaaaaaaa"
    active = root / "archive-9876-bbbbbbbb"
    fresh = root / "raster-1234-cccccccc"
    expired_parse = root / "parse-1234-eeeeeeee"
    active_parse = root / "parse-9876-ffffffff"
    unknown = root / "not-managed"
    for path in (expired, active, fresh, expired_parse, active_parse, unknown):
        path.mkdir()
        (path / "recovery").write_text("synthetic")
    old = time.time() - private_staging._STALE_SECONDS - 10
    for path in (expired, active, expired_parse, active_parse, unknown):
        os.utime(path, (old, old))

    private_staging.cleanup_stale()
    assert not expired.exists()
    assert active.is_dir()
    assert fresh.is_dir()
    assert not expired_parse.exists()
    assert active_parse.is_dir()
    assert unknown.is_dir()


def test_staging_cleanup_does_not_follow_links(tmp_path, monkeypatch):
    import pytest

    library = tmp_path / "library"
    root = library / ".private-staging-v1"
    root.mkdir(parents=True)
    destination = tmp_path / "keep"
    destination.mkdir()
    monkeypatch.setattr(private_staging, "get_library_path", lambda: library)
    monkeypatch.setattr(private_staging, "_pid_alive", lambda pid: False)
    outside = destination / "separate-user-file"
    outside.write_text("synthetic")
    link = root / "archive-1234-dddddddd"
    try:
        link.symlink_to(destination, target_is_directory=True)
    except OSError:
        pytest.skip("creating a symlink requires additional privileges")

    private_staging.cleanup_stale()
    assert link.is_symlink()
    assert outside.is_file()


def test_workbook_writer_never_uses_global_temp(tmp_path, monkeypatch):
    from openpyxl import Workbook, load_workbook
    from openpyxl.worksheet import _writer
    from apps.engine.private_workbook import save_workbook

    def refuse_global_temp(*args, **kwargs):
        raise AssertionError("writer attempted to store worksheet XML in OS temp")

    monkeypatch.setattr(_writer, "create_temporary_file", refuse_global_temp)
    library = tmp_path / "library"
    monkeypatch.setattr(private_staging, "get_library_path", lambda: library)
    book = Workbook()
    book.active.title = "Transactions"
    book.active["A1"] = "Synthetic data"
    book.create_sheet("Totals")["A1"] = 25
    path = tmp_path / "output.xlsx"
    save_workbook(book, path)

    with path.open("rb") as source:
        result = load_workbook(source)
        assert result["Transactions"]["A1"].value == "Synthetic data"
        assert result["Totals"]["A1"].value == 25
        result.close()
    assert list((library / ".private-staging-v1").iterdir()) == []
