"""Force exit at the exact library-publish boundaries using synthetic input."""
from __future__ import annotations

import hashlib
import subprocess
import sys

import pytest

from apps.engine import auth, dump
from apps.engine.clients import create_client
from apps.engine.db import StoredFile, get_session, reset_engine
from apps.engine.library import resolve_storage_key
from apps.engine.periods import create_period

_CHILD = """
import os
from pathlib import Path
import sys
from apps.engine import auth, dump

auth.get_session = lambda: None
dump.assert_can_ingest = lambda _: None
dump.record_ingested = lambda _: os._exit(88)
dump.classify_path = lambda _: os._exit(89)
replace = Path.replace
if sys.argv[3] == "during":
    def crash_during_copy(source, target):
        Path(target).write_bytes(Path(source).read_bytes()[:4])
        os._exit(42)
    dump.shutil.copy2 = crash_during_copy
def crash_at_publish(path, target):
    if path.name.endswith(".incoming"):
        if sys.argv[3] == "after":
            replace(path, target)
        os._exit(42)
    return replace(path, target)
Path.replace = crash_at_publish
dump.ingest_paths(int(sys.argv[1]), [sys.argv[2], *sys.argv[4:]])
"""


@pytest.fixture
def isolated_intake(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(dump, "assert_can_ingest", lambda _: None)
    usage_charges = []
    monkeypatch.setattr(dump, "record_ingested", usage_charges.append)
    reset_engine()
    source = tmp_path / "ledger.csv"
    source.write_bytes(b"Date,Description,Amount\n2026-07-04,Synthetic check,14\n")
    try:
        client = create_client("Synthetic CA")["id"]
        period = create_period(client, "Jul 2026")["id"]
        yield source, client, period, usage_charges
    finally:
        reset_engine()


@pytest.mark.parametrize("cut", ["before", "after"])
def test_verified_bytes_are_identifiable_both_sides_of_publish(isolated_intake, cut):
    source, client, period, charges = isolated_intake
    job_id = dump.start_job(period)["id"]
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    untouched = source.with_name("unstarted.csv")
    untouched.write_bytes(b"Date,Description,Amount\n2026-07-04,Untouched,20\n")
    reset_engine()

    child = subprocess.run(
        [sys.executable, "-c", _CHILD, str(job_id), str(source), cut, str(untouched)],
        timeout=30,
    )
    assert child.returncode == 42
    source.unlink()  # the originals may have come from an expired archive or moved inbox
    assert dump.verified_interrupted_copy_candidates(job_id) == []
    assert dump.reconcile_interrupted_work() == 1
    state = dump.get_job(job_id)
    by_name = {row["original_name"]: row for row in state["files"]}
    assert state["status"] == "failed"
    assert by_name[source.name]["parse_outcome"] == "failed"
    assert by_name[source.name]["parse_reason_code"] == "interrupted_intake"
    assert "Check for a local copy" in by_name[source.name]["classify_reason"]
    assert by_name[untouched.name]["parse_outcome"] == "failed"
    assert by_name[untouched.name]["parse_reason_code"] == "interrupted_intake"
    assert "Re-add the original" in by_name[untouched.name]["classify_reason"]

    candidate, = dump.verified_interrupted_copy_candidates(job_id)
    path = resolve_storage_key(candidate.artifact_key)
    assert candidate.artifact_key.split("/")[:2] == [str(client), str(period)]
    assert path.name.endswith(".incoming") == (cut == "before")
    assert candidate.sha256 == hashlib.sha256(path.read_bytes()).hexdigest() == expected
    assert dump.verified_interrupted_copy_candidates(job_id) == [candidate]
    assert dump.reconcile_interrupted_work() == 0

    # Rebuilding the period must not replace the next steps with a generic
    # copy error or treat the candidate as a registered document.
    dump.parse_period_banks(period)
    reparsed = {row["original_name"]: row for row in dump.list_period_files(period)}
    for name in (source.name, untouched.name):
        for field in ("parse_outcome", "parse_reason_code", "classify_reason"):
            assert reparsed[name][field] == by_name[name][field]
    assert dump.verified_interrupted_copy_candidates(job_id) == [candidate]
    assert charges == []

    with get_session() as session:
        row = session.get(StoredFile, candidate.file_id)
        assert not row.storage_key and row.content_sha256 is None
    # A same-size mutation is not accepted as the original.
    payload = path.read_bytes()
    path.write_bytes(b"?" + payload[1:])
    assert dump.verified_interrupted_copy_candidates(job_id) == []


def test_partial_copy_is_not_certified_as_recoverable(isolated_intake):
    source, _client, period, charges = isolated_intake
    job_id = dump.start_job(period)["id"]
    reset_engine()
    child = subprocess.run(
        [sys.executable, "-c", _CHILD, str(job_id), str(source), "during"], timeout=30
    )
    assert child.returncode == 42
    assert dump.reconcile_interrupted_work() == 1
    assert dump.verified_interrupted_copy_candidates(job_id) == []
    assert charges == []


def test_normal_import_clears_pending_state_and_charges_once(isolated_intake, monkeypatch):
    source, _client, period, charges = isolated_intake
    from apps.engine.classifier import Classification

    monkeypatch.setattr(dump, "parse_period_banks", lambda *_: None)
    # A recognised bank statement represents a normal chargeable import.
    # Classified unsupported/unknown files are not debited (see
    # test_unsupported_input_allowance.py).
    monkeypatch.setattr(dump, "classify_path", lambda _: Classification("bank", 0.9, "bank statement"))
    original = dump.start_job(period)["id"]
    dump.ingest_paths(original, [str(source)])
    duplicate = dump.start_job(period)["id"]
    dump.ingest_paths(duplicate, [str(source)])

    with get_session() as session:
        row = session.query(StoredFile).filter_by(period_id=period).one()
        assert row.pending_copy_key is None
        assert row.pending_copy_sha256 is None
        assert hashlib.sha256(resolve_storage_key(row.storage_key).read_bytes()).hexdigest() == row.content_sha256
    assert dump.verified_interrupted_copy_candidates(original) == []
    assert dump.verified_interrupted_copy_candidates(duplicate) == []
    assert charges == [1]
