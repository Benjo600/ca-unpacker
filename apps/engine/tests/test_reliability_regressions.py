"""Regression tests for settings races, durable usage charges, quota admission,
persisted cancellation and truthful archive review messages."""
from __future__ import annotations

import hashlib
import os
import threading
import time
import zipfile
from pathlib import Path

import pytest

from apps.engine import auth, dump, license as license_module, settings
from apps.engine.clients import create_client
from apps.engine.db import Job, StoredFile, get_session, reset_engine, utcnow
from apps.engine.firm import save_firm
from apps.engine.library import files_root
from apps.engine.periods import create_period

_HEADER = "Date,Description,Debit,Credit,Balance\n"


def _csv_text(index: int) -> str:
    opening = 5000 + index * 10
    return (
        _HEADER
        + f"01/07/2026,Opening deposit,,{opening}.00,{opening}.00\n"
        + f"02/07/2026,UPI/FEE{index},15.00,,{opening - 15}.00\n"
    )


def _write_valid_csv(folder: Path, index: int) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"statement_{index}.csv"
    path.write_text(_csv_text(index), encoding="utf-8")
    return path


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(auth, "get_session", lambda: None)
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def _period():
    save_firm("Reliability firm")
    return create_period(create_client("Reliability client")["id"], "Jul 2026")["id"]


def test_concurrent_settings_reads_writes_and_usage_increments_never_lose_data(
    isolated, monkeypatch
):
    monkeypatch.setattr(license_module, "save_settings", settings.save_settings)
    settings.save_settings({"pack_library_id": "a" * 32})
    errors: list[BaseException] = []
    stop = threading.Event()

    def reader() -> None:
        try:
            while not stop.is_set():
                settings.load_settings()
                license_module.get_license_status()
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    def writer(index: int) -> None:
        try:
            for round_no in range(80):
                settings.save_settings(
                    {f"writer_{index}_{round_no}": {"ui_last_nav": round_no}}
                )
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    readers = [threading.Thread(target=reader) for _ in range(4)]
    writers = [threading.Thread(target=writer, args=(i,)) for i in range(2)]
    for thread in readers + writers:
        thread.start()
    for thread in writers:
        thread.join()
    stop.set()
    for thread in readers:
        thread.join()

    assert errors == []
    saved = settings.load_settings()
    for index in range(2):
        for round_no in range(80):
            assert f"writer_{index}_{round_no}" in saved
    # 8 threads x 20 charges = 160; none of the increments may disappear.
    charge_errors: list[BaseException] = []

    def charger() -> None:
        try:
            for _ in range(20):
                license_module.record_ingested(1)
        except BaseException as exc:  # pragma: no cover - reported below
            charge_errors.append(exc)

    pool = [threading.Thread(target=charger) for _ in range(8)]
    for thread in pool:
        thread.start()
    for thread in pool:
        thread.join()
    assert charge_errors == []
    assert license_module.get_license_status()["files_used"] == 160


@pytest.mark.skipif(os.name != "nt", reason="Windows open-handle replace lock")
def test_save_settings_retries_while_an_external_reader_holds_the_file(isolated):
    settings.save_settings({"guide_dismissed": False})
    path = settings.settings_path()
    handle = path.open("rb")
    started = threading.Event()
    released = threading.Event()

    def hold_open() -> None:
        started.set()
        time.sleep(0.08)
        handle.close()
        released.set()

    holder = threading.Thread(target=hold_open)
    holder.start()
    started.wait(2)
    try:
        saved = settings.save_settings({"guide_dismissed": True})
    finally:
        holder.join()
    assert released.is_set()
    assert saved["guide_dismissed"] is True
    assert settings.load_settings()["guide_dismissed"] is True


