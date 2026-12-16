"""Duplicate-only drops regenerate a pack only if its inputs are stale."""

import hashlib
from pathlib import Path

import pytest

from apps.engine import dump, pipeline
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period
from make_test_dump import pdf_with_text


@pytest.fixture
def published(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "user"))
    reset_engine()
    save_firm("Dummy firm")
    period_id = create_period(create_client("Duplicate test")["id"], "Jul 2026")["id"]
    first = tmp_path / "Statement.pdf"
    first.write_bytes(pdf_with_text([
        "HDFC Bank Statement", "Account Number 50100123456789", "IFSC HDFC0001234",
        "Opening Balance 1,000.00", "01/07/2026 UPI 100.00 1,100.00",
        "02/07/2026 NEFT 200.00 1,300.00", "Closing Balance 1,300.00",
    ]))
    _import(period_id, first)
    assert pipeline.get_period_pack(period_id)["row_count"] == 2
    try:
        yield period_id, first
    finally:
        reset_engine()


def _import(period_id, *files):
    return dump.ingest_paths(dump.start_job(period_id)["id"], list(map(str, files)))


def _bank_path(pack):
    return Path(next(item["path"] for item in pack["outputs"] if item["key"] == "bank"))


def test_repeated_duplicate_only_drop_skips_parse_and_preserves_export(published, monkeypatch):
    period_id, first = published
    before = pipeline.get_period_pack(period_id)
    bank = _bank_path(before)
    digest = hashlib.sha256(bank.read_bytes()).hexdigest()
    last_modified = bank.stat().st_mtime_ns
    duplicate = first.with_name("Renamed copy.pdf")
    duplicate.write_bytes(first.read_bytes())

    def unexpected(*_args):
        pytest.fail("a duplicate-only drop reparsed the period or recorded usage")

    monkeypatch.setattr(dump, "parse_period_banks", unexpected)
    monkeypatch.setattr(dump, "record_ingested", unexpected)
    for _ in range(2):
        report = _import(period_id, duplicate)
        assert report["status"] == "done"
        assert report["intake_duplicate_count"] == 1
        assert report["intake_accepted_count"] == 0
        assert report["skipped_duplicates"] == [{"name": duplicate.name, "of": first.name}]
        assert set(report["run_outcome_counts"].values()) == {0}
    after = pipeline.get_period_pack(period_id)
    assert (after["pack_generation"], after["pack_export_id"]) == (
        before["pack_generation"], before["pack_export_id"],
    )
    assert bank.stat().st_mtime_ns == last_modified
    assert hashlib.sha256(bank.read_bytes()).hexdigest() == digest
    assert "_duplicate_reuse_signature" not in after["evidence_review"]


@pytest.mark.parametrize("change", ["missing_pack_output", "changed_firm", "new_input", "pending_intake"])
def test_duplicate_does_not_skip_needed_work(published, monkeypatch, change):
    period_id, first = published
    before = pipeline.get_period_pack(period_id)
    to_import = [first]
    if change == "missing_pack_output":
        _bank_path(before).unlink()
    elif change == "changed_firm":
        save_firm("New firm name")
    elif change == "new_input":
        extra = first.with_name("Unclassified.txt")
        extra.write_text("Another source nobody has added yet", encoding="utf-8")
        to_import.append(extra)
    else:
        from apps.engine.db import StoredFile, get_session
        with get_session() as session:
            row = session.query(StoredFile).filter_by(period_id=period_id).one()
            row.processed_at = None
            session.commit()
    calls = []
    original = dump.parse_period_banks

    def reparse(*args):
        calls.append(args)
        return original(*args)

    monkeypatch.setattr(dump, "parse_period_banks", reparse)
    _import(period_id, *to_import)
    assert len(calls) == 1
    after = pipeline.get_period_pack(period_id)
    assert _bank_path(after).exists()
    assert after["pack_export_id"] != before["pack_export_id"]

