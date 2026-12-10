"""Synthetic bridge between the checkpoint proof and managed intake.

This is not a desktop resume implementation. It covers an interruption after
the managed file and its StoredFile row have committed, but before parsing or
usage. The fixture controls job identity and simulates receipt handling locally.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

from apps.engine import auth, dump
from apps.engine.clients import create_client
from apps.engine.db import Job, Period, StoredFile, get_session, reset_engine
from apps.engine.import_checkpoint import ImportCheckpoint, ImportScope, PublishedCopy
from apps.engine.library import files_root, resolve_storage_key
from apps.engine.periods import create_period
from apps.engine.settings import set_output_root
from apps.engine.tests.test_stage3_bank import write_hdfc
from make_test_dump import pdf_with_text

MONTH = "2026-12"
CRASH_CODE = 42

_CHILD = """
import os
import sys
from apps.engine import auth, dump

# No service calls in the synthetic child, even if it misses the cut point.
auth.get_session = lambda: None
dump.assert_can_ingest = lambda _count: None
dump.record_ingested = lambda _count: os._exit(43)
dump.parse_period_banks = lambda _period, _job: os._exit(42)
dump.ingest_paths(int(sys.argv[1]), [sys.argv[2]])
"""


def _publish_from_job(scope, job_id, expected_digest):
    """Confirm the committed row, physical bytes and library scope before journaling."""
    with get_session() as session:
        period = session.get(Period, int(scope.period_id))
        job = session.get(Job, job_id)
        assert str(period.client_id) == scope.client_id
        assert job.client_id == period.client_id and job.period_id == period.id
        row = session.query(StoredFile).filter_by(job_id=job_id, period_id=period.id).one()
        assert row.content_sha256 == expected_digest
        assert row.storage_key.split("/")[:2] == [scope.client_id, scope.period_id]
        managed = resolve_storage_key(row.storage_key)
        assert hashlib.sha256(managed.read_bytes()).hexdigest() == expected_digest
        return PublishedCopy(row.content_sha256, row.storage_key, MONTH)


def _fake_service_accept(db_path, intent):
    """Simulate an idempotent receipt endpoint without network or customer usage."""
    with sqlite3.connect(db_path) as service:
        service.execute("CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, month TEXT)")
        service.execute("INSERT OR IGNORE INTO receipts VALUES (?, ?)", (intent.receipt_id, intent.month))
        assert service.execute("SELECT month FROM receipts WHERE id=?", (intent.receipt_id,)).fetchone() == (
            intent.month,
        )


def test_managed_copy_survives_process_exit_then_next_item_and_receipt_replay(tmp_path, monkeypatch):
    # Both processes get a new disposable library; no client data or real session.
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(dump, "assert_can_ingest", lambda _count: None)
    normal_usage_calls = []
    monkeypatch.setattr(dump, "record_ingested", normal_usage_calls.append)
    reset_engine()
    try:
        assert Path(files_root()).is_relative_to(tmp_path)
        set_output_root(str(tmp_path / "exports"))
        inbox = tmp_path / "inbox"
        inbox.mkdir()
        first_file = write_hdfc(inbox)
        first_digest = hashlib.sha256(first_file.read_bytes()).hexdigest()
        duplicate = shutil.copyfile(first_file, inbox / "duplicate.pdf")
        second_file = inbox / "second.pdf"
        second_file.write_bytes(pdf_with_text([
            "HDFC Bank Account Statement", "Account Number 50100123876543",
            "IFSC HDFC0001234", "Opening Balance 1000.00",
            "05/07/2026 UPI merchant Withdrawal 25.00 975.00",
            "Closing Balance 975.00",
        ]))
        second_digest = hashlib.sha256(second_file.read_bytes()).hexdigest()
        assert first_digest != second_digest

        client = create_client("Synthetic CA Resume")["id"]
        period = create_period(client, "Jul 2026")["id"]
        scope = ImportScope("fake-account", "fake-org", str(client), str(period))
        journal_path = tmp_path / "checkpoint.sqlite"
        service_path = tmp_path / "simulated-receipts.sqlite"
        with ImportCheckpoint(journal_path) as journal:
            journal.create_batch(scope, "fixture-batch", ["first", "next", "duplicate"])

        first_job = dump.start_job(period)["id"]
        # Model a true application handover, not two concurrent writers.
        reset_engine()
        result = subprocess.run(
            [sys.executable, "-c", _CHILD, str(first_job), str(first_file)], timeout=40,
        )
        assert result.returncode == CRASH_CODE
        first_copy = _publish_from_job(scope, first_job, first_digest)
        assert dump.get_job(first_job)["status"] == "parsing"
        first_file.unlink()  # Resume must use the managed copy, not the source.
        assert dump.reconcile_interrupted_work() == 1

        with ImportCheckpoint(journal_path) as journal:
            assert journal.next_item(scope, "fixture-batch") == "first"
            retained = journal.finish_item(scope, "fixture-batch", "first", first_copy)
            assert retained.status == "retained"
            intent, = journal.pending_usage(scope)
            _fake_service_accept(service_path, intent)
            # Lost acknowledgement: leave the receipt pending before reopening.

        with ImportCheckpoint(journal_path) as journal:
            assert journal.next_item(scope, "fixture-batch") == "next"
            assert journal.finish_item(scope, "fixture-batch", "first", first_copy) == retained
            retry, = journal.pending_usage(scope)
            assert retry == intent
            _fake_service_accept(service_path, retry)
            assert journal.acknowledge_usage(scope, retry.receipt_id)

            next_job = dump.start_job(period)["id"]
            dump.ingest_paths(next_job, [str(second_file)])
            next_copy = _publish_from_job(scope, next_job, second_digest)
            assert journal.finish_item(scope, "fixture-batch", "next", next_copy).status == "retained"
            next_intent, = journal.pending_usage(scope)
            _fake_service_accept(service_path, next_intent)
            assert journal.acknowledge_usage(scope, next_intent.receipt_id)

            duplicate_job = dump.start_job(period)["id"]
            dump.ingest_paths(duplicate_job, [str(duplicate)])
            outcome = journal.finish_item(scope, "fixture-batch", "duplicate", first_copy)
            assert outcome.status == "duplicate" and outcome.receipt_id is None
            assert journal.next_item(scope, "fixture-batch") is None
            assert journal.pending_usage(scope) == []

        with get_session() as session:
            rows = session.query(StoredFile).filter_by(period_id=period).all()
            assert {row.content_sha256 for row in rows} == {first_digest, second_digest}
            assert len(rows) == 2
            assert all(row.parse_outcome == "processed" for row in rows)
        managed_paths = [p for p in (files_root() / str(client) / str(period)).iterdir() if p.is_file()]
        assert {hashlib.sha256(p.read_bytes()).hexdigest() for p in managed_paths} == {
            first_digest, second_digest,
        }
        assert len(managed_paths) == 2
        # Currently the normal path only observes the uninterrupted copy after
        # return; this was a spy, not real usage. The simulated journal receiver
        # recorded exactly one stable intent for each retained file.
        assert normal_usage_calls == [1]
        with sqlite3.connect(service_path) as service:
            assert set(service.execute("SELECT id, month FROM receipts")) == {
                (intent.receipt_id, MONTH), (next_intent.receipt_id, MONTH),
            }
    finally:
        reset_engine()