def test_polling_settings_during_import_completion_keeps_every_charge(
    isolated, monkeypatch
):
    license_module.activate_key("PRO-TEST", network_available=False)
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    period = _period()
    folder = isolated / "race-batch"
    for index in range(24):
        _write_valid_csv(folder, index)
    job_id = dump.start_job(period)["id"]
    stop = threading.Event()
    errors: list[BaseException] = []
    saves: list[dict] = []

    def reader() -> None:
        try:
            while not stop.is_set():
                settings.load_settings()
                license_module.get_license_status()
                dump.get_job(job_id)
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    def writer() -> None:
        try:
            index = 0
            while not stop.is_set():
                saves.append(settings.save_settings({"ui_last_nav": {"step": index}}))
                index += 1
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    pool = [threading.Thread(target=reader) for _ in range(2)]
    pool.append(threading.Thread(target=writer))
    for thread in pool:
        thread.start()
    try:
        result = dump.ingest_paths(job_id, [str(folder)])
    finally:
        stop.set()
        for thread in pool:
            thread.join()

    assert errors == []
    assert result["status"] in {"done", "done_with_warnings"}
    assert license_module.get_license_status()["files_used"] == 24
    with get_session() as session:
        rows = session.query(StoredFile).filter_by(period_id=period).all()
        assert len(rows) == 24
        assert all(row.usage_recorded_at is not None for row in rows)
        assert all(row.parse_outcome != "failed" for row in rows)


def test_failed_charge_is_retried_durably_once_without_double_charge(
    isolated, monkeypatch
):
    license_module.activate_key("PRO-TEST", network_available=False)
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    period = _period()
    source = _write_valid_csv(isolated / "retry-batch", 900)
    real_record = license_module.record_ingested
    calls: list[int] = []

    def flaky(count, today=None, *, receipt_id=None):
        calls.append(count)
        if len(calls) == 1:
            raise OSError("simulated settings lock")
        return real_record(count, today, receipt_id=receipt_id)

    monkeypatch.setattr(dump, "record_ingested", flaky)
    job_id = dump.start_job(period)["id"]
    result = dump.ingest_paths(job_id, [str(source)])
    assert result["status"] in {"done", "done_with_warnings"}
    assert license_module.get_license_status()["files_used"] == 0
    assert dump.get_job(job_id)["status"] in {"done", "done_with_warnings"}
    assert job_id in dump._pending_usage_job_ids()

    dump.reconcile_interrupted_work()
    assert license_module.get_license_status()["files_used"] == 1
    assert job_id not in dump._pending_usage_job_ids()
    with get_session() as session:
        row = session.query(StoredFile).filter_by(period_id=period).one()
        assert row.usage_recorded_at is not None

    dump.reconcile_interrupted_work()
    dump.reconcile_unrecorded_usage()
    assert license_module.get_license_status()["files_used"] == 1
    assert calls == [1, 1]


def test_quota_admission_counts_only_chargeable_files_and_keeps_boundary_safe(
    isolated, monkeypatch
):
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_month": month,
            "license_files_used": 95,
        }
    )
    period = _period()
    mixed = isolated / "mixed"
    for index in range(4):
        _write_valid_csv(mixed, index)
    (mixed / "broken.pdf").write_bytes(b"Not a readable PDF")
    (mixed / "notes.txt").write_text("Not a supported statement", encoding="utf-8")

    job_id = dump.start_job(period)["id"]
    result = dump.ingest_paths(job_id, [str(mixed)])
    assert result["status"] in {"done", "done_with_warnings"}
    assert license_module.get_license_status()["files_used"] == 99
    files = {row["original_name"]: row for row in dump.list_period_files(period)}
    assert {"statement_0.csv", "broken.pdf", "notes.txt"} <= set(files)

    # At 99/100, two chargeable files plus junk must be refused cleanly.
    overflow = isolated / "overflow"
    _write_valid_csv(overflow, 50)
    _write_valid_csv(overflow, 51)
    (overflow / "broken.pdf").write_bytes(b"Not a readable PDF")
    before_names = set(files)
    refused = dump.start_job(period)["id"]
    with pytest.raises(ValueError, match="100 files"):
        dump.ingest_paths(refused, [str(overflow)])
    assert dump.get_job(refused)["status"] == "failed"
    assert license_module.get_license_status()["files_used"] == 99
    assert set(row["original_name"] for row in dump.list_period_files(period)) == before_names

    # One chargeable file plus junk fits exactly at 100.
    fits = isolated / "fits"
    _write_valid_csv(fits, 60)
    (fits / "notes.txt").write_text("Junk beside one statement", encoding="utf-8")
    admitted = dump.start_job(period)["id"]
    dump.ingest_paths(admitted, [str(fits)])
    assert license_module.get_license_status()["files_used"] == 100

    # At the cap even another batch with a valid file plus junk is refused.
    at_cap = isolated / "at-cap"
    _write_valid_csv(at_cap, 70)
    (at_cap / "notes.txt").write_text("More junk", encoding="utf-8")
    blocked = dump.start_job(period)["id"]
    with pytest.raises(ValueError, match="100 files"):
        dump.ingest_paths(blocked, [str(at_cap)])
    assert license_module.get_license_status()["files_used"] == 100


