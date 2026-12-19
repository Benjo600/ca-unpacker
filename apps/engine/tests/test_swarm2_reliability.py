"""Swarm-2 reliability regressions: export-consent on resume, signed-in quota
concurrency, crash-safe refusal rollback/discard, derivative cleanup, archive
review visibility and truthful settings-lock packing messages."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from apps.engine import archives, auth, dump, license as license_module, settings
from apps.engine.clients import create_client
from apps.engine.db import DataPack, ExtractedRow, Job, StoredFile, get_session, reset_engine
from apps.engine.firm import save_firm
from apps.engine.library import files_root, get_library_path
from apps.engine.periods import create_period

_HEADER = "Date,Description,Debit,Credit,Balance\n"


def _csv_text(index: int) -> str:
    opening = 5000 + index * 10
    return (
        _HEADER
        + f"01/07/2026,Opening deposit,,{opening}.00,{opening}.00\n"
        + f"02/07/2026,UPI/FEE{index},15.00,,{opening - 15}.00\n"
    )


def _write_valid_csv(folder: Path, index: int, name: str | None = None) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name or f"statement_{index}.csv")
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


def _new_period(client_name: str = "Swarm client", label: str = "Jul 2026") -> int:
    save_firm("Swarm firm")
    return create_period(create_client(client_name)["id"], label)["id"]


# ---------------------------------------------------------------------------
# HIGH privacy: startup auto-resume obeys the external export consent gate
# ---------------------------------------------------------------------------

_RESUME_CRASH_CHILD = """
import os, sys
from apps.engine import auth, dump
auth.get_session = lambda: None
period_id = int(sys.argv[1])
source = sys.argv[2]
job_id = dump.start_job(period_id)["id"]
open(sys.argv[3], "w", encoding="utf-8").write(str(job_id))
dump.parse_period_banks = lambda *_: os._exit(42)
dump.ingest_paths(job_id, [source])
"""


def _crash_during_parse(period_id: int, source: Path, marker: Path) -> int:
    reset_engine()
    child = subprocess.run(
        [sys.executable, "-c", _RESUME_CRASH_CHILD, str(period_id), str(source), str(marker)],
        timeout=60,
    )
    assert child.returncode == 42, child.returncode
    reset_engine()
    return int(marker.read_text(encoding="utf-8"))


def _wait_terminal(job_id: int, timeout: float = 60.0, done_only: bool = False) -> dict:
    deadline = time.time() + timeout
    job = None
    while time.time() < deadline:
        job = dump.get_job(job_id)
        if job is not None:
            status = job.get("status")
            if done_only:
                if status in {"done", "done_with_warnings"}:
                    return job
            elif status not in {"queued", "routing", "parsing", "cancel_requested"}:
                return job
        time.sleep(0.1)
    raise AssertionError(f"job did not finish: {job}")


def test_unacked_external_holds_startup_resume_and_acked_external_resumes(isolated, monkeypatch):
    from apps.desktop import app as desktop_app

    license_module.activate_key("PRO-TEST", network_available=False)
    source = _write_valid_csv(isolated / "inbox", 1, "resume_source.csv")
    period_id = _new_period("Synthetic Resume Client")
    job_id = _crash_during_parse(period_id, source, isolated / "job.txt")

    external = isolated / "external_resume"
    monkeypatch.setattr(desktop_app, "_require_cloud_auth", lambda: True)
    api = desktop_app.DesktopApi()
    assert api.set_output_folder(str(external))["ok"] is True
    status = api.get_export_warning_status()
    assert status["required"] is True and status["acknowledged"] is False

    state = api.get_state()
    assert "library_path" in state
    deadline = time.time() + 3.0
    while desktop_app._resume_thread_running and time.time() < deadline:
        time.sleep(0.02)
    time.sleep(0.2)

    held = dump.get_job(job_id)
    assert held is not None
    assert held["status"] == "failed"
    assert held["error_message"] == dump.INTERRUPTED_MESSAGE
    assert job_id in dump.pending_resume_job_ids()
    leaked = [p for p in external.rglob("*") if p.is_file()] if external.exists() else []
    assert leaked == [], leaked

    # Acknowledging the sharing notice lets the restart resume into the chosen
    # external folder.
    acked = api.acknowledge_export_warning()
    assert acked["ok"] is True and acked["required"] is False
    reset_engine()
    restarted = desktop_app.DesktopApi()
    restarted.get_state()
    finished = _wait_terminal(job_id, done_only=True)
    assert finished["status"] in {"done", "done_with_warnings"}, finished
    written = sorted(p.name for p in external.rglob("*") if p.is_file())
    assert "pack_summary.json" in written
    assert any(name.endswith(".xlsx") for name in written)
    assert not (get_library_path() / dump._ROLLBACK_JOURNAL_ROOT).exists() or not any(
        (get_library_path() / dump._ROLLBACK_JOURNAL_ROOT).iterdir()
    )


def test_engine_outside_library_check_strips_extended_length_prefix(isolated):
    _new_period("Prefix Client")
    inside = get_library_path() / "extended_inside"
    prefixed = "\\\\?\\" + str(inside)
    settings.set_output_root(prefixed)
    assert settings.output_writes_outside_library() is False
    assert settings.pack_export_warning_required() is False
    external = isolated / "extended_external"
    settings.set_output_root("\\\\?\\" + str(external))
    assert settings.output_writes_outside_library() is True
    assert settings.pack_export_warning_required() is True
    settings.set_output_root(str(inside))
    assert settings.pack_export_warning_required() is False


def test_output_folder_switch_during_inflight_import_never_writes_unconsented_external_pack(
    isolated, monkeypatch
):
    from apps.desktop import app as desktop_app
    from apps.engine import pipeline, preflight

    license_module.activate_key("PRO-TEST", network_available=False)
    save_firm("Switch Firm")
    client_id = create_client("Switch Client")["id"]
    period_id = create_period(client_id, "Jul 2026")["id"]
    folder = isolated / "switch-batch"
    for index in range(4):
        _write_valid_csv(folder, 10 + index)
    external = isolated / "switch-external"

    api = desktop_app.DesktopApi()
    api._grant_paths([str(folder)])
    assert api.get_export_warning_status()["required"] is False
    started = threading.Event()
    original_classify = dump.classify_path

    def slow_classify(path):
        started.set()
        time.sleep(0.4)
        return original_classify(path)

    monkeypatch.setattr(dump, "classify_path", slow_classify)
    started_dump = api.start_dump(period_id, [str(folder)])
    assert started_dump.get("ok") is True, started_dump
    assert started.wait(10)
    switched = api.set_output_folder(str(external))
    assert switched.get("ok") is True
    status = api.get_export_warning_status()
    assert status["required"] is True
    assert status["acknowledged"] is False
    assert status["outside_library"] is True

    job = _wait_terminal(started_dump["job_id"], timeout=60)
    time.sleep(0.2)
    assert job["status"] == "failed", job
    message = job["error_message"] or ""
    assert "export notice" in message.lower() and "acknowledged" in message.lower(), message
    assert "output folder cannot be written" not in message.lower(), message
    assert [p for p in external.rglob("*") if p.is_file()] == []
    rows = dump.list_period_files(period_id)
    assert len(rows) == 4
    assert all(row["storage_key"] for row in rows)
    copies = [p for p in files_root().rglob("*") if p.is_file()]
    assert len(copies) == 4
    with get_session() as session:
        charged = session.query(StoredFile).filter_by(period_id=period_id).filter(
            StoredFile.usage_recorded_at.is_not(None)
        ).count()
        assert charged == 4
        assert session.query(DataPack).filter_by(period_id=period_id).count() == 0
        assert session.query(Job).filter_by(id=job["id"]).one().status == "failed"
    assert license_module.get_license_status()["files_used"] == 4
    assert preflight.load_report(period_id) is None
    assert not [p for p in get_library_path().rglob("*.xlsx") if p.is_file()]
    assert api.get_export_notice()["pending"] is False
    journal_root = get_library_path() / dump._ROLLBACK_JOURNAL_ROOT
    assert not journal_root.exists() or not any(journal_root.iterdir())

    # Switching back in-library allows a retry pack without re-charging.
    in_library = get_library_path() / "packs"
    assert api.set_output_folder(str(in_library))["ok"] is True
    assert api.get_export_warning_status()["required"] is False
    retried = api.reparse_period(period_id)
    assert retried.get("ok") is True, retried
    retry_job = _wait_terminal(retried["job_id"], timeout=60)
    assert retry_job["status"] in {"done", "done_with_warnings"}, retry_job
    pack = pipeline.get_period_pack(period_id)
    assert pack and pack["exists"] and pack["outputs"]
    assert all(Path(item["path"]).is_file() for item in pack["outputs"])
    assert all(get_library_path() in Path(item["path"]).parents for item in pack["outputs"])
    assert license_module.get_license_status()["files_used"] == 4
    assert [p for p in external.rglob("*") if p.is_file()] == []

    # An external folder still requires the notice; once acknowledged the same
    # retry succeeds there and nothing is charged twice.
    assert api.set_output_folder(str(external))["ok"] is True
    refused = api.reparse_period(period_id)
    assert refused.get("ok") is False and refused.get("export_warning_required") is True
    assert [p for p in external.rglob("*") if p.is_file()] == []
    assert api.acknowledge_export_warning()["ok"] is True
    retried = api.reparse_period(period_id)
    assert retried.get("ok") is True, retried
    retry_job = _wait_terminal(retried["job_id"], timeout=60)
    assert retry_job["status"] in {"done", "done_with_warnings"}, retry_job
    written = sorted(p.name for p in external.rglob("*") if p.is_file())
    assert "pack_summary.json" in written
    assert any(name.endswith(".xlsx") for name in written)
    assert license_module.get_license_status()["files_used"] == 4


def test_in_library_resume_still_works_without_export_acknowledgement(isolated, monkeypatch):
    license_module.activate_key("PRO-TEST", network_available=False)
    init = _new_period("In Library Client")
    inside = get_library_path() / "inside_output"
    settings.set_output_root(str(inside))
    source = _write_valid_csv(isolated / "inbox2", 2, "resume_inside.csv")
    job_id = _crash_during_parse(init, source, isolated / "job2.txt")
    assert settings.pack_export_warning_required() is False
    reset_engine()

    assert dump.reconcile_interrupted_work() == 1
    assert dump.resume_interrupted_imports() == [job_id]
    finished = dump.get_job(job_id)
    assert finished["status"] in {"done", "done_with_warnings"}, finished
    written = sorted(p.name for p in inside.rglob("*") if p.is_file())
    assert "pack_summary.json" in written


# ---------------------------------------------------------------------------
# HIGH: signed-in quota enforcement at charge time (offline grace + online)
# ---------------------------------------------------------------------------

_FAKE_SUB = "11111111-1111-1111-1111-111111111111"


def _fake_session() -> tuple[dict, str]:
    payload = base64.urlsafe_b64encode(json.dumps({"sub": _FAKE_SUB}).encode()).decode().rstrip("=")
    return (
        {
            "access_token": f"hdr.{payload}.sig",
            "refresh_token": "r",
            "email": "ca@example.test",
            "generation": "gen-swarm2",
            "user_id": _FAKE_SUB,
        },
        auth._usage_month(),
    )


def _install_signed_in(monkeypatch, *, used: int = 95, online=None) -> tuple[dict, str]:
    session, month = _fake_session()
    now = auth.datetime.now(auth.timezone.utc).isoformat(timespec="seconds")
    settings.save_settings(
        {
            "license_plan": "pro",
            "license_key": "PRO-TEST",
            "keep_this_key": "signed-in",
            "auth_generation": "gen-swarm2",
            "auth_quota_cache": {
                "month": month,
                "files_used": used,
                "file_limit": 100,
                "plan": "starter",
                "synced_at": now,
                "generation": "gen-swarm2",
            },
            "auth_usage_outbox": [],
        }
    )
    monkeypatch.setattr(auth, "get_session", lambda: session)
    monkeypatch.setattr(auth, "_session_is_current", lambda _session: True)
    monkeypatch.setattr(auth, "_network_available_cached", lambda: online is not None)
    if online is None:
        monkeypatch.setattr(auth, "_network_available", lambda: False)
    return session, month


def _run_two_concurrent_periods(isolated, monkeypatch):
    save_firm("Signed Firm")
    client_id = create_client("Signed Client")["id"]
    periods = [
        create_period(client_id, "Sep 2026")["id"],
        create_period(client_id, "Oct 2026")["id"],
    ]
    folders = []
    for index in range(2):
        folder = isolated / f"signed-{index}"
        for file_index in range(4):
            _write_valid_csv(folder, 40 + index * 10 + file_index)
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

    def worker(index: int) -> None:
        try:
            report = dump.ingest_paths(jobs[index], [str(folders[index])])
            results[index] = {"ok": True, "status": report.get("status")}
        except BaseException as exc:  # reported below
            results[index] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(120)
    assert all(not thread.is_alive() for thread in threads)
    return periods, jobs, results


def test_signed_in_concurrent_imports_cannot_exceed_allowance_offline_grace(
    isolated, monkeypatch
):
    _install_signed_in(monkeypatch, used=95)
    periods, jobs, results = _run_two_concurrent_periods(isolated, monkeypatch)
    state = auth.get_auth_state()
    assert state["signed_in"] is True
    assert state["files_used"] <= 100
    assert state["files_used"] == 99
    assert state["file_limit"] == 100
    succeeded = [i for i in range(2) if results[i]["ok"]]
    refused = [i for i in range(2) if not results[i]["ok"]]
    assert len(succeeded) == 1 and len(refused) == 1, results
    winner, loser = succeeded[0], refused[0]
    assert "100 files" in results[loser]["error"], results[loser]
    winner_job = dump.get_job(jobs[winner])
    loser_job = dump.get_job(jobs[loser])
    assert winner_job["status"] in {"done", "done_with_warnings"}
    assert loser_job["status"] == "failed"
    assert "100 files" in (loser_job["error_message"] or "")
    assert len(dump.list_period_files(periods[winner])) == 4
    assert dump.list_period_files(periods[loser]) == []
    copies = [path for path in files_root().rglob("*") if path.is_file()]
    assert len(copies) == 4
    from apps.engine import pipeline

    winner_pack = pipeline.get_period_pack(periods[winner])
    assert winner_pack and winner_pack["exists"] and winner_pack["outputs"]
    loser_pack = pipeline.get_period_pack(periods[loser])
    assert not loser_pack or (
        not loser_pack.get("exists") and not loser_pack.get("outputs")
    )
    assert dump._pending_usage_job_ids() == []
    outbox = settings.load_settings().get("auth_usage_outbox") or []
    assert sum(int(row.get("files") or 0) for row in outbox) == 4
    with get_session() as session:
        assert session.query(ExtractedRow).filter_by(period_id=periods[loser]).count() == 0
        assert session.query(DataPack).filter_by(period_id=periods[loser]).count() == 0


def test_signed_in_online_like_concurrent_imports_server_stays_capped(
    isolated, monkeypatch
):
    session, month = _install_signed_in(monkeypatch, used=95)
    calls: list[tuple[str, dict]] = []
    server = {"used": 95, "lock": threading.Lock()}

    def fake_call(name: str, body: dict, active: dict):
        calls.append((name, dict(body)))
        if name == "check-quota":
            with server["lock"]:
                used = server["used"]
            return {
                "allowed": used + int(body.get("file_count") or 0) <= 100,
                "month": month,
                "files_used": used,
                "file_limit": 100,
                "plan": "starter",
            }
        if name == "record-usage":
            with server["lock"]:
                server["used"] += int(body.get("files_processed") or 0)
                used = server["used"]
            return {
                "month": month,
                "files_used": used,
                "file_limit": 100,
                "plan": "starter",
            }
        raise AssertionError(name)

    monkeypatch.setattr(auth, "_network_available", lambda: True)
    monkeypatch.setattr(auth, "_call_function", fake_call)
    periods, jobs, results = _run_two_concurrent_periods(isolated, monkeypatch)
    assert server["used"] == 99
    state = auth.get_auth_state()
    assert state["files_used"] == 99
    assert state["usage_pending"] == 0
    assert state["file_limit"] == 100
    succeeded = [i for i in range(2) if results[i]["ok"]]
    refused = [i for i in range(2) if not results[i]["ok"]]
    assert len(succeeded) == 1 and len(refused) == 1, results
    winner, loser = succeeded[0], refused[0]
    assert dump.get_job(jobs[winner])["status"] in {"done", "done_with_warnings"}
    loser_job = dump.get_job(jobs[loser])
    assert loser_job["status"] == "failed"
    assert "100 files" in (loser_job["error_message"] or "")
    assert dump.list_period_files(periods[loser]) == []
    copies = [path for path in files_root().rglob("*") if path.is_file()]
    assert len(copies) == 4
    record_calls = [body for name, body in calls if name == "record-usage"]
    assert sum(int(body.get("files_processed") or 0) for body in record_calls) == 4
    assert settings.load_settings().get("auth_usage_outbox") == []
    from apps.engine import pipeline

    loser_pack = pipeline.get_period_pack(periods[loser])
    assert not loser_pack or (
        not loser_pack.get("exists") and not loser_pack.get("outputs")
    )


# ---------------------------------------------------------------------------
# MEDIUM: durable pack rollback journal and per-job derivative cleanup
# ---------------------------------------------------------------------------

_ROLLBACK_CRASH_CHILD = """
import os, sys
from pathlib import Path
from apps.engine import auth, dump, license as license_module
auth.get_session = lambda: None
mode = sys.argv[1]
period_id = int(sys.argv[2])
folder = sys.argv[3]
job_marker = sys.argv[4]
if mode in {"discard", "discard_nopack"}:
    def stop(*_args, **_kwargs):
        os._exit(42)
    dump._discard_refused_parsed_job = stop
