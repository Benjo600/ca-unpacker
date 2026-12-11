"""Synthetic production-boundary checks, with no real client files."""
from __future__ import annotations

import os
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


def test_reimport_recovers_document_whose_local_copy_disappeared(workspace):
    from apps.engine.db import StoredFile, get_session
    from apps.engine.library import resolve_storage_key

    period, inbox = workspace
    source = write_hdfc(inbox)
    first = dump.ingest_paths(dump.start_job(period)["id"], [str(source)])
    session = get_session()
    try:
        row = session.get(StoredFile, first["files"][0]["id"])
        resolve_storage_key(row.storage_key).unlink()
    finally:
        session.close()
    second = dump.ingest_paths(dump.start_job(period)["id"], [str(source)])
    assert second["skipped_duplicates"] == []
    assert next(row for row in second["files"] if row["id"] != first["files"][0]["id"])["parse_outcome"] == "processed"


def test_later_identical_candidate_can_import_when_first_copy_fails(workspace, monkeypatch):
    period, inbox = workspace
    first = write_hdfc(inbox)
    second = inbox / "same-content.pdf"
    second.write_bytes(first.read_bytes())
    copy = dump.copy_verified

    def copy_one(source, dest):
        if source == first:
            return None, "The original moved before copying."
        return copy(source, dest)

    monkeypatch.setattr(dump, "copy_verified", copy_one)
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(first), str(second)])
    states = {row["original_name"]: row["parse_outcome"] for row in job["files"]}
    assert states == {first.name: "failed", second.name: "processed"}


def test_cancelling_after_first_copy_drops_only_unstarted_records(workspace, monkeypatch):
    period, inbox = workspace
    first = write_hdfc(inbox)
    second = inbox / "pending.pdf"
    second.write_bytes(b"%PDF-1.4 not started")
    job = dump.start_job(period)
    copy = dump.copy_verified

    def cancel_after_copy(source, dest):
        result = copy(source, dest)
        dump.cancel_job(job["id"])
        return result

    with monkeypatch.context() as patch:
        patch.setattr(dump, "copy_verified", cancel_after_copy)
        with pytest.raises(dump.JobCancelled):
            dump.ingest_paths(job["id"], [str(first), str(second)])
    assert [row["original_name"] for row in dump.list_period_files(period)] == [first.name]
    assert dump.get_job(job["id"])["status"] == "cancelled"


def test_ordinary_zip_honors_index_budget_before_opening_zip_parser(workspace, monkeypatch):
    _, inbox = workspace
    archive = inbox / "small.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("normal.csv", "date,amount\n")
    monkeypatch.setattr(dump.archives, "MAX_ZIP_DIRECTORY_BYTES", 1)

    def should_not_open(*_args, **_kwargs):
        pytest.fail("ZipFile must not allocate a directory after its limit was rejected")

    monkeypatch.setattr(zipfile, "ZipFile", should_not_open)
    result = dump.archives.expand(archive)
    assert "ZIP directory exceeds" in result.error


def test_archive_checks_cancellation_between_ordinary_members(workspace):
    _, inbox = workspace
    archive = inbox / "small.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        for name in ("normal1.csv", "normal2.csv", "normal3.csv"):
            bundle.writestr(name, "date,amount\n")
    calls = []

    def check_cancel():
        calls.append(True)
        if len(calls) == 2:
            raise dump.JobCancelled()

    with pytest.raises(dump.JobCancelled):
        dump.archives.expand(archive, check_cancel=check_cancel)
    assert len(calls) == 2


