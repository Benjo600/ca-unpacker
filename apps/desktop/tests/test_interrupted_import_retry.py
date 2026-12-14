"""Exercise an explicit re-add through the desktop picker and import bridge."""
from __future__ import annotations

import hashlib
import subprocess
import sys

from apps.desktop import app, workspace_access
from apps.engine import auth, dump
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.library import resolve_storage_key
from apps.engine.periods import create_period
from apps.engine.tests.test_interrupted_intake_candidate import _CHILD
from apps.engine.tests.test_stage3_bank import write_hdfc


def test_readd_interrupted_original_via_picker_retains_once(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(workspace_access, "_require_cloud_auth", lambda: False)
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(app.updates, "assert_update_allows_ingest", lambda: None)
    monkeypatch.setattr(app, "assert_can_ingest", lambda _: None)
    monkeypatch.setattr(dump, "assert_can_ingest", lambda _: None)
    monkeypatch.setattr(app, "_run_job_thread", lambda _, run: run())
    charges = []
    monkeypatch.setattr(dump, "record_ingested", charges.append)
    reset_engine()
    try:
        period = create_period(create_client("Synthetic retry firm")["id"], "Jul 2026")["id"]
        source = write_hdfc(tmp_path)
        job = dump.start_job(period)["id"]

        reset_engine()
        child = subprocess.run(
            [sys.executable, "-c", _CHILD, str(job), str(source), "after"], timeout=30
        )
        assert child.returncode == 42
        assert dump.reconcile_interrupted_work() == 1

        api = app.DesktopApi()
        interrupted, = api.get_period_desk(period)["files"]
        assert interrupted["storage_key"] == ""
        assert interrupted["parse_reason_code"] == "interrupted_intake"
        candidate, = dump.verified_interrupted_copy_candidates(job)
        original_digest = hashlib.sha256(source.read_bytes()).hexdigest()
        assert candidate.sha256 == original_digest
        assert charges == []

        class Picker:
            def create_file_dialog(self, *_args, **_kwargs):
                return [str(source)]

        monkeypatch.setattr(app, "_WINDOW", Picker())
        picked = api.pick_files()
        assert picked == {"ok": True, "paths": [str(source)]}
        imported = api.start_dump(period, picked["paths"])
        assert imported["ok"], imported
        rows = api.get_period_desk(period)["files"]
        kept, = [row for row in rows if row["storage_key"]]
        assert kept["parse_outcome"] == "processed" and kept["parse_row_count"] == 3
        assert kept["content_sha256"] == original_digest
        assert hashlib.sha256(resolve_storage_key(kept["storage_key"]).read_bytes()).hexdigest() == original_digest
        assert charges == [1]
        assert [row["id"] for row in rows if not row["storage_key"]] == [interrupted["id"]]
        assert dump.verified_interrupted_copy_candidates(job) == [candidate]

        again = api.start_dump(period, api.pick_files()["paths"])
        assert again["ok"], again
        assert api.get_job(again["job_id"])["job"]["intake_duplicate_count"] == 1
        assert [r["id"] for r in api.get_period_desk(period)["files"] if r["storage_key"]] == [kept["id"]]
        assert charges == [1]
    finally:
        reset_engine()
