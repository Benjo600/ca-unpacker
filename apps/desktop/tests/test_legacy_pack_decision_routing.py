"""Monthly-pack Accept/Reject/Note/Undo must drive the latest Recon Centre run.

The pack's monthly reconciliation section renders rows from the latest
completed Recon Centre run, but its buttons still call the legacy bridge call
``set_recon_decision``.  On a Recon-Centre-backed pack that call must apply the
decision to the run (rows, audit, exports) and return the same fresh pack block
that a reload shows; periods with no completed run keep the legacy store.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from openpyxl import load_workbook

from apps.desktop import app, workspace_access
from apps.engine import auth, decisions, dump
from apps.engine.clients import create_client
from apps.engine.db import get_session, reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period

GSTR_JSON = {
    "gstin": "29AABCR9603R1ZM",
    "rtnprd": "082026",
    "data": {
        "docdata": {
            "b2b": [
                {
                    "ctin": "27AAPFU0939F1ZV",
                    "trdnm": "Acme Traders",
                    "inv": [
                        {"inum": "ACME/26-27/0142", "dt": "12-07-2026", "val": 11800, "txval": 10000, "camt": 900, "samt": 900},
                        {"inum": "RATE/001", "dt": "15-07-2026", "val": 1180, "txval": 1000, "camt": 90, "samt": 90},
                        {"inum": "ONLY2B/001", "dt": "20-07-2026", "val": 590, "txval": 500, "igst": 90},
                    ],
                },
                {
                    "ctin": "29AABCU9603R1ZX",
                    "trdnm": "Lakshmi Printers",
                    "inv": [
                        {"inum": "DIFF/001", "dt": "22-07-2026", "val": 2360, "txval": 2000, "iamt": 360},
                    ],
                },
            ]
        }
    },
}

TALLY_XML = """<?xml version="1.0"?>
<ENVELOPE>
 <HEADER><TALLYREQUEST>Export Data</TALLYREQUEST></HEADER>
 <BODY>
  <TALLYMESSAGE>
   <VOUCHER VCHTYPE="Purchase">
    <DATE>20260712</DATE>
    <VOUCHERNUMBER>ACME/26-27/0142</VOUCHERNUMBER>
    <PARTYLEDGERNAME>Acme Traders</PARTYLEDGERNAME>
    <PARTYGSTIN>27AAPFU0939F1ZV</PARTYGSTIN>
    <AMOUNT>-11800.00</AMOUNT>
    <TAXABLEVALUE>10000.00</TAXABLEVALUE>
   </VOUCHER>
   <VOUCHER VCHTYPE="Purchase">
    <DATE>20260715</DATE>
    <VOUCHERNUMBER>RATE/001</VOUCHERNUMBER>
    <PARTYLEDGERNAME>Acme Traders</PARTYLEDGERNAME>
    <PARTYGSTIN>27AAPFU0939F1ZV</PARTYGSTIN>
    <AMOUNT>-1181.00</AMOUNT>
    <TAXABLEVALUE>1000.00</TAXABLEVALUE>
   </VOUCHER>
   <VOUCHER VCHTYPE="Purchase">
    <DATE>20260722</DATE>
    <VOUCHERNUMBER>DIFF/001</VOUCHERNUMBER>
    <PARTYLEDGERNAME>Lakshmi Printers</PARTYLEDGERNAME>
    <PARTYGSTIN>29AABCU9603R1ZX</PARTYGSTIN>
    <AMOUNT>-2400.00</AMOUNT>
    <TAXABLEVALUE>2000.00</TAXABLEVALUE>
   </VOUCHER>
   <VOUCHER VCHTYPE="Purchase">
    <DATE>20260725</DATE>
    <VOUCHERNUMBER>ONLYBOOKS/9</VOUCHERNUMBER>
    <PARTYLEDGERNAME>Mehta Supplies</PARTYLEDGERNAME>
    <PARTYGSTIN>27AABCM1234A1Z2</PARTYGSTIN>
    <AMOUNT>-3540.00</AMOUNT>
    <TAXABLEVALUE>3000.00</TAXABLEVALUE>
   </VOUCHER>
  </TALLYMESSAGE>
 </BODY>
