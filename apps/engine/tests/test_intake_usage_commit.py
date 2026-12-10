from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from apps.engine import dump
from apps.engine import intake_usage_commit as receipts
from apps.engine.clients import create_client
from apps.engine.db import IntakeReceipt, Job, StoredFile, get_session, reset_engine, utcnow
from apps.engine.library import files_root
from apps.engine.periods import create_period

_CHILD = """
import json, os, sys
from sqlalchemy import event
from sqlalchemy.orm import Session
from apps.engine.db import IntakeReceipt, StoredFile
from apps.engine.intake_usage_commit import Scope, activate

scope = Scope(**json.loads(sys.argv[1]))
op, cut = sys.argv[2:]
if cut == "before":
    @event.listens_for(Session, "before_commit")
    def hard_exit_after_actual_flush(session):
        intent = session.get(IntakeReceipt, op)
        row = session.get(StoredFile, intent.file_id)
        assert intent.activated_at is not None and row.storage_key == intent.storage_key
        os._exit(41)
assert activate(scope, op) == op
os._exit(42)
"""


@pytest.fixture
def candidate(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user"))
    reset_engine()
    client_id = create_client("Synthetic CA")["id"]
    period_id = create_period(client_id, "Jul 2026")["id"]
    scope = receipts.Scope(str(uuid4()), str(uuid4()), utcnow().strftime("%Y-%m"), client_id, period_id)
    job_id = dump.start_job(period_id)["id"]
    body = b"Date,Description,Amount\n2026-07-04,Synthetic check,14\n"
    key = f"{client_id}/{period_id}/a4a4a4a4_fake.csv"
    dest = files_root() / key
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(body)
    with get_session() as session:
        session.get(Job, job_id).status = "routing"
        row = StoredFile(
            job_id=job_id, period_id=period_id, original_name="fake.csv", size=len(body),
            storage_key="", pending_copy_key=key, pending_copy_sha256=hashlib.sha256(body).hexdigest(),
        )
        session.add(row)
        session.commit()
        item = row.id
    try:
        yield scope, item, dest, body
    finally:
        reset_engine()


def _assert_reserved_but_not_payable(scope, item, op):
    assert receipts.pending(scope) == []
    assert receipts.acknowledge(scope, op) is False
    with get_session() as session:
        row = session.get(StoredFile, item)
        intent = session.get(IntakeReceipt, op)
        assert row.storage_key == "" and row.content_sha256 is None
        assert row.pending_copy_key and row.pending_copy_sha256
        assert intent.activated_at is None and intent.acknowledged_at is None


def test_real_crashes_before_and_after_same_database_commit(candidate):
    scope, item, dest, body = candidate
    op = receipts.reserve(scope, item)
    assert receipts.reserve(scope, item) == op
    assert dump.reconcile_interrupted_work() == 1
    for cut, code in (("before", 41), ("after", 42)):
        _assert_reserved_but_not_payable(scope, item, op)
        reset_engine()
        p = subprocess.run([sys.executable, "-c", _CHILD, json.dumps(vars(scope)), op, cut], timeout=30)
        assert p.returncode == code
        assert dest.read_bytes() == body

    assert receipts.pending(scope) == [op]
    reset_engine()  # lost acknowledgement: a reopen must replay the exact same ID
    assert receipts.activate(scope, op) == op
    assert receipts.pending(scope) == [op]
    with get_session() as session:
        row = session.get(StoredFile, item)
        assert row.storage_key and row.content_sha256 == hashlib.sha256(body).hexdigest()
        assert row.pending_copy_key is None and row.pending_copy_sha256 is None
        assert session.query(IntakeReceipt).count() == 1
    assert receipts.acknowledge(scope, op) and receipts.acknowledge(scope, op)
    assert receipts.pending(scope) == []
    assert receipts.activate(scope, op) == op
    assert receipts.pending(scope) == []


def test_receipts_are_not_reassigned_across_owner_org_period_or_month(candidate, monkeypatch):
    scope, item, _dest, _body = candidate
    op = receipts.reserve(scope, item)
    other_month = "2099-01" if scope.usage_month != "2099-01" else "2099-02"
    for change in ({"owner_id": str(uuid4())}, {"organization_id": str(uuid4())},
                   {"period_id": scope.period_id + 1}, {"usage_month": other_month}):
        wrong = replace(scope, **change)
        with pytest.raises(ValueError):
            receipts.reserve(wrong, item)
    assert dump.reconcile_interrupted_work() == 1
    for change in ({"owner_id": str(uuid4())}, {"organization_id": str(uuid4())},
                   {"client_id": scope.client_id + 1}, {"usage_month": other_month}):
        wrong = replace(scope, **change)
        with pytest.raises(ValueError, match="No matching"):
            receipts.activate(wrong, op)
        assert not receipts.acknowledge(wrong, op)
        assert receipts.pending(wrong) == []
    year, month = map(int, other_month.split("-"))
    monkeypatch.setattr(receipts, "utcnow", lambda: datetime(year, month, 1, tzinfo=timezone.utc))
    with pytest.raises(ValueError, match="UTC usage month"):
        receipts.activate(scope, op)
    _assert_reserved_but_not_payable(scope, item, op)


def test_unreserved_or_changed_copy_cannot_register_or_create_usage(candidate):
    scope, item, dest, body = candidate
    op = receipts.reserve(scope, item)
    assert dump.reconcile_interrupted_work() == 1
    with pytest.raises(ValueError, match="ready"):
        receipts.reserve(scope, item)
    with pytest.raises(ValueError, match="No matching"):
        receipts.activate(scope, str(uuid4()))
    dest.write_bytes(b"?" + body[1:])
    with pytest.raises(ValueError, match="missing or changed"):
        receipts.activate(scope, op)
    _assert_reserved_but_not_payable(scope, item, op)
    assert dest.read_bytes() == b"?" + body[1:]


def test_existing_same_period_copy_does_not_charge_again(candidate):
    scope, item, dest, body = candidate
    op = receipts.reserve(scope, item)
    assert dump.reconcile_interrupted_work() == 1
    second_path = dest.with_name("b4b4b4b4_existing.csv")
    second_path.write_bytes(body)
    with get_session() as session:
        existing = session.get(StoredFile, item)
        session.add(StoredFile(
            job_id=existing.job_id, period_id=existing.period_id, original_name="existing.csv",
            size=len(body), storage_key=f"{scope.client_id}/{scope.period_id}/{second_path.name}",
            content_sha256=existing.pending_copy_sha256,
        ))
        session.commit()
    with pytest.raises(ValueError, match="catalog copy"):
        receipts.activate(scope, op)
    assert second_path.read_bytes() == dest.read_bytes() == body
    _assert_reserved_but_not_payable(scope, item, op)


def test_concurrent_reservation_and_activation_return_one_id(candidate):
    from concurrent.futures import ThreadPoolExecutor

    scope, item, dest, body = candidate
    with ThreadPoolExecutor(max_workers=2) as workers:
        ids = [future.result(timeout=10) for future in (
            workers.submit(receipts.reserve, scope, item),
            workers.submit(receipts.reserve, scope, item),
        )]
    assert ids[0] == ids[1]
    assert dump.reconcile_interrupted_work() == 1
    with ThreadPoolExecutor(max_workers=2) as workers:
        activated = [future.result(timeout=10) for future in (
            workers.submit(receipts.activate, scope, ids[0]),
            workers.submit(receipts.activate, scope, ids[0]),
        )]
    assert activated == ids
    assert receipts.pending(scope) == [ids[0]]
    assert not receipts.acknowledge(replace(scope, organization_id=str(uuid4())), ids[0])
    assert receipts.pending(scope) == [ids[0]]
    assert dest.read_bytes() == body
    with get_session() as session:
        assert session.query(IntakeReceipt).count() == 1


def test_v9_database_migrates_without_backfilling_usage(candidate):
    from contextlib import closing
    import sqlite3

    from apps.engine.library import get_db_path

    scope, item, dest, body = candidate
    path = get_db_path()
    reset_engine()
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("DROP TABLE intake_receipts")
        connection.execute("UPDATE schema_version SET version = 9")
        connection.commit()
    assert receipts.pending(scope) == []
    # The upgrade runs from v9 to whatever this build writes, so the backup is
    # named for that target rather than a fixed version.
    from apps.engine.migrations import LATEST_SCHEMA_VERSION

    assert path.with_name(f"app.db.v9-to-v{LATEST_SCHEMA_VERSION}.backup").is_file()
    with get_session() as session:
        assert session.query(IntakeReceipt).count() == 0
        row = session.get(StoredFile, item)
        assert row.storage_key == "" and row.pending_copy_key
    assert dest.read_bytes() == body
