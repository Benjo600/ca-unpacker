"""Verify archive/batch billing independently of exported row counts."""

import pytest

from apps.engine import auth, dump
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period
from apps.engine.settings import set_output_root


def test_mixed_import_does_not_charge_unreadable_or_unknown(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(dump, "assert_can_ingest", lambda _: None)
    charges = []
    monkeypatch.setattr(dump, "record_ingested", charges.append)
    reset_engine()
    try:
        set_output_root(str(tmp_path / "exports"))
        save_firm("Synthetic usage")
        cid = create_client("Synthetic client")["id"]
        pid = create_period(cid, "Jul 2026")["id"]
        inbox = tmp_path / "batch"
        inbox.mkdir()
        (inbox / "broken.pdf").write_bytes(b"Not a readable PDF")
        (inbox / "notes.txt").write_text("Not a supported statement")
        header = "Date,Description,Debit,Credit,Balance\n"
        valid = header + "2026-07-10,Deposit,,500.00,1500.00\n2026-07-11,Fee,50.00,,1450.00\n"
        bad = header + "2026-07-10,Deposit,,500.00,1500.00\n2026-07-11,Fee,50.00,,9900.00\n"
        (inbox / "valid.csv").write_text(valid)
        (inbox / "balance-review.csv").write_text(bad)
        (inbox / "duplicate.csv").write_text(valid)

        def run():
            jid = dump.start_job(pid)["id"]
            return dump.ingest_paths(jid, [str(inbox)])

        run()
        assert charges == [2]
        outputs = {row["original_name"]: row for row in dump.list_period_files(pid)}
        assert "broken.pdf" in outputs and "notes.txt" in outputs
        assert outputs["balance-review.csv"]["parse_outcome"] == "needs_review"
        run()
        assert charges == [2]
    finally:
        reset_engine()


def test_unknown_only_batch_at_cap_keeps_conservative_admission(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(auth, "get_session", lambda: None)
    charges = []
    monkeypatch.setattr(dump, "record_ingested", charges.append)

    def at_cap(count):
        assert count == 1
        raise ValueError("Synthetic allowance exhausted")

    monkeypatch.setattr(dump, "assert_can_ingest", at_cap)
    reset_engine()
    try:
        cid = create_client("Cap case")["id"]
        pid = create_period(cid, "Jul 2026")["id"]
        path = tmp_path / "notes.txt"
        path.write_text("Unrecognized input")
        jid = dump.start_job(pid)["id"]
        with pytest.raises(ValueError, match="Synthetic allowance exhausted"):
            dump.ingest_paths(jid, [str(path)])
        assert charges == []
        assert not dump.list_period_files(pid)
    finally:
        reset_engine()


@pytest.mark.parametrize("before_classification", [False, True])
def test_cancel_with_retained_broken_pdf_has_explicit_boundary(
    tmp_path, monkeypatch, before_classification
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(dump, "assert_can_ingest", lambda _: None)
    charges = []
    monkeypatch.setattr(dump, "record_ingested", charges.append)
    reset_engine()
    try:
        cid = create_client("Cancel case")["id"]
        pid = create_period(cid, "Jul 2026")["id"]
        path = tmp_path / "broken.pdf"
        path.write_bytes(b"Not a readable PDF")
        jid = dump.start_job(pid)["id"]

        def interrupt(*_):
            dump.cancel_job(jid)
            if before_classification:
                raise dump.ParseCancelled()
            raise dump.JobCancelled()

        if before_classification:
            monkeypatch.setattr(dump, "classify_path", interrupt)
        else:
            monkeypatch.setattr(dump, "parse_period_banks", interrupt)
        with pytest.raises(dump.JobCancelled):
            dump.ingest_paths(jid, [str(path)])
        assert dump.get_job(jid)["status"] == "cancelled"
        assert dump.list_period_files(pid)[0]["storage_key"]
        # Unknown-at-cancellation retains the established copied-file rule.
        # It is not safe to reverse a prior monthly receipt on a later run.
        assert charges == ([1] if before_classification else [])
    finally:
        reset_engine()