def test_persisted_cancel_wins_over_resume_and_charges_only_copied_files(
    isolated, monkeypatch
):
    license_module.activate_key("PRO-TEST", network_available=False)
    period = _period()
    first_source = _write_valid_csv(isolated / "cancel-src", 1)
    second_source = _write_valid_csv(isolated / "cancel-src", 2)
    third_source = _write_valid_csv(isolated / "cancel-src", 3)
    body = first_source.read_bytes()
    digest = hashlib.sha256(body).hexdigest()

    job_id = dump.start_job(period)["id"]
    cancel = dump.cancel_job(job_id)
    assert cancel["cancelled"] is True and cancel["status"] == "cancel_requested"

    with get_session() as session:
        job = session.get(Job, job_id)
        stored_key = f"{job.client_id}/{period}/abcd1234_statement_1.csv"
        dest = files_root() / stored_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        session.add(
            StoredFile(
                job_id=job_id,
                period_id=period,
                original_name="statement_1.csv",
                size=len(body),
                storage_key=stored_key,
                content_sha256=digest,
                detected_kind="bank",
                classify_reason="bank statement",
                parse_outcome="unclassified",
            )
        )
        for name, source in (("statement_2.csv", second_source), ("statement_3.csv", third_source)):
            session.add(
                StoredFile(
                    job_id=job_id,
                    period_id=period,
                    original_name=name,
                    size=source.stat().st_size,
                    storage_key="",
                    detected_kind="unknown",
                    classify_reason="",
                    parse_outcome="unclassified",
                    source_path=str(source),
                    planned_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                )
            )
        session.commit()

    assert dump.reconcile_interrupted_work() == 1
    finished = dump.get_job(job_id)
    assert finished["status"] == "cancelled"
    assert "cancelled" in (finished["error_message"] or "").lower()
    assert dump.pending_resume_job_ids() == []
    assert dump.resume_interrupted_imports() == []
    rows = dump.list_period_files(period)
    assert [row["original_name"] for row in rows] == ["statement_1.csv"]
    assert rows[0]["storage_key"] == stored_key
    assert license_module.get_license_status()["files_used"] == 1
    with get_session() as session:
        row = session.query(StoredFile).filter_by(period_id=period).one()
        assert row.usage_recorded_at is not None