@pytest.mark.skipif(
    os.environ.get("CA_UNPACKER_RUN_BOUNDED_INTAKE") != "1",
    reason="opt-in: run real intake and parsing for 400 tiny synthetic statements",
)
def test_real_nested_folder_at_batch_limit(workspace, monkeypatch):
    """Exercise the real copy/parser pipeline without a Windows or hosted claim."""
    from hashlib import sha256
    from time import perf_counter

    from apps.engine.library import resolve_storage_key
    from apps.engine.license import activate_key, get_license_status
    from apps.engine.pipeline import get_period_pack

    period, inbox = workspace
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    assert activate_key("PRO-TEST", network_available=False)["signed_in"] is False
    assert get_license_status()["files_used"] == 0

    folder_list = [inbox / f"batch-{i}" / "statements" for i in range(4)]
    for folder in folder_list:
        folder.mkdir(parents=True)
    # Same-size PDF replacement keeps the offsets valid. The account reference
    # gives each synthetic input distinct bytes so this measures ordinary intake.
    original = write_hdfc(folder_list[0])
    template = original.read_bytes()
    expected = {}
    for i in range(400):
        source = original if i == 0 else folder_list[i % len(folder_list)] / f"HDFC_Statement_{i:03}.pdf"
        payload = template.replace(b"50100123456789", f"9900000000{i:04}".encode("ascii"))
        source.write_bytes(payload)
        expected[source.name] = sha256(payload).hexdigest()
    assert len(set(expected.values())) == 400

    started = perf_counter()
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(inbox)])
    elapsed = perf_counter() - started
    saved = dump.get_job(job["id"])
    assert saved["status"] == "done"
    assert saved["intake_discovered_count"] == saved["intake_accepted_count"] == 400
    assert saved["progress_files_total"] == saved["progress_files_checked"] == 400
    assert saved["outcome_counts"]["processed"] == 400
    assert saved["skipped_duplicates"] == saved["warnings"] == []
    assert {row["original_name"]: row["content_sha256"] for row in saved["files"]} == expected
    for row in saved["files"]:
        assert row["parse_row_count"] == 3
        assert sha256(resolve_storage_key(row["storage_key"]).read_bytes()).hexdigest() == expected[row["original_name"]]
    assert get_license_status()["files_used"] == 400
    print(f"Real synthetic nested-folder intake: 400 files, {elapsed:.2f} seconds (source checkout).")

    def stored_records():
        return sorted(
            (row["id"], row["content_sha256"], row["parse_row_count"])
            for row in dump.list_period_files(period)
        )

    first_records = stored_records()
    assert len(first_records) == 400
    # Give the same period a genuine 401-file selection. It must reject the
    # entire selection before deduplication or writes, preserving its valid pack.
    first_pack = get_period_pack(period)
    assert first_pack["exists"] and first_pack["pack_generation"]
    summary_path = Path(first_pack["path"]) / "pack_summary.json"
    summary_digest = sha256(summary_path.read_bytes()).digest()
    extra = folder_list[-1] / "HDFC_Statement_400.pdf"
    extra_bytes = template.replace(b"50100123456789", b"99000000000400")
    extra.write_bytes(extra_bytes)
    assert sha256(extra_bytes).hexdigest() not in expected.values()
    overflow = dump.start_job(period)
    with pytest.raises(ValueError, match=r"Choose at most 400 files.*No files were imported"):
        dump.ingest_paths(overflow["id"], [str(inbox)])
    failed = dump.get_job(overflow["id"])
    assert failed["status"] == "failed"
    assert "400" in failed["error_message"]
    assert stored_records() == first_records
    assert get_license_status()["files_used"] == 400
    assert get_period_pack(period)["pack_generation"] == first_pack["pack_generation"]
    assert sha256(summary_path.read_bytes()).digest() == summary_digest
    separate = extra.rename(inbox.parent / extra.name)
    retry_started = perf_counter()
    retry = dump.ingest_paths(dump.start_job(period)["id"], [str(inbox)])
    retry_elapsed = perf_counter() - retry_started
    reset_engine()
    reopened = dump.get_job(retry["id"])
    assert reopened["status"] in {"done", "done_with_warnings"}
    assert reopened["intake_discovered_count"] == reopened["intake_duplicate_count"] == 400
    assert reopened["intake_accepted_count"] == 0
    sample = reopened["skipped_duplicates"]
    assert len(sample) == 50
    assert len({row["name"] for row in sample}) == 50
    assert all(row["name"] == row["of"] and row["name"] in expected for row in sample)
    assert stored_records() == first_records
    assert get_license_status()["files_used"] == 400
    print(f"Real synthetic re-drop: 400 duplicates, 0 additional usage, {retry_elapsed:.2f} seconds.")


    # A manual split admits the new file without duplicating prior records.
    split = dump.ingest_paths(dump.start_job(period)["id"], [str(separate)])
    assert split["status"] == "done"
    assert split["intake_discovered_count"] == split["intake_accepted_count"] == 1
    assert split["intake_duplicate_count"] == 0
    current = stored_records()
    assert len(current) == 401
    assert set(first_records) < set(current)
    (new_id, new_digest, new_rows), = set(current) - set(first_records)
    assert new_id > 0 and new_digest == sha256(extra_bytes).hexdigest() and new_rows == 3
    assert get_license_status()["files_used"] == 401
    assert get_period_pack(period)["exists"]
    print("Real nested 401-file selection rejected without changes; split added exactly one file.")