</ENVELOPE>
"""


@pytest.fixture
def library(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(workspace_access, "_require_cloud_auth", lambda: False)
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(app.updates, "assert_update_allows_ingest", lambda: None)
    monkeypatch.setattr(app, "assert_can_ingest", lambda _: None)
    monkeypatch.setattr(dump, "assert_can_ingest", lambda _: None)
    monkeypatch.setattr(app, "_run_job_thread", lambda _, run: run())
    monkeypatch.setattr(app, "_open_path", lambda _path: None)
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def _build_pack(tmp_path: Path):
    save_firm("Legacy routing firm")
    client = create_client("Wiring Verify Co", "29AABCR9603R1ZM")
    period = create_period(client["id"], "Aug 2026")
    inbox = tmp_path / "fixture"
    inbox.mkdir()
    gstr = inbox / "GSTR-2B_Aug.json"
    gstr.write_text(json.dumps(GSTR_JSON), encoding="utf-8")
    tally = inbox / "Tally_Aug.xml"
    tally.write_text(TALLY_XML, encoding="utf-8")
    api = app.DesktopApi()
    api._grant_paths([str(gstr), str(tally)])
    started = api.start_dump(period["id"], [str(gstr), str(tally)])
    assert started["ok"], started
    job = api.get_job(started["job_id"])
    assert job["ok"] and job["job"]["status"] in {"done", "done_with_warnings"}, job
    desk = api.get_period_desk(period["id"])
    assert desk["ok"] and desk["pack"] and desk["pack"].get("exists"), desk
    return api, period["id"], client["id"]


def _start_run(api, period_id: int, workflow: str = "gst_2b_purchase_register") -> int:
    started = api.start_recon_run(period_id, workflow)
    assert started["ok"], started
    run_id = started["id"]
    for _ in range(400):
        detail = api.get_recon_run(run_id)
        status = detail.get("status") or (detail.get("run") or {}).get("status")
        if status in {"completed", "failed", "cancelled"}:
            assert status == "completed", detail
            return run_id
        time.sleep(0.05)
    raise AssertionError("reconciliation run did not finish")


def _recon(api, period_id: int) -> tuple[dict, dict]:
    desk = api.get_period_desk(period_id)
    assert desk["ok"] and desk["pack"], desk
    recon = desk["pack"].get("recon")
    assert isinstance(recon, dict), desk
    return desk["pack"], recon


def _diff_row(recon: dict) -> dict:
    return next(
        row
        for row in recon["rows"]
        if row.get("invoice_2b") == "DIFF/001" and row.get("invoice_books") == "DIFF/001"
    )


def _workbook_text(path: str) -> str:
    book = load_workbook(path, data_only=True)
    try:
        return "\n".join(
            " ".join(str(cell) for cell in row if cell is not None)
            for sheet in book.worksheets
            for row in sheet.iter_rows(values_only=True)
        )
    finally:
        book.close()


def _match_id_for_diff(api, run_id: int) -> int:
    rows = api.get_recon_run_rows(run_id, {"page_size": 100})["rows"]
    return next(
        row["id"]
        for row in rows
        if any(record.get("reference") == "DIFF/001" for record in row.get("left", []))
        and any(record.get("reference") == "DIFF/001" for record in row.get("right", []))
    )


def test_legacy_accept_on_recon_backed_pack_persists_updates_run_and_exports(library):
    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    target = _diff_row(before)
    row_key = target["row_key"]
    diff_match_id = _match_id_for_diff(api, run_id)

    saved = api.set_recon_decision(
        period_id, row_key, "accepted", "rate_difference", "Accepted from the monthly pack"
    )
    assert saved["ok"] is True, saved
    fresh_pack, fresh_recon = _recon(api, period_id)
    assert saved["pack"]["recon"] == fresh_recon
    row = _diff_row(fresh_recon)
    assert row["decision"] == "accepted"
    assert "Accepted from the monthly pack" in row["decision_reason"]
    assert row["decision_by"]

    detail = api.get_recon_match(diff_match_id)
    assert detail["ok"] and detail["match"]["status"] == "accepted"
    assert detail["match"]["decision_reason"]
    audit = api.get_recon_audit(run_id)
    assert any(event["action"] == "match_accepted" for event in audit["events"])

    # A fresh engine/session still reads the same decision.
    reset_engine()
    reopened = app.DesktopApi()
    _reopened_pack, reopened_recon = _recon(reopened, period_id)
    assert _diff_row(reopened_recon)["decision"] == "accepted"

    exported = reopened.export_recon_exceptions(period_id)
    assert exported["ok"] is True, exported
    text = _workbook_text(exported["path"])
    assert "DIFF/001" in text
    assert "Accepted" in text
    assert "Accepted from the monthly pack" in text
    summary = reopened.export_recon_audit_summary(period_id)
    assert summary["ok"] is True, summary
    assert "DIFF/001" in _workbook_text(summary["path"])


def test_legacy_reject_on_recon_backed_pack_rejects_match_and_releases_rows(library):
    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _diff_row(before)["row_key"]
    diff_match_id = _match_id_for_diff(api, run_id)

    saved = api.set_recon_decision(
        period_id, row_key, "rejected", "other", "Rejected from the monthly pack"
    )
    assert saved["ok"] is True, saved
    _fresh_pack, fresh_recon = _recon(api, period_id)
    assert saved["pack"]["recon"] == fresh_recon
    assert fresh_recon["counts"]["amount_mismatch"] == 0
    assert any(
        row.get("status") in {"portal_only", "books_only"}
        and (row.get("invoice_2b") == "DIFF/001" or row.get("invoice_books") == "DIFF/001")
        for row in fresh_recon["rows"]
    )

    detail = api.get_recon_match(diff_match_id)
    assert detail["ok"] and detail["match"]["status"] == "rejected"
    audit = api.get_recon_audit(run_id)
    assert any(event["action"] == "match_rejected" for event in audit["events"])
    exported = api.export_recon_exceptions(period_id)
    assert exported["ok"] is True, exported
    assert "DIFF/001" in _workbook_text(exported["path"])


def test_legacy_note_and_clear_on_recon_backed_pack_stay_consistent(library):
    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _diff_row(before)["row_key"]
    diff_match_id = _match_id_for_diff(api, run_id)

    noted = api.set_recon_decision(
        period_id, row_key, "noted", "supplier_not_filed", "Chase supplier note"
    )
    assert noted["ok"] is True, noted
    _pack_after_note, after_note = _recon(api, period_id)
    assert noted["pack"]["recon"] == after_note
    audit = api.get_recon_audit(run_id)
    assert any(
        event["action"] == "note_added" and "Chase supplier note" in str(event.get("reason") or "")
        for event in audit["events"]
    )

    accepted = api.set_recon_decision(period_id, row_key, "accepted", "other", "Accept then clear")
    assert accepted["ok"] is True, accepted
    assert _diff_row(_recon(api, period_id)[1])["decision"] == "accepted"

    cleared = api.clear_recon_decision(period_id, row_key)
    assert cleared["ok"] is True, cleared
    _pack_after_clear, after_clear = _recon(api, period_id)
    assert cleared["pack"]["recon"] == after_clear
    assert _diff_row(after_clear)["decision"] == ""
    detail = api.get_recon_match(diff_match_id)
    assert detail["ok"] and detail["match"]["status"] == "proposed"
    assert any(
        event["action"] == "exception_updated" and "reopened" == event.get("new_status")
        for event in api.get_recon_audit(run_id)["events"]
    )


def _row_by_ref(recon: dict, reference: str) -> dict:
    return next(
        row
        for row in recon["rows"]
        if reference in (row.get("invoice_2b"), row.get("invoice_books"))
    )


def _match_id_for_ref(api, run_id: int, reference: str) -> int:
    rows = api.get_recon_run_rows(run_id, {"page_size": 100})["rows"]
    return next(
        row["id"]
        for row in rows
        if any(
            record.get("reference") == reference
            for record in [*row.get("left", []), *row.get("right", [])]
        )
    )


def test_one_sided_reject_after_accept_shows_rejected_after_reload(library):
    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _row_by_ref(before, "ONLY2B/001")["row_key"]
    match_id = _match_id_for_ref(api, run_id, "ONLY2B/001")

    accepted = api.set_recon_decision(period_id, row_key, "accepted", "other", "Accepted one side")
    assert accepted["ok"] is True, accepted
    _pack1, recon1 = _recon(api, period_id)
    assert accepted["pack"]["recon"] == recon1
    assert _row_by_ref(recon1, "ONLY2B/001")["decision"] == "accepted"

    rejected = api.set_recon_decision(
        period_id, row_key, "rejected", "other", "Rejected after accept"
    )
    assert rejected["ok"] is True, rejected
    _pack2, recon2 = _recon(api, period_id)
    assert rejected["pack"]["recon"] == recon2
    row = _row_by_ref(recon2, "ONLY2B/001")
    assert row["decision"] == "rejected"
    assert row["decision_label"] == "Rejected"
    assert row["decision_reason"] == "Something else Rejected after accept"
    detail = api.get_recon_match(match_id)
    assert detail["ok"] and detail["match"]["status"] == "unmatched"
    audit = api.get_recon_audit(run_id)
    assert any(event["action"] == "pack_decision_rejected" for event in audit["events"])

    reset_engine()
    reopened = app.DesktopApi()
    _pack3, reopened_recon = _recon(reopened, period_id)
    row = _row_by_ref(reopened_recon, "ONLY2B/001")
    assert row["decision"] == "rejected"
    assert row["decision_reason"] == "Something else Rejected after accept"
    exported = reopened.export_recon_exceptions(period_id)
    assert exported["ok"] is True, exported
    text = _workbook_text(exported["path"])
    assert "ONLY2B/001" in text
    assert "Rejected" in text
    assert "Rejected after accept" in text


def test_one_sided_open_reject_then_clear_drops_rejection(library):
    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _row_by_ref(before, "ONLYBOOKS/9")["row_key"]

    rejected = api.set_recon_decision(
        period_id, row_key, "rejected", "supplier_not_filed", "Supplier has not filed yet"
    )
    assert rejected["ok"] is True, rejected
    _pack1, recon1 = _recon(api, period_id)
    assert rejected["pack"]["recon"] == recon1
    row = _row_by_ref(recon1, "ONLYBOOKS/9")
    assert row["decision"] == "rejected"
    assert "Supplier has not filed yet" in row["decision_reason"]

    cleared = api.clear_recon_decision(period_id, row_key)
    assert cleared["ok"] is True, cleared
    _pack2, recon2 = _recon(api, period_id)
    assert cleared["pack"]["recon"] == recon2
    row = _row_by_ref(recon2, "ONLYBOOKS/9")
    assert row["decision"] == ""
    assert row["decision_label"] == "Not decided"
    assert row["decision_reason"] == ""
    audit = api.get_recon_audit(run_id)
    assert any(event["action"] == "pack_decision_cleared" for event in audit["events"])


def test_one_sided_note_then_clear_returns_undecided_and_drops_note(library):
    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _row_by_ref(before, "ONLY2B/001")["row_key"]
    note = "Chase portal-only supplier"

    noted = api.set_recon_decision(period_id, row_key, "noted", "supplier_not_filed", note)
    assert noted["ok"] is True, noted
    _pack1, recon1 = _recon(api, period_id)
    assert noted["pack"]["recon"] == recon1
    row = _row_by_ref(recon1, "ONLY2B/001")
    assert row["decision"] == "noted"
    assert note in row["decision_reason"]

    cleared = api.clear_recon_decision(period_id, row_key)
    assert cleared["ok"] is True, cleared
    _pack2, recon2 = _recon(api, period_id)
    assert cleared["pack"]["recon"] == recon2
    row = _row_by_ref(recon2, "ONLY2B/001")
    assert row["decision"] == ""
    assert row["decision_reason"] == ""
    audit = api.get_recon_audit(run_id)
    assert any(event["action"] == "pack_decision_cleared" for event in audit["events"])
    exported = api.export_recon_exceptions(period_id)
    assert exported["ok"] is True, exported
    text = _workbook_text(exported["path"])
    assert "Noted" not in text
    assert note not in text
    summary = api.export_recon_audit_summary(period_id)
    assert summary["ok"] is True, summary
    summary_text = _workbook_text(summary["path"])
    assert "Rows noted" in summary_text
    assert note not in summary_text


def test_one_sided_accept_with_no_exceptions_uses_marker_then_clears(library):
    from apps.engine.db import ReconException

    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _row_by_ref(before, "ONLYBOOKS/9")["row_key"]
    match_id = _match_id_for_ref(api, run_id, "ONLYBOOKS/9")

    session = get_session()
    try:
        session.query(ReconException).filter(
            ReconException.match_id == match_id
        ).delete(synchronize_session=False)
        session.commit()
    finally:
        session.close()
    _pack_no_exc, recon_no_exc = _recon(api, period_id)
    assert _row_by_ref(recon_no_exc, "ONLYBOOKS/9")["decision"] == ""

    accepted = api.set_recon_decision(
        period_id, row_key, "accepted", "other", "Accepted without exception"
    )
    assert accepted["ok"] is True, accepted
    _pack1, recon1 = _recon(api, period_id)
    assert accepted["pack"]["recon"] == recon1
    row = _row_by_ref(recon1, "ONLYBOOKS/9")
    assert row["decision"] == "accepted"
    assert row["decision_reason"] == "Something else Accepted without exception"

    cleared = api.clear_recon_decision(period_id, row_key)
    assert cleared["ok"] is True, cleared
    _pack2, recon2 = _recon(api, period_id)
    assert cleared["pack"]["recon"] == recon2
    row = _row_by_ref(recon2, "ONLYBOOKS/9")
    assert row["decision"] == ""
    assert row["decision_reason"] == ""
    audit = api.get_recon_audit(run_id)
    actions = [event["action"] for event in audit["events"]]
    assert "pack_decision_accepted" in actions
    assert "pack_decision_cleared" in actions

    rejected = api.set_recon_decision(
        period_id, row_key, "rejected", "other", "Rejected without exception"
    )
    assert rejected["ok"] is True, rejected
    _pack3, recon3 = _recon(api, period_id)
    assert rejected["pack"]["recon"] == recon3
    row = _row_by_ref(recon3, "ONLYBOOKS/9")
    assert row["decision"] == "rejected"
    assert row["decision_reason"] == "Something else Rejected without exception"
    cleared_again = api.clear_recon_decision(period_id, row_key)
    assert cleared_again["ok"] is True, cleared_again
    _pack4, recon4 = _recon(api, period_id)
    assert cleared_again["pack"]["recon"] == recon4
    assert _row_by_ref(recon4, "ONLYBOOKS/9")["decision"] == ""


def test_one_sided_accept_with_exception_then_clear_returns_undecided(library):
    api, period_id, _client_id = _build_pack(library)
    _run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _row_by_ref(before, "ONLY2B/001")["row_key"]

    accepted = api.set_recon_decision(period_id, row_key, "accepted", "other", "Accept exception")
    assert accepted["ok"] is True, accepted
    _pack1, recon1 = _recon(api, period_id)
    assert _row_by_ref(recon1, "ONLY2B/001")["decision"] == "accepted"
    cleared = api.clear_recon_decision(period_id, row_key)
    assert cleared["ok"] is True, cleared
    _pack2, recon2 = _recon(api, period_id)
    assert cleared["pack"]["recon"] == recon2
    row = _row_by_ref(recon2, "ONLY2B/001")
    assert row["decision"] == ""
    assert row["decision_reason"] == ""


def test_matched_row_note_then_clear_returns_undecided(library):
    api, period_id, _client_id = _build_pack(library)
    _run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    matched = next(
        row
        for row in before["rows"]
        if row["status"] == "matched"
        and row.get("invoice_2b") == "ACME/26-27/0142"
        and row.get("invoice_books") == "ACME/26-27/0142"
    )
    row_key = matched["row_key"]
    noted = api.set_recon_decision(period_id, row_key, "noted", "other", "Matched note")
    assert noted["ok"] is True, noted
    _pack1, recon1 = _recon(api, period_id)
    assert noted["pack"]["recon"] == recon1
    assert _row_by_ref(recon1, "ACME/26-27/0142")["decision"] == "noted"

    cleared = api.clear_recon_decision(period_id, row_key)
    assert cleared["ok"] is True, cleared
    _pack2, recon2 = _recon(api, period_id)
    assert cleared["pack"]["recon"] == recon2
    row = _row_by_ref(recon2, "ACME/26-27/0142")
    assert row["decision"] == ""
    assert row["decision_reason"] == ""


def test_legacy_decision_refuses_stale_row_key_on_recon_backed_pack(library):
    api, period_id, _client_id = _build_pack(library)
    run_id = _start_run(api, period_id)
    _pack, before = _recon(api, period_id)
    row_key = _diff_row(before)["row_key"]

    stale = api.set_recon_decision(period_id, "not-a-real-row-key", "accepted")
    assert stale["ok"] is False and stale["error"]
    assert _recon(api, period_id)[1]["decisions"]["counts"]["accepted"] == 0
    unknown = api.set_recon_decision(period_id, row_key, "maybe")
    assert unknown["ok"] is False and unknown["error"]
    bad_period = api.set_recon_decision(float("inf"), row_key, "accepted")
    assert bad_period["ok"] is False and bad_period["error"]
    clear_stale = api.clear_recon_decision("not-a-period", row_key)
    assert clear_stale["ok"] is False and clear_stale["error"]
    # The real row still exists and can be decided.
    after = api.set_recon_decision(period_id, row_key, "accepted")
    assert after["ok"] is True, after
    assert any(event["action"] == "match_accepted" for event in api.get_recon_audit(run_id)["events"])


def test_legacy_pack_without_recon_centre_run_uses_legacy_store(library):
    api, period_id, _client_id = _build_pack(library)
    _pack, recon = _recon(api, period_id)
    row = _diff_row(recon)
    row_key = row["row_key"]
    assert "run_id" not in recon

    saved = api.set_recon_decision(
        period_id, row_key, "accepted", "rate_difference", "Legacy only note"
    )
    assert saved["ok"] is True, saved
    assert saved["decision"]["decision"] == "accepted"
    assert saved["decision"]["reason_label"] == "Rate difference"
    immediate = {item["row_key"]: item for item in saved["pack"]["recon"]["rows"]}
    assert immediate[row_key]["decision"] == "accepted"
    session = get_session()
    try:
        stored = decisions.load(session, period_id)
    finally:
        session.close()
    assert stored[row_key]["decision"] == "accepted"

    cleared = api.clear_recon_decision(period_id, row_key)
    assert cleared["ok"] is True, cleared
    assert cleared["decision"]["decision"] == ""