elif mode == "rollback":
    original_clear = dump._clear_app_pack_files
    def clear_then_die(target, extra):
        original_clear(target, extra)
        os._exit(42)
    dump._clear_app_pack_files = clear_then_die
original_parse = dump.parse_period_banks
def inject_then_parse(period, job):
    license_module.record_ingested(1, receipt_id="inject-other-job-charge")
    return original_parse(period, job)
dump.parse_period_banks = inject_then_parse
job_id = dump.start_job(period_id)["id"]
Path(job_marker).write_text(str(job_id), encoding="utf-8")
dump.ingest_paths(job_id, [folder])
"""


def _crash_refused_import(mode: str, period_id: int, folder: Path, marker: Path) -> int:
    reset_engine()
    child = subprocess.run(
        [sys.executable, "-c", _ROLLBACK_CRASH_CHILD, mode, str(period_id), str(folder), str(marker)],
        timeout=90,
    )
    assert child.returncode == 42, child.returncode
    reset_engine()
    return int(marker.read_text(encoding="utf-8"))


def _period_folder_and_preflight(period_id: int):
    from apps.engine import preflight
    from apps.engine.db import Period
    from apps.engine.settings import isolated_period_output_dir

    with get_session() as session:
        period = session.get(Period, period_id)
        folder = isolated_period_output_dir(period)
    return folder, Path(preflight.report_path(period_id))


def _fk_violations() -> list:
    with get_session() as session:
        return list(session.connection().exec_driver_sql("PRAGMA foreign_key_check").fetchall())


@pytest.mark.parametrize("mode", ["rollback", "discard"])
def test_crash_during_refusal_cleanup_restores_prior_pack_and_removes_derivatives(
    isolated, mode
):
    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_month": month,
            "license_files_used": 92,
        }
    )
    period_id = _new_period("Crash Rollback Client")
    base_folder = isolated / "base"
    for index in range(3):
        _write_valid_csv(base_folder, 300 + index)
    base = dump.ingest_paths(dump.start_job(period_id)["id"], [str(base_folder)])
    assert base["status"] in {"done", "done_with_warnings"}
    assert license_module.get_license_status()["files_used"] == 95

    folder, report_path = _period_folder_and_preflight(period_id)
    prior_summary = (folder / "pack_summary.json").read_bytes()
    prior_workbooks = {
        p.name: p.read_bytes()
        for p in folder.iterdir()
        if p.is_file() and p.suffix == ".xlsx"
    }
    assert prior_workbooks
    prior_report = report_path.read_bytes()
    with get_session() as session:
        prior_pack = session.query(DataPack).filter_by(period_id=period_id).one()
        prior_pack_id = prior_pack.id
        prior_pack_row_count = prior_pack.row_count

    fit_folder = isolated / "fit5"
    for index in range(5):
        _write_valid_csv(fit_folder, 470 + index)
    job_id = _crash_refused_import(mode, period_id, fit_folder, isolated / f"job-{mode}.txt")

    # The killed job left its new pack (or, in rollback mode, already cleared
    # the folder before the kill) and, in discard mode, its rows/extracted rows.
    if mode == "discard":
        assert (folder / "pack_summary.json").read_bytes() != prior_summary
        with get_session() as session:
            rows = session.query(StoredFile).filter_by(job_id=job_id).all()
            row_ids = [row.id for row in rows]
            assert len(rows) == 5
            assert (
                session.query(ExtractedRow)
                .filter(ExtractedRow.file_id.in_(row_ids))
                .count()
                > 0
            )
        previews = get_library_path() / "cache" / "previews"
        previews.mkdir(parents=True, exist_ok=True)
        preview = previews / f"{row_ids[0]}_p1_0123456789abcdef.jpg"
        preview.write_bytes(b"preview")
    else:
        assert not (folder / "pack_summary.json").exists() or (
            folder / "pack_summary.json"
        ).read_bytes() != prior_summary
        preview = None

    assert dump.reconcile_interrupted_work() >= 1
    dump.resume_interrupted_imports()
    # A second recovery pass must be harmless.
    dump.reconcile_interrupted_work()
    dump.resume_interrupted_imports()

    status = license_module.get_license_status()
    assert status["files_used"] == 96
    rows = dump.list_period_files(period_id)
    assert sorted(row["original_name"] for row in rows) == [
        "statement_300.csv",
        "statement_301.csv",
        "statement_302.csv",
    ]
    copies = [path for path in files_root().rglob("*") if path.is_file()]
    assert len(copies) == 3
    assert (folder / "pack_summary.json").read_bytes() == prior_summary
    assert {
        p.name: p.read_bytes()
        for p in folder.iterdir()
        if p.is_file() and p.suffix == ".xlsx"
    } == prior_workbooks
    assert report_path.read_bytes() == prior_report
    with get_session() as session:
        pack_rows = session.query(DataPack).filter_by(period_id=period_id).all()
        assert len(pack_rows) == 1
        assert pack_rows[0].id == prior_pack_id
        assert pack_rows[0].row_count == prior_pack_row_count
        job = session.get(Job, job_id)
        assert job is not None and job.status == "failed"
        assert session.query(ExtractedRow).filter(ExtractedRow.file_id.not_in(
            [row.id for row in session.query(StoredFile).all()]
        )).count() == 0
    assert _fk_violations() == []
    if preview is not None:
        assert not preview.exists()
    journal_root = get_library_path() / dump._ROLLBACK_JOURNAL_ROOT
    assert not journal_root.exists() or not any(journal_root.iterdir())


def test_crash_during_discard_on_period_without_prior_pack_leaves_no_pack(isolated):
    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_month": month,
            "license_files_used": 96,
        }
    )
    period_id = _new_period("No Prior Pack Client")
    folder = isolated / "fit4"
    for index in range(4):
        _write_valid_csv(folder, 510 + index)
    job_id = _crash_refused_import(
        "discard_nopack", period_id, folder, isolated / "job-nopack.txt"
    )
    out_folder, report_path = _period_folder_and_preflight(period_id)
    assert any(out_folder.iterdir())

    dump.reconcile_interrupted_work()
    dump.resume_interrupted_imports()

    assert license_module.get_license_status()["files_used"] == 97
    assert dump.list_period_files(period_id) == []
    assert not [path for path in files_root().rglob("*") if path.is_file()]
    assert not out_folder.exists() or not list(out_folder.iterdir())
    assert not report_path.exists()
    with get_session() as session:
        assert session.query(DataPack).filter_by(period_id=period_id).count() == 0
        assert session.query(ExtractedRow).filter_by(period_id=period_id).count() == 0
        job = session.get(Job, job_id)
        assert job is not None and job.status == "failed"
        assert "100 files" in (job.error_message or "")
    assert _fk_violations() == []


# ---------------------------------------------------------------------------
# MEDIUM: archive review specifics stay visible with a preflight error
# ---------------------------------------------------------------------------

def test_archive_review_specifics_survive_preflight_error_messages(isolated, monkeypatch):
    period_id = _new_period("Archive Review Client")

    empty = isolated / "empty.zip"
    with zipfile.ZipFile(empty, "w"):
        pass
    folders = isolated / "folders_only.zip"
    with zipfile.ZipFile(folders, "w") as bundle:
        bundle.writestr("client/", b"")
    symlink = isolated / "symlink_only.zip"
    with zipfile.ZipFile(symlink, "w") as bundle:
        info = zipfile.ZipInfo("link.csv")
        info.external_attr = 0o120777 << 16
        bundle.writestr(info, b"target")
    big = isolated / "big_member.zip"
    with zipfile.ZipFile(big, "w") as bundle:
        bundle.writestr("member.csv", _csv_text(77).encode("utf-8"))

    cases = [
        (empty, "empty", "is empty"),
        (folders, "folders_only.zip", "only folders"),
        (symlink, "symlink_only.zip", "linked entry"),
    ]
    for archive, name, phrase in cases:
        job = dump.ingest_paths(dump.start_job(period_id)["id"], [str(archive)])
        message = job["error_message"] or ""
        assert message.startswith("Archive review:"), message
        assert name in message and phrase in message.lower(), message
        assert any(name in warning and phrase in warning.lower() for warning in job["warnings"]), job["warnings"]

    monkeypatch.setattr(archives, "MAX_MEMBER_BYTES", 10)
    job = dump.ingest_paths(dump.start_job(period_id)["id"], [str(big)])
    message = job["error_message"] or ""
    assert message.startswith("Archive review:"), message
    assert "big_member.zip" in message and "larger than 100 MB" in message
    assert any("big_member.zip" in warning and "larger than 100 MB" in warning for warning in job["warnings"]), job["warnings"]


# ---------------------------------------------------------------------------
# LOW: locked settings must not be blamed on the output folder
# ---------------------------------------------------------------------------

def test_locked_settings_still_packs_and_recovers_charge_once(isolated, monkeypatch):
    month = time.strftime("%Y-%m")
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_month": month,
            "license_files_used": 95,
            "keep_this_key": "must-survive",
        }
    )
    assert "pack_library_id" not in settings.load_settings()
    period_id = _new_period("Settings Lock Client")
    folder = isolated / "lock-batch"
    for index in range(4):
        _write_valid_csv(folder, 610 + index)
    real_write = settings._write_settings_atomic

    def fail_write(path, payload):
        raise PermissionError("simulated locked settings.json")

    monkeypatch.setattr(settings, "_write_settings_atomic", fail_write)
    job = dump.ingest_paths(dump.start_job(period_id)["id"], [str(folder)])
    assert job["status"] in {"done", "done_with_warnings"}, job
    assert "output folder cannot be written" not in (job["error_message"] or "").lower()
    assert "output folder cannot be written" not in json.dumps(job.get("preflight") or {}).lower()
    from apps.engine import pipeline

    pack = pipeline.get_period_pack(period_id)
    assert pack and pack["exists"] and pack["outputs"]
    assert all(Path(item["path"]).is_file() for item in pack["outputs"])
    assert job["id"] in dump._pending_usage_job_ids()

    monkeypatch.setattr(settings, "_write_settings_atomic", real_write)
    reset_engine()
    dump.reconcile_interrupted_work()
    assert license_module.get_license_status()["files_used"] == 99
    assert dump._pending_usage_job_ids() == []
    dump.reconcile_interrupted_work()
    assert license_module.get_license_status()["files_used"] == 99
    saved = settings.load_settings()
    assert saved["keep_this_key"] == "must-survive"
    assert saved["license_plan"] == "starter"
