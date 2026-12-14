"""Desktop recovery notice checks against an interrupted synthetic process."""
from __future__ import annotations

import json
import subprocess
import sys
from uuid import uuid4

from apps.desktop import workspace_access
from apps.desktop.app import DesktopApi
from apps.engine import auth, dump
from apps.engine.clients import create_client
from apps.engine.db import StoredFile, get_session, reset_engine
from apps.engine.library import resolve_storage_key
from apps.engine.periods import create_period
from apps.engine.settings import save_settings
from apps.engine.tests.test_interrupted_intake_candidate import _CHILD


def test_desktop_check_is_account_and_period_scoped_and_read_only(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(workspace_access, "_require_cloud_auth", lambda: True)
    session_data = {"generation": "synthetic-session", "access_token": "not-a-real-token"}
    monkeypatch.setattr(auth, "get_session", lambda: session_data)

    def unexpected_side_effect(*_args, **_kwargs):
        raise AssertionError("No network or billing is allowed in this test.")

    monkeypatch.setattr(workspace_access.httpx, "get", unexpected_side_effect)
    monkeypatch.setattr(dump, "record_ingested", unexpected_side_effect)
    monkeypatch.setattr(auth, "record_usage", unexpected_side_effect)
    reset_engine()
    try:
        subject = str(uuid4())
        save_settings({
            workspace_access.OWNER_KEY: subject,
            workspace_access.VERIFY_KEY: {"generation": "synthetic-session", "subject": subject},
        })
        period = create_period(create_client("Acme")["id"], "Jul 2026")["id"]
        other = create_period(create_client("Other practice client")["id"], "Jul 2026")["id"]
        source = tmp_path / "PrivateSyntheticSource.csv"
        body = b"Date,Description,Amount\n2026-07-04,Synthetic check,14\n"
        source.write_bytes(body)
        job = dump.start_job(period)["id"]

        reset_engine()
        child = subprocess.run(
            [sys.executable, "-c", _CHILD, str(job), str(source), "after"], timeout=30
        )
        assert child.returncode == 42
        assert dump.reconcile_interrupted_work() == 1
        source.unlink()
        private_candidate, = dump.verified_interrupted_copy_candidates(job)
        artifact = resolve_storage_key(private_candidate.artifact_key)
        assert artifact.read_bytes() == body

        bridge = DesktopApi()
        assert bridge.check_interrupted_import(period)["ok"] is False
        assert bridge.get_period_desk(other)["interrupted_copy_check_available"] is False
        assert bridge.check_interrupted_import(other) == {"ok": True, "verified_local_copy": False}
        assert bridge.check_interrupted_import(period)["ok"] is False

        # Opening a period checks metadata only; it doesn't hash anything.
        with monkeypatch.context() as no_hash:
            no_hash.setattr(dump, "_sha256_of", unexpected_side_effect)
            desk = bridge.get_period_desk(period)
            assert desk["interrupted_copy_check_available"] is True
            missing, = desk["files"]
            assert missing["parse_outcome"] == "failed"
            assert missing["parse_reason_code"] == "interrupted_intake"
            assert "Check for a local copy" in missing["classify_reason"]
        outcome = bridge.check_interrupted_import(period)
        assert outcome == {"ok": True, "verified_local_copy": True}
        payload = json.dumps(outcome)
        assert all(s not in payload for s in (str(artifact), private_candidate.artifact_key,
                                              private_candidate.sha256, source.name))
        assert artifact.read_bytes() == body
        with get_session() as session:
            row = session.get(StoredFile, private_candidate.file_id)
            assert not row.storage_key and row.content_sha256 is None
            assert row.pending_copy_sha256 == private_candidate.sha256
        assert bridge.check_interrupted_import(period) == outcome

        # A subsequent missing local file must not be reported as present.
        artifact.unlink()
        assert bridge.check_interrupted_import(period) == {"ok": True, "verified_local_copy": False}

        # A different validated account and a signed-out session see no recovery data.
        save_settings({
            workspace_access.VERIFY_KEY: {"generation": "synthetic-session", "subject": str(uuid4())},
        })
        denied = bridge.check_interrupted_import(period)
        assert denied["ok"] is False and "another account" in denied["error"]
        assert "verified_local_copy" not in denied
        session_data = None
        assert bridge.check_interrupted_import(period)["ok"] is False
    finally:
        reset_engine()