def test_archive_review_messages_are_specific_truthful_and_job_scoped(
    isolated, monkeypatch
):
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    period = _period()

    empty = isolated / "empty.zip"
    with zipfile.ZipFile(empty, "w"):
        pass
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(empty)])
    assert job["error_message"] and job["error_message"].startswith("Archive review:")
    assert "empty.zip" in job["error_message"] and "empty" in job["error_message"].lower()
    assert job["warnings"]

    folders = isolated / "folders_only.zip"
    with zipfile.ZipFile(folders, "w") as bundle:
        bundle.writestr("client/", b"")
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(folders)])
    assert "folders_only.zip" in (job["error_message"] or "")
    assert "only folders" in (job["error_message"] or "")

    reserved = isolated / "reserved.zip"
    with zipfile.ZipFile(reserved, "w") as bundle:
        bundle.writestr("statement_99.csv", _csv_text(99))
        bundle.writestr("CON.csv", b"bad")
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(reserved)])
    message = job["error_message"] or ""
    assert "reserved.zip" in message and "CON.csv" in message
    assert "reserves" in message or "reserved" in message
    assert "could not be imported" not in message
    assert any(row["original_name"] == "statement_99.csv" for row in job["files"])

    corrupt = isolated / "corrupt.docx"
    corrupt.write_bytes(b"PK\x03\x04" + b"\x00" * 40)
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(corrupt)])
    message = job["error_message"] or ""
    assert "corrupt.docx" in message and "kept" in message
    assert "could not be imported" not in message
    assert any(row["original_name"] == "corrupt.docx" for row in job["files"])

    docs = isolated / "docs_only_zip.zip"
    with zipfile.ZipFile(docs, "w") as bundle:
        bundle.writestr("README.md", b"Notes")
        bundle.writestr("statement_98.csv", _csv_text(98))
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(docs)])
    message = job["error_message"] or ""
    assert "README.md" in message and "readme note" in message
    assert "could not be imported" not in message

    # Warnings stay with the job that caused them.
    earlier = dump.ingest_paths(dump.start_job(period)["id"], [str(corrupt)])
    assert any("corrupt.docx" in warning for warning in earlier["warnings"])
    clean_source = _write_valid_csv(isolated / "clean", 77)
    later = dump.ingest_paths(dump.start_job(period)["id"], [str(clean_source)])
    assert all("corrupt.docx" not in warning for warning in later["warnings"])


def test_dump_helpers_turn_malformed_ids_into_plain_results(isolated):
    period = _period()
    assert dump.get_job("abc") is None
    assert dump.get_job(None) is None
    assert dump.list_period_files("abc") == []
    assert dump.latest_interrupted_copy_job("abc") is None
    assert dump.verified_interrupted_copy_candidates("abc") == []
    assert dump.resume_interrupted_job("abc") is False
    dump.finish_cancelled_job("abc")  # no raw int() error
    for call in (
        lambda: dump.cancel_job("not-an-id"),
        lambda: dump.cancel_job(None),
        lambda: dump.ingest_paths("abc", []),
    ):
        with pytest.raises(ValueError) as caught:
            call()
        assert "invalid literal" not in str(caught.value)
        assert "int()" not in str(caught.value)
    with pytest.raises(ValueError, match="File was not found"):
        dump.override_kind("abc", "bank")
    with pytest.raises(ValueError, match="File was not found"):
        dump.set_file_currency("abc", "INR")
    with pytest.raises(ValueError, match="Period was not found"):
        dump.reparse_period("abc")
    with pytest.raises(ValueError, match="Job was not found"):
        dump.reparse_period(period, "abc")


