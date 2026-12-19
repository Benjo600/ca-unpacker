"""Bridge-level validation and lifecycle regressions.

Covers malformed ids, wrong-type inputs that used to crash or store broken
JSON, blank approval decisions, support consent/input checks, bounded settings
payloads, partial month tolerances, preserved GSTIN on rename, and deletion
residue cleanup.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from apps.desktop import app, workspace_access
from apps.engine import auth, settings
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.firm import get_firm, save_firm
from apps.engine.periods import create_period, effective_tolerances


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setattr(workspace_access, "_require_cloud_auth", lambda: False)
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(app.updates, "assert_update_allows_ingest", lambda: None)
    reset_engine()
    try:
        yield app.DesktopApi()
    finally:
        reset_engine()


def _strict_json(payload) -> None:
    json.dumps(payload, allow_nan=False)


def _workspace():
    save_firm("Validation firm")
    client = create_client("Validation client")
    period = create_period(client["id"], "Jul 2026")
    return client, period


def test_malformed_ids_return_plain_errors_and_valid_ids_still_work(api, tmp_path):
    client, period = _workspace()
    cid, pid = client["id"], period["id"]
    source = tmp_path / "statement.csv"
    source.write_text("Date,Description,Debit,Credit,Balance\n01/07/2026,Opening,,1000,1000\n", encoding="utf-8")
    api._grant_paths([str(source)])

    checks = [
        (api.get_client_desk, ("abc",)),
        (api.get_client_desk, (None,)),
        (api.get_period_desk, ("abc",)),
        (api.get_period_desk, (None,)),
        (api.delete_client_desk, (None,)),
        (api.delete_client_desk, ("abc",)),
        (api.delete_period_desk, (None,)),
        (api.delete_period_desk, ("abc",)),
        (api.create_period, (None, "Aug 2026")),
        (api.create_period, ("abc", "Aug 2026")),
        (api.list_pack_versions, ("abc",)),
        (api.list_pack_versions, (None,)),
        (api.start_dump, (None, [str(source)])),
        (api.start_dump, ("abc", [str(source)])),
        (api.cancel_job, ("not-an-id",)),
        (api.cancel_job, (None,)),
        (api.get_job, (None,)),
        (api.get_job, ("abc",)),
        (api.update_client_profile, ("abc", {})),
        (api.update_client_identity, (None, "Renamed")),
        (api.set_client_tolerances, (None, 1, 1)),
        (api.set_period_tolerances, ("abc", 1, 1)),
        (api.remove_period_file, (None,)),
        (api.remove_duplicate_files, (None,)),
        (api.reparse_period, (None,)),
        (api.open_bank_pack, (None,)),
        (api.open_pack_folder, (None,)),
        (api.restore_pack_version, (None, "snapshot")),
        (api.export_recon_run, (None,)),
        (api.export_recon_exceptions, (None,)),
        (api.export_recon_audit_summary, ("abc",)),
        (api.approve_bank_row, ("abc", "approved", "")),
        (api.get_recon_run, ("abc",)),
        (api.get_recon_run_rows, (None,)),
        (api.cancel_recon_run, ("abc",)),
        (api.get_recon_match, ("abc",)),
        (api.get_recon_exception, (None,)),
        (api.compare_recon_runs, ("abc", 1)),
        (api.rerun_reconciliation, (None,)),
        (api.get_recon_audit, ("abc",)),
        (api.recon_decide, ({"action": "accept", "match_id": "abc", "reason": "x"},)),
    ]
    for method, args in checks:
        result = method(*args)
        assert isinstance(result, dict), (method.__name__, args, result)
        assert result.get("ok") is False, (method.__name__, args, result)
        error = result.get("error")
        assert isinstance(error, str) and error.strip(), (method.__name__, args, result)
        assert "invalid literal for int" not in error.lower(), (method.__name__, error)
        assert "int() argument" not in error.lower(), (method.__name__, error)

    # Valid integer ids still work.
    assert api.get_client_desk(cid)["ok"] is True
    assert api.get_period_desk(pid)["ok"] is True
    assert api.list_pack_versions(pid)["ok"] is True
    created = api.create_period(cid, "Aug 2026")
    assert created["ok"] is True, created
    assert api.get_extracted_record(None)["ok"] is False


def test_firm_and_client_names_reject_non_strings_without_breaking_json(api):
    for bad in (b"BLOB Firm", 123, ["Firm"], {"name": "Firm"}):
        result = api.save_firm(bad)
        assert result["ok"] is False, (bad, result)
        assert result["error"]
    assert get_firm() is None

    for bad in (123, ["Client"], {"name": "Client"}, b"Client"):
        result = api.create_client(bad)
        assert result["ok"] is False, (bad, result)
        assert result["error"]

    created = api.create_client("Good Client")
    assert created["ok"] is True, created
    state = api.get_state()
    _strict_json(state)
    assert isinstance(get_firm()["name"], str)


def test_tolerances_reject_non_finite_and_wrong_types_and_partial_override_applies(api):
    client = create_client("Tolerance client")
    period = create_period(client["id"], "Aug 2026")
    cid, pid = client["id"], period["id"]
    api.set_client_tolerances(cid, 4, 50)
    assert effective_tolerances(pid) == (4, 50.0)

    bad_client_cases = (
        (5, float("nan")),
        (5, float("inf")),
        (5, float("-inf")),
        (True, 50),
        (5, True),
        (1.9, 50),
        (5, "NaN"),
        ("NaN", 50),
        (float("nan"), 1),
        (5, "Infinity"),
        (5, "sNaN"),
    )
    for days, amount in bad_client_cases:
        result = api.set_client_tolerances(cid, days, amount)
        assert result["ok"] is False, (days, amount, result)
        assert result["error"]
    assert effective_tolerances(pid) == (4, 50.0)

    for days, amount in ((float("nan"), 10), (10, float("nan")), (True, 10), (10, True)):
        result = api.set_period_tolerances(pid, days, amount)
        assert result["ok"] is False, (days, amount, result)
    assert effective_tolerances(pid) == (4, 50.0)

    # One supplied side fills the other from the effective/client default.
    partial_days = api.set_period_tolerances(pid, days=3)
    assert partial_days["ok"] is True, partial_days
    assert effective_tolerances(pid) == (3, 50.0)
    partial_amount = api.set_period_tolerances(pid, amount=10)
    assert partial_amount["ok"] is True, partial_amount
    assert effective_tolerances(pid) == (3, 10.0)
    cleared = api.set_period_tolerances(pid, None, None)
    assert cleared["ok"] is True, cleared
    assert effective_tolerances(pid) == (4, 50.0)

    # The engine entry point behaves the same for a direct partial override.
    from apps.engine.periods import set_period_tolerances as engine_set_period

    engine_set_period(pid, days=5)
    assert effective_tolerances(pid) == (5, 50.0)
    engine_set_period(pid)
    assert effective_tolerances(pid) == (4, 50.0)


def test_identity_update_without_gstin_preserves_it_and_blank_clears_it(api):
    created = api.create_client("GSTIN Co", "27AAPFU0939F1ZV")
    assert created["ok"] is True, created
    cid = created["client"]["id"]
    assert created["client"]["gstin"] == "27AAPFU0939F1ZV"

    renamed = api.update_client_identity(cid, "GSTIN Co Renamed")
    assert renamed["ok"] is True, renamed
    assert renamed["client"]["name"] == "GSTIN Co Renamed"
    assert renamed["client"]["gstin"] == "27AAPFU0939F1ZV"

    cleared = api.update_client_identity(cid, "GSTIN Co Renamed", "")
    assert cleared["ok"] is True, cleared
    assert cleared["client"]["gstin"] is None


def test_approve_bank_row_refuses_blank_and_unknown_decisions(api):
    from apps.engine.db import ExtractedRow, StoredFile, get_session
    from apps.engine.dump import start_job
    from apps.engine.row_approvals import decisions_for

    client, period = _workspace()
    job = start_job(period["id"])
    row_payload = {
        "date": "2026-07-05",
        "description": "Inferred from the balance gap - not in the statement",
        "debit": 3800.0,
        "credit": None,
        "balance": 211.71,
        "flags": ["inferred_from_balance"],
        "needs_approval": True,
        "approval": "pending",
    }
    session = get_session()
    try:
        stored = StoredFile(
            job_id=job["id"],
            period_id=period["id"],
            original_name="statement.pdf",
            storage_key="files/statement.pdf",
            detected_kind="bank",
        )
        session.add(stored)
        session.commit()
        session.refresh(stored)
        extracted = ExtractedRow(
            file_id=stored.id,
            period_id=period["id"],
            kind="bank",
            payload_json=json.dumps(row_payload),
            source_page=1,
            source_bbox="0,0,1,1",
            validation_flags=json.dumps(row_payload["flags"]),
        )
        session.add(extracted)
        session.commit()
        session.refresh(extracted)
        row_id = extracted.id
    finally:
        session.close()

    for decision in ("", "   ", "maybe", None):
        result = api.approve_bank_row(row_id, decision, "")
        assert result["ok"] is False, (decision, result)
        assert result["error"]
    assert decisions_for(period["id"]) == {}

    approved = api.approve_bank_row(row_id, "approved", "checked")
    assert approved["ok"] is True and approved["decision"] == "approved"
    assert list(decisions_for(period["id"]).values()) == ["approved"]
    rejected = api.approve_bank_row(row_id, "rejected", "")
    assert rejected["ok"] is True and rejected["decision"] == "rejected"
    assert list(decisions_for(period["id"]).values()) == ["rejected"]


def test_support_consent_is_strict_bool_and_ask_rejects_non_strings(api):
    from apps.engine.support import remote as support_remote

    assert api.support_bot_set_consent("no")["ok"] is False
    assert support_remote.consent_enabled() is False
    assert api.support_bot_set_consent(1)["ok"] is False
    assert support_remote.consent_enabled() is False
    assert api.support_bot_set_consent([True])["ok"] is False
    assert support_remote.consent_enabled() is False

    assert api.support_bot_set_consent(True)["ok"] is True
    assert support_remote.consent_enabled() is True
    assert api.support_bot_set_consent(False)["ok"] is True
    assert support_remote.consent_enabled() is False

    conversation = api.support_bot_open("")["conversation_id"]
    for bad_text in (12345, ["hello"], {"text": "hello"}, None):
        result = api.support_bot_ask({"conversation_id": conversation, "text": bad_text})
        assert result["ok"] is False, (bad_text, result)
        assert result["error"]
    assert api.support_bot_history(conversation)["messages"] == []

    malformed = api.support_bot_ask({"conversation_id": "bad id!", "text": "hi"})
    assert malformed["ok"] is False
    assert malformed["error"]
    assert "invalid conversation id" not in malformed["error"].lower()
    non_string = api.support_bot_ask({"conversation_id": 123, "text": "hi"})
    assert non_string["ok"] is False and non_string["error"]


def test_ui_location_and_folder_answers_are_bounded_and_strict_json(api):
    created = api.create_client("Answers client")
    assert created["ok"] is True, created
    cid = created["client"]["id"]

    def settings_size() -> int:
        path = settings.settings_path()
        return path.stat().st_size if path.exists() else 0

    huge = api.save_ui_location({"pane": "P" * 200_000, "clientId": cid})
    assert huge["ok"] is False and huge["error"]
    assert settings_size() < 2000
    unknown_key = api.save_ui_location({"pane": "dump", "junk": "x" * 5000})
    assert unknown_key["ok"] is False
    assert settings_size() < 2000

    saved_location = api.save_ui_location({"pane": "dump", "clientId": cid, "periodId": 9})
    assert saved_location["ok"] is True
    assert settings.get_ui_location() == {"pane": "dump", "clientId": cid, "periodId": 9}

    bad_answers = (
        {"scheme": float("nan")},
        {"scheme": float("inf")},
        {"x" * 5000: "value"},
        {f"k{index}": index for index in range(400)},
        {"scheme": "x" * 50_000},
        {"scheme": {"nested": "value"}},
        [1, 2, 3],
        "not a dict",
    )
    for answers in bad_answers:
        result = api.save_folder_answers(cid, answers)
        assert result["ok"] is False, (str(answers)[:60], result)
        assert result["error"]

    saved = api.save_folder_answers(
        cid,
        {"scheme": "composition", "entity": "company", "cash": True},
        "micro_proprietor",
    )
    assert saved["ok"] is True, saved
    loaded = api.get_folder_answers(cid)
    assert loaded["ok"] is True
    _strict_json(loaded)
    assert loaded["pack_key"] == "micro_proprietor"
    assert loaded["answers"] == {"scheme": "composition", "entity": "company", "cash": True}

    bad_pack = api.save_folder_answers(cid, {"scheme": "regular"}, "p" * 5000)
    assert bad_pack["ok"] is False and bad_pack["error"]
    assert api.get_folder_answers(cid)["answers"]["scheme"] == "composition"


def test_ui_location_19_digit_string_rejected_and_poisoned_legacy_cleared(api):
    created = api.create_client("Location edge client")
    assert created["ok"] is True, created
    cid = created["client"]["id"]

    too_big = api.save_ui_location({"pane": "a", "clientId": "9" * 19})
    assert too_big["ok"] is False and too_big["error"]
    assert settings.get_ui_location() is None
    at_limit = api.save_ui_location({"pane": "dump", "clientId": 2**63 - 1})
    assert at_limit["ok"] is True
    close_limit = api.save_ui_location({"pane": "dump", "clientId": str(2**63 - 1)})
    assert close_limit["ok"] is True
    assert settings.get_ui_location()["clientId"] == 2**63 - 1
    valid = api.save_ui_location({"pane": "dump", "clientId": cid, "periodId": ""})
    assert valid["ok"] is True
    assert settings.get_ui_location() == {"pane": "dump", "clientId": cid, "periodId": 0}
    assert api.get_state()["ui_last_nav"] == {"pane": "dump", "clientId": cid, "periodId": 0}

    # A pointer written by an older build or hand edit must be cleared rather
    # than crashing get_state on every launch.
    for poisoned in (
        {"pane": "a", "clientId": "9" * 19},
        {"pane": "a", "clientId": 10**30},
        {"pane": "a", "clientId": float("inf")},
        {"pane": "a", "clientId": "1e5"},
        {"pane": "a", "clientId": True},
    ):
        settings.save_settings({"ui_last_nav": poisoned})
        state = api.get_state()
        _strict_json(state)
        assert state["ui_last_nav"] is None, poisoned
        assert settings.get_ui_location() is None, poisoned

    assert api.save_ui_location({"pane": "reports"})["ok"] is True
    assert api.get_state()["ui_last_nav"] == {"pane": "reports"}


def test_malformed_id_matrix_on_legacy_extraction_recon_and_import_endpoints(api):
    _workspace()

    class FakeId:
        def __init__(self, value):
            self.value = value

        def __int__(self):
            return self.value

    class BoomInt:
        def __int__(self):
            raise RuntimeError("boom in __int__")

    bad_ids = (
        "abc", None, "", "12x", "1.5", 0, -1, True, False, float("nan"),
        float("inf"), float("-inf"), 10**40, "9" * 30, [1], {"id": 1},
        b"1", FakeId(1), BoomInt(), "1_0",
    )
    methods = [
        ("get_extracted_record", lambda value: api.get_extracted_record(value)),
        ("open_source_file", lambda value: api.open_source_file(value)),
        ("get_source_crop", lambda value: api.get_source_crop(value, 1)),
        ("set_recon_decision", lambda value: api.set_recon_decision(value, "rk", "accepted", "other", "")),
        ("clear_recon_decision", lambda value: api.clear_recon_decision(value, "rk")),
        ("start_recon_run", lambda value: api.start_recon_run(value, "gst_2b_invoices")),
        ("run_reconciliation", lambda value: api.run_reconciliation(value, "gst_2b_invoices")),
        ("check_interrupted_import", lambda value: api.check_interrupted_import(value)),
        ("get_file_preview", lambda value: api.get_file_preview(value, 1)),
        ("get_evidence_source_preview", lambda value: api.get_evidence_source_preview(
            value, 1, "a" * 64
        )),
        ("get_job", lambda value: api.get_job(value)),
        ("cancel_job", lambda value: api.cancel_job(value)),
    ]
    raw_markers = (
        "invalid literal for int",
        "int() argument",
        "unsupported operand",
        "python int too large",
        "cannot convert float infinity",
        "overflow",
        "boom in",
    )
    for name, method in methods:
        for value in bad_ids:
            result = method(value)
            assert isinstance(result, dict), (name, value, result)
            assert result.get("ok") is False, (name, value, result)
            error = result.get("error")
            assert isinstance(error, str) and error.strip(), (name, value, result)
            lowered = error.lower()
            assert not any(marker in lowered for marker in raw_markers), (name, value, error)

    for page in ("abc", float("inf"), float("-inf"), float("nan"), True, b"1", 10**40, "9" * 30):
        result = api.get_source_crop(1, page)
        assert result.get("ok") is False and result.get("error"), (page, result)
    for bbox in (123, ["1,2,3,4"], {"box": "1"}, "x" * 500):
        result = api.get_source_crop(1, 1, bbox)
        assert result.get("ok") is False and result.get("error"), (bbox, result)


def test_folder_answers_strip_unknown_and_sanitize_legacy_values(api):
    created = api.create_client("Answers sanitation client")
    assert created["ok"] is True, created
    cid = created["client"]["id"]

    saved = api.save_folder_answers(
        cid,
        {"scheme": "evil", "unknown": "kept?", "cash": "yes", "entity": "company"},
        "another_pack",
    )
    assert saved["ok"] is True, saved
    loaded = api.get_folder_answers(cid)
    _strict_json(loaded)
    assert loaded["answers"] == {"entity": "company"}
    assert "unknown" not in loaded["answers"]
    assert "evil" not in str(loaded)
    assert "kept?" not in str(loaded)

    # A legacy/hand-edited profile can still carry NaN and junk; reads must
    # sanitize it so strict JSON holds and junk is never returned.
    from apps.engine.db import Client, get_session

    session = get_session()
    try:
        row = session.get(Client, cid)
        row.profile_json = (
            '{"pack_answers": {"scheme": NaN, "entity": "company", '
            '"cash": "yes", "junk": "JUNK_MARKER"}, "pack_key": "micro_proprietor"}'
        )
        session.commit()
    finally:
        session.close()
    legacy = api.get_folder_answers(cid)
    _strict_json(legacy)
    assert legacy["ok"] is True
    assert legacy["answers"] == {"entity": "company"}
    assert "JUNK_MARKER" not in str(legacy)
    assert legacy["pack_key"] == "micro_proprietor"


def test_deleting_clients_and_periods_removes_empty_pack_folders_and_preflight(api):
    from apps.engine.library import get_library_path
    from apps.engine.preflight import report_path

    library = get_library_path()
    created = api.create_client("Delete Me Co")
    assert created["ok"] is True, created
    cid = created["client"]["id"]
    period = api.create_period(cid, "Jul 2026")
    assert period["ok"] is True, period
    pid = period["period"]["id"]

    pack_folder = library / "packs" / "Delete Me Co" / "Jul 2026"
    pack_folder.mkdir(parents=True, exist_ok=True)
    (pack_folder / "Bank_Statement_Cleaned.xlsx").write_bytes(b"pack")
    report = report_path(pid)
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("{}", encoding="utf-8")

    removed_period = api.delete_period_desk(pid)
    assert removed_period["ok"] is True, removed_period
    assert not pack_folder.exists()
    assert not (library / "packs" / "Delete Me Co").exists()
    assert not report.exists()

    removed_client = api.delete_client_desk(cid)
    assert removed_client["ok"] is True, removed_client
    assert not (library / "packs" / "Delete Me Co").exists()

    # A client whose last month was already deleted directly in the engine must
    # not leave an empty pack folder or stale preflight report behind.
    from apps.engine.periods import delete_period

    second = api.create_client("Legacy Residue Co")
    assert second["ok"] is True, second
    second_id = second["client"]["id"]
    second_period = api.create_period(second_id, "Aug 2026")
    assert second_period["ok"] is True, second_period
    second_pid = second_period["period"]["id"]
    second_folder = library / "packs" / "Legacy Residue Co" / "Aug 2026"
    second_folder.mkdir(parents=True, exist_ok=True)
    (second_folder / "Bank_Statement_Cleaned.xlsx").write_bytes(b"pack")
    second_report = report_path(second_pid)
    second_report.parent.mkdir(parents=True, exist_ok=True)
    second_report.write_text("{}", encoding="utf-8")

    delete_period(second_pid)
    assert not second_folder.exists()
    assert not (library / "packs" / "Legacy Residue Co").exists()
    assert not second_report.exists()

    residue_client = api.create_client("Precreated Residue Co")
    assert residue_client["ok"] is True, residue_client
    empty_folder = library / "packs" / "Precreated Residue Co"
    empty_folder.mkdir(parents=True, exist_ok=True)
    assert api.delete_client_desk(residue_client["client"]["id"])["ok"] is True
    assert not empty_folder.exists()
