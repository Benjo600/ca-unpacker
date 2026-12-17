"""Desktop startup recovery wiring for interrupted synthetic imports."""
from __future__ import annotations

import hashlib
import logging
import subprocess
import sys

from apps.desktop import app as desktop_app
from apps.engine import auth, dump
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.license import activate_key, get_license_status
from apps.engine.periods import create_period
from apps.engine.tests.test_automatic_resume import _CHILD
from apps.engine.tests.test_stage3_bank import write_hdfc


def test_desktop_startup_recovery_resumes_interrupted_import_once(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(auth, "get_session", lambda: None)
    reset_engine()
    try:
        activate_key("PRO-TEST", network_available=False)
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        source = write_hdfc(inbox)
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        period = create_period(create_client("Synthetic Desktop")["id"], "Jul 2026")["id"]
        job_id = dump.start_job(period)["id"]
        reset_engine()
        child = subprocess.run(
            [sys.executable, "-c", _CHILD, "before_publish", str(job_id), str(source)],
            timeout=60,
        )
        assert child.returncode == 42
        reset_engine()

        assert desktop_app.reconcile_interrupted_work() == 1
        assert desktop_app.resume_interrupted_imports() == [job_id]
        files = dump.list_period_files(period)
        assert len(files) == 1
        assert files[0]["content_sha256"] == digest
        assert files[0]["parse_outcome"] == "processed"
        assert get_license_status()["files_used"] == 1
        assert desktop_app.resume_interrupted_imports() == []
        assert get_license_status()["files_used"] == 1
    finally:
        reset_engine()


def test_startup_resume_warning_does_not_log_customer_paths(monkeypatch, caplog):
    def fail():
        raise OSError(r"C:\Clients\Acme Private\statement-2026.pdf")

    monkeypatch.setattr(dump, "pending_resume_job_ids", fail)
    with caplog.at_level(logging.WARNING):
        desktop_app._resume_interrupted_in_background()
    assert "OSError" in caplog.text
    assert "Acme Private" not in caplog.text
    assert "statement-2026" not in caplog.text


def test_recovery_start_failure_keeps_workspace_available_and_allows_retry(
    tmp_path, monkeypatch, caplog
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(desktop_app, "local_workspace_access", lambda: "allowed")
    monkeypatch.setattr(desktop_app, "_require_cloud_auth", lambda: True)
    monkeypatch.setattr(desktop_app, "reconcile_interrupted_work", lambda: 0)
    monkeypatch.setattr(auth, "get_session", lambda: None)
    attempts = []
    resumed = []
    monkeypatch.setattr(desktop_app, "_resume_thread_running", False)
    monkeypatch.setattr(dump, "pending_resume_job_ids", lambda: [7])
    monkeypatch.setattr(desktop_app, "resume_interrupted_imports", lambda: resumed.append(7))

    class SimulatedThread:
        def __init__(self, *, target, daemon):
            assert daemon is True
            self.target = target

        def start(self):
            attempts.append("start")
            if len(attempts) == 1:
                raise RuntimeError(r"Cannot start worker for C:\Clients\Acme Private")
            self.target()

    monkeypatch.setattr(desktop_app.threading, "Thread", SimulatedThread)

    reset_engine()
    try:
        bridge = desktop_app.DesktopApi()
        with caplog.at_level(logging.WARNING):
            assert bridge.get_state()["app_version"]
        assert desktop_app._resume_thread_running is False
        assert not resumed
        assert "RuntimeError" in caplog.text
        assert "Acme Private" not in caplog.text
        assert bridge.get_state()["app_version"]
        assert resumed == [7]
        assert desktop_app._resume_thread_running is False
        # After a successful start, another workspace read must not start
        # the same worker a third time.
        assert bridge.get_state()["app_version"]
        assert attempts == ["start", "start"]
    finally:
        reset_engine()