@pytest.mark.skipif(os.name != "nt", reason="Windows exclusive-handle settings lock")
def test_settings_lock_timeout_never_wipes_existing_settings(isolated, monkeypatch):
    import ctypes
    import time

    monkeypatch.setattr(settings, "_WRITE_RETRY_SECONDS", 0.2)
    monkeypatch.setattr(settings, "_WRITE_RETRY_INITIAL_SLEEP", 0.01)
    monkeypatch.setattr(settings, "_WRITE_RETRY_MAX_SLEEP", 0.02)
    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "pro",
            "license_key": "PRO-TEST",
            "keep_this_key": "must-survive",
            "license_files_used": 10,
            "license_month": month,
            "ui_location": {"pane": "dump"},
        }
    )
    path = settings.settings_path()
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]

    def while_exclusively_locked(seconds, action):
        ready = threading.Event()

        def hold() -> None:
            handle = kernel32.CreateFileW(str(path), 0xC0000000, 0, None, 3, 0x80, None)
            ready.set()
            time.sleep(seconds)
            if handle not in (0, None, ctypes.c_void_p(-1).value):
                kernel32.CloseHandle(handle)

        thread = threading.Thread(target=hold)
        thread.start()
        assert ready.wait(5)
        try:
            return action()
        finally:
            thread.join(5)

    # Lock outlasts the read retry but releases during the write retry: the
    # cached snapshot must be the base, never {}.
    saved = while_exclusively_locked(
        0.3, lambda: settings.save_settings({"new_patch": "added-during-lock"})
    )
    assert saved["new_patch"] == "added-during-lock"
    on_disk = settings.load_settings()
    assert on_disk["license_plan"] == "pro"
    assert on_disk["license_key"] == "PRO-TEST"
    assert on_disk["keep_this_key"] == "must-survive"
    assert on_disk["license_files_used"] == 10
    assert on_disk["ui_location"] == {"pane": "dump"}
    assert on_disk["new_patch"] == "added-during-lock"

    status = while_exclusively_locked(
        0.3, lambda: license_module.record_ingested(7, receipt_id="lock-receipt")
    )
    assert status["plan"] == "pro"
    assert status["files_used"] == 17
    on_disk = settings.load_settings()
    assert on_disk["license_plan"] == "pro"
    assert on_disk["keep_this_key"] == "must-survive"
    assert on_disk["license_files_used"] == 17
    assert on_disk["ui_location"] == {"pane": "dump"}

    # A lock held longer than both retry budgets fails visibly and leaves every
    # existing key untouched (no partial overwrite and no plan/usage reset).
    before = settings.load_settings()
    with pytest.raises(PermissionError):
        while_exclusively_locked(
            0.6, lambda: settings.save_settings({"must_not_land": True})
        )
    assert settings.load_settings() == before

    with pytest.raises(PermissionError):
        while_exclusively_locked(
            1.1, lambda: license_module.record_ingested(3, receipt_id="never-landed")
        )
    assert settings.load_settings() == before

    # Even with no in-memory snapshot, a write must fail instead of clobbering.
    settings._LAST_GOOD.clear()
    with pytest.raises(PermissionError):
        while_exclusively_locked(
            0.6, lambda: settings.save_settings({"must_not_land_either": True})
        )
    assert settings.load_settings() == before


def test_charge_failure_survives_unwritable_settings_in_fresh_recovery(
    isolated, monkeypatch
):
    license_module.activate_key("PRO-TEST", network_available=False)
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    period = _period()
    source = _write_valid_csv(isolated / "marker-batch", 501)
    real_write = settings._write_settings_atomic

    def fail_write(path, payload):
        raise PermissionError("simulated persistent settings write failure")

    monkeypatch.setattr(settings, "_write_settings_atomic", fail_write)
    job_id = dump.start_job(period)["id"]
    result = dump.ingest_paths(job_id, [str(source)])
    assert result["status"] in {"done", "done_with_warnings"}
    assert license_module.get_license_status()["files_used"] == 0
    assert job_id in dump._pending_usage_job_ids()
    # The sidecar marker, not settings.json, is what carries the retry across
    # a restart when settings writes were failing for the whole import.
    assert dump._usage_pending_marker_path().is_file()

    monkeypatch.setattr(settings, "_write_settings_atomic", real_write)
    reset_engine()  # fresh process/engine state
    dump.reconcile_interrupted_work()
    assert license_module.get_license_status()["files_used"] == 1
    assert dump._pending_usage_job_ids() == []
    with get_session() as session:
        row = session.query(StoredFile).filter_by(period_id=period).one()
        assert row.usage_recorded_at is not None
    dump.reconcile_interrupted_work()
    dump.reconcile_unrecorded_usage()
    assert license_module.get_license_status()["files_used"] == 1


