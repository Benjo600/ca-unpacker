"""Synthetic production-boundary checks, with no real client files."""
from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from apps.engine import dump
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.periods import create_period
from apps.engine.tests.test_stage3_bank import write_hdfc


def test_virtual_half_million_entry_drop_stops_at_401st_entry(tmp_path, monkeypatch):
    class Entry:
        def __init__(self, index):
            self.name = f"statement-{index}.pdf"

        def is_symlink(self):
            return False

        def stat(self, **kwargs):
            return tmp_path.stat()

        def is_dir(self, **kwargs):
            return False

        def is_file(self, **kwargs):
            return True

    class Scan:
        def __init__(self):
            self.count = 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def __iter__(self):
            for index in range(500_000):
                self.count += 1
                yield Entry(index)

    scan = Scan()
    monkeypatch.setattr(dump.os, "scandir", lambda *args: scan)
    with pytest.raises(ValueError, match="at most 400 files"):
        dump.preflight_paths([str(tmp_path)])
    assert scan.count == 401


def test_scan_limits_empty_subfolders_and_supports_cancellation(tmp_path, monkeypatch):
    for n in range(72):
        (tmp_path / f"empty-{n}").mkdir()
    monkeypatch.setattr(dump, "MAX_SCAN_ENTRIES", 20)
    with pytest.raises(dump.IntakeScanLimit):
        dump.preflight_paths([str(tmp_path)])
    monkeypatch.setattr(dump, "MAX_SCAN_ENTRIES", 100)
    calls = 0

    def cancel():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise dump.JobCancelled()

    with pytest.raises(dump.JobCancelled):
        dump.preflight_paths([str(tmp_path)], check_cancel=cancel)
    assert calls == 2


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "workspace"))
    reset_engine()
    try:
        period = create_period(create_client("Bulk synthetic")["id"], "Jul 2026")
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        yield period["id"], inbox
    finally:
        reset_engine()


def test_missing_and_unclassifiable_file_do_not_abort_healthy_input(workspace, monkeypatch):
    period, inbox = workspace
    healthy = write_hdfc(inbox)
    bad = inbox / "unclassifiable.txt"
    bad.write_text("Synthetic classification candidate", encoding="utf-8")
    moved = inbox / "moved.pdf"
    original = dump.classify_path

    def classify(path):
        if path.name.endswith(bad.name):
            raise OSError("file temporarily unavailable")
        return original(path)

    monkeypatch.setattr(dump, "classify_path", classify)
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(p) for p in (moved, bad, healthy)])
    files = {item["original_name"]: item for item in job["files"]}
    assert job["status"] == "done_with_warnings"
    assert files[moved.name]["parse_reason_code"] == "source_missing"
    assert files[bad.name]["parse_reason_code"] == "classification_failed"
    assert files[healthy.name]["parse_outcome"] == "processed"
    assert all("FileNotFoundError" not in warning for warning in job["warnings"])


def test_archive_is_expanded_once_and_staging_is_cleaned_after_success(workspace, monkeypatch):
    period, inbox = workspace
    archive = inbox / "shipment.zip"
    source = write_hdfc(inbox)
    with zipfile.ZipFile(archive, "w") as zip_out:
        zip_out.write(source, source.name)
    staged = []
    expand = dump.archives.expand

    def count(archive_path, **kwargs):
        result = expand(archive_path, **kwargs)
        staged.extend(result.paths)
        return result

    monkeypatch.setattr(dump.archives, "expand", count)
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(archive)])
    assert job["status"] == "done"
    assert len(staged) == 1
    assert not staged[0].parent.exists()


def test_disk_and_cumulative_period_limits_fail_without_importing(workspace, monkeypatch):
    period, inbox = workspace
    source = write_hdfc(inbox)
    monkeypatch.setattr(dump, "MAX_BATCH_BYTES", 10)
    job = dump.start_job(period)
    with pytest.raises(ValueError, match="smaller batch"):
        dump.ingest_paths(job["id"], [str(source)])
    assert dump.get_job(job["id"])["status"] == "failed"
    assert not dump.list_period_files(period)
    monkeypatch.setattr(dump, "MAX_BATCH_BYTES", 1_000_000)
    assert dump.ingest_paths(dump.start_job(period)["id"], [str(source)])["status"] == "done"
    extra = inbox / "another.txt"
    extra.write_text("new document", encoding="utf-8")
    monkeypatch.setattr(dump, "MAX_PERIOD_FILES", 1)
    job = dump.start_job(period)
    with pytest.raises(ValueError, match="smaller periods"):
        dump.ingest_paths(job["id"], [str(extra)])
    assert [file["original_name"] for file in dump.list_period_files(period)] == [source.name]
