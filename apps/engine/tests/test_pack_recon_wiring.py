"""The monthly pack block must prefer the latest worked Recon Centre run."""

from __future__ import annotations

from pathlib import Path

import pytest

from apps.engine import recon_service
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.dump import ingest_paths, start_job
from apps.engine.firm import save_firm
from apps.engine.periods import create_period
from apps.engine.pipeline import get_period_pack
from make_test_dump import pdf_with_text


@pytest.fixture
def isolated_library(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    reset_engine()
    try:
        save_firm("Wiring firm")
        yield tmp_path
    finally:
        reset_engine()


def _build_simple_pack(tmp_path: Path) -> tuple[int, dict]:
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    statement = inbox / "HDFC_Statement.pdf"
    statement.write_bytes(
        pdf_with_text(
            [
                "HDFC Bank Account Statement",
                "Account Number 50100123456789",
                "Opening Balance 500000.00",
                "01/07/2026 NEFT Withdrawal PROFESSIONAL FEES DR SHARMA 75000.00 425000.00",
                "Closing Balance 425000.00",
            ]
        )
    )
    client = create_client("Wiring Co")
    period = create_period(client["id"], "Jul 2026")
    job = start_job(period["id"])
    ingest_paths(job["id"], [str(statement)])
    pack = get_period_pack(period["id"])
    assert pack is not None
    return period["id"], pack


def test_period_pack_uses_latest_recon_centre_run(monkeypatch, isolated_library):
    period_id, baseline = _build_simple_pack(isolated_library)
    assert "recon" not in baseline

    latest = {
        "run_id": 99,
        "workflow_id": "gst_2b_invoices",
        "rows": [],
        "counts": {"matched": 2, "portal_only": 0, "books_only": 0},
        "decisions": {"counts": {"accepted": 1, "undecided": 0}},
    }
    monkeypatch.setattr(recon_service, "latest_pack_recon", lambda pid: latest if pid == period_id else None)

    payload = get_period_pack(period_id)
    assert payload is not None
    assert payload["recon"] == latest


def test_period_pack_keeps_legacy_recon_without_centre_run(monkeypatch, isolated_library):
    period_id, baseline = _build_simple_pack(isolated_library)
    monkeypatch.setattr(recon_service, "latest_pack_recon", lambda pid: None)

    payload = get_period_pack(period_id)
    assert payload is not None
    assert payload.get("recon") == baseline.get("recon")