def test_legacy_uncharged_rows_are_not_retroactively_charged(isolated, monkeypatch):
    license_module.activate_key("PRO-TEST", network_available=False)
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    period = _period()
    source = _write_valid_csv(isolated / "legacy-batch", 601)
    body = source.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    with get_session() as session:
        job = Job(
            client_id=create_client("Legacy client")["id"],
            period_id=period,
            status="done_with_warnings",
        )
        session.add(job)
        session.flush()
        key = f"{job.client_id}/{period}/deadbeef_legacy.csv"
        dest = files_root() / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(body)
        session.add(
            StoredFile(
                job_id=job.id,
                period_id=period,
                original_name="legacy.csv",
                size=len(body),
                storage_key=key,
                content_sha256=digest,
                detected_kind="bank",
                classify_reason="bank statement",
                parse_outcome="processed",
                usage_recorded_at=None,
            )
        )
        session.commit()
    assert dump._pending_usage_job_ids() == []
    dump.reconcile_interrupted_work()
    dump.reconcile_unrecorded_usage()
    assert license_module.get_license_status()["files_used"] == 0
    with get_session() as session:
        row = session.query(StoredFile).filter_by(period_id=period).one()
        assert row.usage_recorded_at is None


def test_concurrent_imports_cannot_exceed_starter_allowance(isolated, monkeypatch):
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_month": month,
            "license_files_used": 95,
        }
    )
    save_firm("Concurrent quota firm")
    client_one = create_client("Concurrent quota one")["id"]
    client_two = create_client("Concurrent quota two")["id"]
    periods = [
        create_period(client_one, "Jul 2026")["id"],
        create_period(client_two, "Jul 2026")["id"],
    ]
    folders = []
    for index in range(2):
        folder = isolated / f"concurrent-{index}"
        for file_index in range(4):
            _write_valid_csv(folder, 700 + index * 10 + file_index)
        folders.append(folder)

    jobs = [dump.start_job(period)["id"] for period in periods]
    barrier = threading.Barrier(2)
    thread_state = threading.local()
    original_classify = dump.classify_path

    def synced_classify(path):
        if not getattr(thread_state, "waited", False):
            thread_state.waited = True
            barrier.wait(timeout=15)
        return original_classify(path)

    monkeypatch.setattr(dump, "classify_path", synced_classify)
    results: dict[int, dict] = {}
    errors: list[BaseException] = []

    def worker(index: int) -> None:
        try:
            try:
                report = dump.ingest_paths(jobs[index], [str(folders[index])])
                results[index] = {
                    "ok": True,
                    "status": report.get("status"),
                }
            except BaseException as exc:
                results[index] = {
                    "ok": False,
                    "error": f"{type(exc).__name__}: {exc}",
                }
        except BaseException as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert all(not thread.is_alive() for thread in threads)
    assert errors == []
    status = license_module.get_license_status()
    assert status["files_used"] == 99
    assert status["files_used"] <= status["file_limit"] == 100
    succeeded = [i for i in range(2) if results[i]["ok"]]
    refused = [i for i in range(2) if not results[i]["ok"]]
    assert len(succeeded) == 1 and len(refused) == 1
    winner = succeeded[0]
    loser = refused[0]
    assert results[winner]["status"] in {"done", "done_with_warnings"}
    assert "100 files" in results[loser]["error"]
    winner_job = dump.get_job(jobs[winner])
    loser_job = dump.get_job(jobs[loser])
    assert winner_job["status"] in {"done", "done_with_warnings"}
    assert loser_job["status"] == "failed"
    assert "100 files" in (loser_job["error_message"] or "")
    assert len(dump.list_period_files(periods[winner])) == 4
    assert dump.list_period_files(periods[loser]) == []
    copied = [path for path in files_root().rglob("*") if path.is_file()]
    assert len(copied) == 4


