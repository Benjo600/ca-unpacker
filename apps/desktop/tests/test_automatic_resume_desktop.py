"""Desktop startup recovery wiring for interrupted synthetic imports."""
from __future__ import annotations

import hashlib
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
