"""Automatic recovery of an interrupted import without duplicate files/usage."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

from apps.engine import auth, dump
from apps.engine.clients import create_client
from apps.engine.db import StoredFile, get_session, reset_engine
from apps.engine.license import activate_key, get_license_status
from apps.engine.periods import create_period
from apps.engine.tests.test_stage3_bank import write_hdfc

_CHILD = """
import os
import sys
from pathlib import Path
from apps.engine import auth, dump

auth.get_session = lambda: None
dump.assert_can_ingest = lambda _: None
cut = sys.argv[1]
job_id = int(sys.argv[2])
paths = sys.argv[3:]
replace = Path.replace
if cut == "before_publish":
    def stop_before(self, target):
        if str(self).endswith(".incoming"):
            os._exit(42)
        return replace(self, target)
    Path.replace = stop_before
elif cut == "after_publish":
    def stop_after(self, target):
        if str(self).endswith(".incoming"):
            replace(self, target)
            os._exit(42)
        return replace(self, target)
    Path.replace = stop_after
elif cut == "after_commit_before_classify":
    dump.classify_path = lambda _: os._exit(42)
elif cut == "during_parse":
    dump.parse_period_banks = lambda *_: os._exit(42)
elif cut == "resume_during_parse":
    dump.reconcile_interrupted_work()
    dump.parse_period_banks = lambda *_: os._exit(43)
    dump.resume_interrupted_imports()
    raise SystemExit(0)
dump.ingest_paths(job_id, paths)
"""


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(auth, "get_session", lambda: None)
    reset_engine()
    activate_key("PRO-TEST", network_available=False)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    first = write_hdfc(inbox)
    second = inbox / "HDFC_Statement_Sep2026.pdf"
    second.write_bytes(first.read_bytes().replace(b"50100123456789", b"50100123456790"))
    period = create_period(create_client("Synthetic Resume")["id"], "Jul 2026")["id"]
    try:
        yield first, second, period
    finally:
        reset_engine()


def _crash(cut: str, job_id: int, *paths: Path) -> None:
    reset_engine()
    child = subprocess.run(
        [sys.executable, "-c", _CHILD, cut, str(job_id), *[str(path) for path in paths]],
        timeout=60,
    )
    assert child.returncode in {42, 43}, child.returncode
    reset_engine()


@pytest.mark.parametrize(
    "cut", ["before_publish", "after_publish", "after_commit_before_classify", "during_parse"]
)
def test_resume_finishes_at_every_publish_boundary_once(workspace, cut):
    source, _second, period = workspace
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    job_id = dump.start_job(period)["id"]
    _crash(cut, job_id, source)

    assert dump.reconcile_interrupted_work() == 1
    assert source.name in {row["original_name"] for row in dump.get_job(job_id)["files"]}
    assert dump.resume_interrupted_imports() == [job_id]
    finished = dump.get_job(job_id)
    assert finished["status"] == "done", finished
    assert finished["outcome_counts"]["processed"] == 1
    files = dump.list_period_files(period)
    assert len(files) == 1
    assert files[0]["content_sha256"] == digest
    assert files[0]["parse_outcome"] == "processed"
    assert get_license_status()["files_used"] == 1
    assert dump.resume_interrupted_imports() == []
    assert get_license_status()["files_used"] == 1
    with get_session() as session:
        row = session.query(StoredFile).filter_by(period_id=period).one()
        assert row.source_path is None and row.planned_sha256 is None
        assert row.usage_recorded_at is not None


def test_two_item_resume_continues_remaining_source_and_skips_vanished(workspace):
    first, second, period = workspace
    job_id = dump.start_job(period)["id"]
    _crash("after_commit_before_classify", job_id, first, second)
    retained = {
        row["original_name"] for row in dump.list_period_files(period) if row["storage_key"]
    }
    assert len(retained) == 1
    # Removing the uncopied original before restart must not stop the retained
    # item; the missing one is reported instead of grabbing another file.
    vanished = second if first.name in retained else first
    vanished.unlink()
    assert dump.reconcile_interrupted_work() == 1
    assert dump.resume_interrupted_imports() == [job_id]
    stored = [row for row in dump.list_period_files(period) if row["storage_key"]]
    assert {row["original_name"] for row in stored} == retained
    assert stored[0]["parse_outcome"] == "processed"
    assert get_license_status()["files_used"] == 1
    finished = dump.get_job(job_id)
    gone = next(row for row in finished["files"] if row["original_name"] == vanished.name)
    assert gone["parse_reason_code"] in {"source_missing", "copy_failed"}


def test_resume_reuses_existing_period_copy_without_duplicate_or_charge(workspace):
    source, _second, period = workspace
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    job_id = dump.start_job(period)["id"]
    _crash("before_publish", job_id, source)
    assert dump.reconcile_interrupted_work() == 1

    # Another import already retained the same bytes in this period.
    duplicate = source.with_name("Same bytes from another folder.pdf")
    duplicate.write_bytes(source.read_bytes())
    other_job = dump.start_job(period)["id"]
    dump.ingest_paths(other_job, [str(duplicate)])
    assert get_license_status()["files_used"] == 1

    assert dump.resume_interrupted_imports() == [job_id]
    files = dump.list_period_files(period)
    assert len(files) == 1
    assert files[0]["content_sha256"] == digest
    assert get_license_status()["files_used"] == 1
    from apps.engine.library import files_root

    period_dir = Path(files_root()) / str(files[0]["storage_key"]).rsplit("/", 1)[0]
    managed = [p for p in period_dir.iterdir() if p.is_file()]
    assert len(managed) == 1


def test_resume_failure_log_omits_exception_text_and_customer_paths(
    workspace, monkeypatch, caplog
):
    monkeypatch.setattr(dump, "pending_resume_job_ids", lambda: [7])

    def fail(job_id):
        raise OSError(r"C:\Clients\Acme Private\statement-2026.pdf")

    monkeypatch.setattr(dump, "resume_interrupted_job", fail)
    with caplog.at_level(logging.WARNING):
        assert dump.resume_interrupted_imports() == []
    assert "OSError" in caplog.text
    assert "Acme Private" not in caplog.text
    assert "statement-2026" not in caplog.text


def test_crash_after_resume_usage_does_not_charge_twice(workspace):
    source, _second, period = workspace
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    job_id = dump.start_job(period)["id"]
    _crash("during_parse", job_id, source)
    _crash("resume_during_parse", job_id)
    assert dump.reconcile_interrupted_work() == 1
    assert get_license_status()["files_used"] == 1

    assert dump.resume_interrupted_imports() == [job_id]
    files = dump.list_period_files(period)
    assert len(files) == 1
    assert files[0]["content_sha256"] == digest
    assert files[0]["parse_outcome"] == "processed"
    assert get_license_status()["files_used"] == 1
    with get_session() as session:
        row = session.query(StoredFile).filter_by(period_id=period).one()
        assert row.usage_recorded_at is not None
    assert dump.get_job(job_id)["status"] == "done"