def test_symlink_only_zip_message_is_not_reported_as_empty(isolated, monkeypatch):
    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    period = _period()
    archive = isolated / "symlink_only.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        info = zipfile.ZipInfo("link.csv")
        info.external_attr = 0o120777 << 16
        bundle.writestr(info, b"target")
    job = dump.ingest_paths(dump.start_job(period)["id"], [str(archive)])
    message = job["error_message"] or ""
    assert "symlink_only.zip" in message
    assert "link.csv" in message and "linked entry" in message
    assert "is empty" not in message.lower()


def _period_folder(period_id: int) -> Path:
    from apps.engine.db import Period
    from apps.engine.settings import isolated_period_output_dir

    with get_session() as session:
        period = session.get(Period, period_id)
    return isolated_period_output_dir(period)


def test_refused_concurrent_real_parse_leaves_no_orphan_pack_or_preflight(
    isolated,
):
    from apps.engine import pipeline, preflight
    from apps.engine.db import DataPack, ExtractedRow

    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_month": month,
            "license_files_used": 95,
        }
    )
    save_firm("Real parse quota firm")
    periods = [
        create_period(create_client(f"Real parse client {i}")["id"], "Jul 2026")["id"]
        for i in range(2)
    ]
    folders = []
    for index in range(2):
        folder = isolated / f"real-parse-{index}"
        for file_index in range(4):
            _write_valid_csv(folder, 900 + index * 10 + file_index)
        folders.append(folder)
    jobs = [dump.start_job(period)["id"] for period in periods]
    barrier = threading.Barrier(2)
    thread_state = threading.local()
    original_classify = dump.classify_path

    def synced_classify(path):
        if not getattr(thread_state, "waited", False):
            thread_state.waited = True
            barrier.wait(timeout=15)
        return original_classify(path)

    dump.classify_path = synced_classify
    results: dict[int, dict] = {}

    def worker(index: int) -> None:
        try:
            report = dump.ingest_paths(jobs[index], [str(folders[index])])
            results[index] = {"ok": True, "status": report.get("status")}
        except BaseException as exc:
            results[index] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)
    dump.classify_path = original_classify
    assert all(not thread.is_alive() for thread in threads)
    status = license_module.get_license_status()
    assert status["files_used"] == 99
    succeeded = [i for i in range(2) if results[i]["ok"]]
    refused = [i for i in range(2) if not results[i]["ok"]]
    assert len(succeeded) == 1 and len(refused) == 1
    winner, loser = succeeded[0], refused[0]
    assert "100 files" in results[loser]["error"]
    winner_pack = pipeline.get_period_pack(periods[winner])
    assert winner_pack and winner_pack["exists"] and winner_pack["outputs"]
    assert all(Path(item["path"]).is_file() for item in winner_pack["outputs"])

    loser_job = dump.get_job(jobs[loser])
    assert loser_job["status"] == "failed"
    assert "100 files" in (loser_job["error_message"] or "")
    assert dump.list_period_files(periods[loser]) == []
    loser_pack = pipeline.get_period_pack(periods[loser])
    assert not loser_pack or (
        not loser_pack.get("exists") and not loser_pack.get("outputs")
    )
    loser_folder = _period_folder(periods[loser])
    assert not loser_folder.exists() or not list(loser_folder.iterdir())
    assert preflight.load_report(periods[loser]) is None
    with get_session() as session:
        assert session.query(DataPack).filter_by(period_id=periods[loser]).count() == 0
        assert session.query(ExtractedRow).filter_by(period_id=periods[loser]).count() == 0
        assert session.query(StoredFile).filter_by(period_id=periods[loser]).count() == 0


def test_refused_real_parse_restores_prior_pack_report_and_data(
    isolated, monkeypatch
):
    from apps.engine import pipeline, preflight
    from apps.engine.db import DataPack
    from apps.engine.settings import isolated_period_output_dir

    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_month": month,
            "license_files_used": 90,
        }
    )
    save_firm("Prior pack quota firm")
    client_one = create_client("Prior pack client one")["id"]
    client_two = create_client("Prior pack client two")["id"]
    other_period = create_period(client_one, "Jul 2026")["id"]
    prior_period = create_period(client_two, "Jul 2026")["id"]
    prior_folder_input = isolated / "prior-pack-input"
    for index in range(2):
        _write_valid_csv(prior_folder_input, 950 + index)
    run = dump.ingest_paths(
        dump.start_job(prior_period)["id"], [str(prior_folder_input)]
    )
    assert run["status"] in {"done", "done_with_warnings"}
    assert license_module.get_license_status()["files_used"] == 92
    pack_before = pipeline.get_period_pack(prior_period)
    assert pack_before and pack_before["exists"] and pack_before["outputs"]
    prior_folder = _period_folder(prior_period)
    prior_summary = (prior_folder / "pack_summary.json").read_bytes()
    prior_report_path = preflight.report_path(prior_period)
    prior_report = prior_report_path.read_bytes()
    prior_generation = pack_before["pack_generation"]
    with get_session() as session:
        prior_pack_row = session.query(DataPack).filter_by(period_id=prior_period).one()
        prior_pack_id = prior_pack_row.id
        prior_pack_created = prior_pack_row.created_at

    settings.save_settings({"license_files_used": 95})
    new_folders = []
    for index in range(2):
        folder = isolated / f"new-concurrent-{index}"
        for file_index in range(4):
            _write_valid_csv(folder, 980 + index * 10 + file_index)
        new_folders.append(folder)
    periods = [other_period, prior_period]
    jobs = [dump.start_job(period)["id"] for period in periods]

    barrier = threading.Barrier(2)
    release_second = threading.Event()
    thread_state = threading.local()
    original_classify = dump.classify_path

    def staged_classify(path):
        if not getattr(thread_state, "waited", False):
            thread_state.waited = True
            barrier.wait(timeout=15)
            if thread_state.index == 1:
                # Let the first import finish and consume the remaining quota
                # before the prior-pack period parses and is refused.
                release_second.wait(timeout=60)
        return original_classify(path)

    monkeypatch.setattr(dump, "classify_path", staged_classify)
    results: dict[int, dict] = {}

    def worker(index: int) -> None:
        thread_state.index = index
        try:
            try:
                report = dump.ingest_paths(jobs[index], [str(new_folders[index])])
                results[index] = {"ok": True, "status": report.get("status")}
            except BaseException as exc:
                results[index] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        finally:
            if index == 0:
                release_second.set()

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)
    assert all(not thread.is_alive() for thread in threads)
    assert results[0]["ok"] is True
    assert results[1]["ok"] is False and "100 files" in results[1]["error"]
    assert license_module.get_license_status()["files_used"] == 99

    # The refused period keeps only its prior two files and the exact prior
    # pack, summary, pre-flight report and DataPack row.
    assert [row["original_name"] for row in dump.list_period_files(prior_period)] == [
        "statement_950.csv",
        "statement_951.csv",
    ]
    assert (prior_folder / "pack_summary.json").read_bytes() == prior_summary
    assert prior_report_path.read_bytes() == prior_report
    summary = __import__("json").loads(prior_summary)
    assert not any("statement_98" in str(item) for item in summary.get("outputs") or [])
    pack_after = pipeline.get_period_pack(prior_period)
    assert pack_after and pack_after["exists"] and pack_after["outputs"]
    assert pack_after["pack_generation"] == prior_generation
    assert all(Path(item["path"]).is_file() for item in pack_after["outputs"])
    with get_session() as session:
        pack_row = session.query(DataPack).filter_by(period_id=prior_period).one()
        assert pack_row.id == prior_pack_id
        assert pack_row.created_at == prior_pack_created
    other_pack = pipeline.get_period_pack(other_period)
    assert other_pack and other_pack["exists"] and other_pack["outputs"]
    assert all(Path(item["path"]).is_file() for item in other_pack["outputs"])
