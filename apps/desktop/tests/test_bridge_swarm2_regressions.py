"""Bridge regressions from the 19 Dec stress pass.

Covers recon rule validation/sanitising, strict retention and currency input
checks, support escalation consent and summary bounds, extended-length export
paths, profile payload validation, and concurrent job admission.
"""

from __future__ import annotations

import json
import os
import threading
import time

import pytest

from apps.desktop import app, workspace_access
from apps.engine import auth, dump, license as license_module, settings
from apps.engine.clients import create_client, get_client
from apps.engine.db import ReconRuleSet, get_session, reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period
from apps.engine.support import remote as support_remote


@pytest.fixture
def bridge_env(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    monkeypatch.setattr(workspace_access, "_require_cloud_auth", lambda: False)
    monkeypatch.setattr(auth, "get_session", lambda: None)
    monkeypatch.setattr(app.updates, "assert_update_allows_ingest", lambda: None)
    reset_engine()
    try:
        yield tmp_path
    finally:
        reset_engine()


def _strict_json(payload) -> None:
    json.dumps(payload, allow_nan=False)


def test_save_recon_rules_rejects_nan_inf_and_unknown_keys(bridge_env):
    api = app.DesktopApi()
    bad_payloads = [
        {"x": float("nan")},
        {"x": float("inf")},
        {"x": 1},
        {"amount_tolerance": float("nan")},
        {"config": {"amount_tolerance": float("inf")}},
        {"config": {"weights": {"amount": float("nan")}}},
        {"config": {"amount_tolerance": "NaN"}},
        {"config": {"weights": {"amount": "Infinity"}}},
        {"amount_tolerance": "inf"},
        {"config": {"x": float("nan")}},
        {"ruleset": {"tolerance_amount": float("nan")}},
        {"action": "manual_match", "left": [{"x": float("nan")}]},
        [1, 2],
        "not a dict",
    ]
    for payload in bad_payloads:
        result = api.save_recon_rules(payload)
        assert result["ok"] is False, (payload, result)
        assert isinstance(result.get("error"), str) and result["error"].strip()
        _strict_json(result)

    rules = api.get_recon_rules("")
    assert rules["ok"] is True
    _strict_json(rules)
    assert rules["rulesets"] == []

    saved = api.save_recon_rules(
        {
            "name": "Strict review",
            "workflow_id": "gst_2b_purchase_register",
            "config": {"amount_tolerance": 0.5, "weights": {"amount": 2}},
        }
    )
    assert saved["ok"] is True, saved
    _strict_json(saved)
    assert saved["ruleset"]["config"]["amount_tolerance"] == 0.5
    loaded = api.get_recon_rules("")
    _strict_json(loaded)
    assert loaded["ok"] is True
    assert loaded["rulesets"][0]["config"]["amount_tolerance"] == 0.5


def test_get_recon_rules_sanitises_legacy_poisoned_row(bridge_env):
    session = get_session()
    try:
        session.add(
            ReconRuleSet(
                name="Legacy poisoned",
                workflow_id="*",
                version=1,
                is_default=1,
                config_json='{"amount_tolerance": 0.5, "x": NaN}',
                created_by="legacy",
            )
        )
        session.commit()
    finally:
        session.close()

    api = app.DesktopApi()
    result = api.get_recon_rules("")
    assert result["ok"] is True
    _strict_json(result)
    config = result["rulesets"][0]["config"]
    assert config["amount_tolerance"] == 0.5
    # Unknown/poisoned rule keys are dropped rather than passed through.
    assert "x" not in config
    assert "x" not in result["rulesets"][0]["config_json"]


def test_snapshot_retention_accepts_only_real_ints_in_range(bridge_env):
    api = app.DesktopApi()
    assert api.set_snapshot_retention(7)["ok"] is True

    for bad in (
        float("inf"),
        float("-inf"),
        float("nan"),
        True,
        False,
        1.9,
        7.0,
        "7",
        None,
        [7],
        {"days": 7},
    ):
        result = api.set_snapshot_retention(bad)
        assert isinstance(result, dict), (bad, result)
        assert result["ok"] is False, (bad, result)
        assert isinstance(result.get("error"), str) and result["error"].strip()
    assert settings.get_snapshot_retention_days() == 7

    assert api.set_snapshot_retention(0)["ok"] is False
    assert api.set_snapshot_retention(3651)["ok"] is False
    assert api.set_snapshot_retention(1)["ok"] is True
    assert api.set_snapshot_retention(3650)["ok"] is True


def test_set_file_currency_rejects_non_string_codes_without_raw_error(bridge_env):
    api = app.DesktopApi()
    for bad in (1, True, False, 1.5, float("nan"), ["INR"], {"c": "INR"}):
        result = api.set_file_currency(1, bad)
        assert isinstance(result, dict), (bad, result)
        assert result["ok"] is False, (bad, result)
        error = result.get("error")
        assert isinstance(error, str) and error.strip()
        assert "attributeerror" not in error.lower()
        assert "has no attribute" not in error.lower()

    # Valid string/None/empty codes reach the engine and fail only for the
    # missing record, never with a type error.
    for code in ("INR", "usd", "", None):
        result = api.set_file_currency(1, code)
        assert result["ok"] is False
        assert "currency code from the list" not in result["error"].lower()


def test_support_escalation_requires_strict_true_consent_and_bounds_summary(
    bridge_env, monkeypatch
):
    api = app.DesktopApi()
    calls: list[dict] = []

    def fake_submit(**kwargs):
        calls.append(kwargs)
        return {"ok": False, "reference": "", "error": "Sign in to send this request."}

    monkeypatch.setattr(support_remote, "submit_support_request", fake_submit)

    for bad in ("no", "false", "off", 1, "yes", [True], {"ok": True}, None, False):
        result = api.support_bot_escalate(
            {
                "conversation_id": "",
                "summary": "The reconciliation export is empty for Nov 2026.",
                "consent": bad,
            }
        )
        assert result["ok"] is False, (bad, result)
        assert result["submitted"] is False
        assert "consent" in result["error"].lower(), (bad, result)
    assert calls == []

    huge = api.support_bot_escalate(
        {"conversation_id": "", "summary": "x" * 1_000_000, "consent": False}
    )
    assert huge["ok"] is False
    assert len(huge.get("summary") or "") <= 1500
    assert len(str(huge)) < 5000

    calls.clear()
    accepted = api.support_bot_escalate(
        {"conversation_id": "", "summary": "x" * 1_000_000, "consent": True}
    )
    assert len(calls) == 1
    assert calls[0]["consent"] is True
    assert len(calls[0]["summary"]) <= 1500
    assert len(accepted.get("summary") or "") <= 1500
    assert len(str(accepted)) < 5000


def test_extended_length_output_folder_classification(bridge_env, monkeypatch):
    if os.name != "nt":
        pytest.skip("Windows extended-length paths only")
    api = app.DesktopApi()
    library = settings.get_library_path()
    library.mkdir(parents=True, exist_ok=True)

    inside = "\\\\?\\" + str(library / "ext_inside_prefix")
    assert api.set_output_folder(inside)["ok"] is True
    status = api.get_export_warning_status()
    assert status["ok"] is True
    assert status["outside_library"] is False
    assert status["required"] is False

    calls: list[int] = []

    def fake_export(run_id: int) -> dict:
        calls.append(run_id)
        return {"xlsx": "", "folder": ""}

    monkeypatch.setattr(app, "export_reconciliation", fake_export)
    allowed = api.export_recon_run(7)
    assert allowed["ok"] is True, allowed
    assert calls == [7]

    outside = "\\\\?\\" + str(bridge_env / "ext_outside_prefix")
    assert api.set_output_folder(outside)["ok"] is True
    status = api.get_export_warning_status()
    assert status["ok"] is True
    assert status["outside_library"] is True
    assert status["required"] is True
    refused = api.export_recon_run(8)
    assert refused["ok"] is False
    assert refused["export_warning_required"] is True
    assert calls == [7]


def test_update_client_profile_rejects_non_dict_without_wiping_profile(bridge_env):
    api = app.DesktopApi()
    save_firm("Profile firm")
    created = api.create_client(
        "Profile client",
        "",
        {"notes": "Keep this note", "broker": "Zerodha", "banks": ["HDFC Bank"]},
    )
    assert created["ok"] is True, created
    cid = created["client"]["id"]
    before = get_client(cid)["profile"]
    assert before["notes"] == "Keep this note"
    assert before["broker"] == "Zerodha"

    for bad in (None, "not a dict", [1, 2], 123, True):
        result = api.update_client_profile(cid, bad)
        assert isinstance(result, dict), (bad, result)
        assert result["ok"] is False, (bad, result)
        assert isinstance(result.get("error"), str) and result["error"].strip()
        after = get_client(cid)["profile"]
        assert after == before, (bad, after)

    updated = api.update_client_profile(cid, {"notes": "Updated note"})
    assert updated["ok"] is True, updated
    assert get_client(cid)["profile"]["notes"] == "Updated note"


def test_simultaneous_start_dump_admits_both_jobs(bridge_env, monkeypatch):
    settings.save_settings(
        {
            "license_plan": "starter",
            "license_key": "STARTER-TEST",
            "license_month": time.strftime("%Y-%m"),
            "license_files_used": 90,
            "license_applied_receipts": [],
        }
    )
    save_firm("Concurrent firm")
    client = create_client("Concurrent client")
    period_a = create_period(client["id"], "Jul 2026")["id"]
    period_b = create_period(client["id"], "Aug 2026")["id"]
    folder_a = bridge_env / "batch-a"
    folder_b = bridge_env / "batch-b"
    for folder, amount in ((folder_a, 1000), (folder_b, 2000)):
        folder.mkdir()
        (folder / "statement.csv").write_text(
            "Date,Description,Debit,Credit,Balance\n"
            f"01/07/2026,Opening deposit,,{amount}.00,{amount}.00\n"
            f"02/07/2026,UPI/FEE,15.00,,{amount - 15}.00\n",
            encoding="utf-8",
        )

    api = app.DesktopApi()
    api._grant_paths([str(folder_a), str(folder_b)])
    real_start_job = app.start_job

    def slow_start_job(period_id: int) -> dict:
        # Widen the admission window so the second caller must wait for the
        # shared gate instead of seeing a transient refusal.
        time.sleep(0.3)
        return real_start_job(period_id)

    monkeypatch.setattr(app, "start_job", slow_start_job)
    barrier = threading.Barrier(2)
    results: dict[str, dict] = {}

    def worker(tag: str, period_id: int, folder) -> None:
        barrier.wait(timeout=5)
        results[tag] = api.start_dump(period_id, [str(folder)])

    threads = [
        threading.Thread(target=worker, args=("a", period_a, folder_a)),
        threading.Thread(target=worker, args=("b", period_b, folder_b)),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=15)
    assert all(not thread.is_alive() for thread in threads)

    for tag in ("a", "b"):
        assert results[tag]["ok"] is True, (tag, results[tag])
    for thread in list(app._job_threads):
        thread.join(timeout=30)

    for tag in ("a", "b"):
        job = api.get_job(results[tag]["job_id"])
        assert job["ok"] is True, (tag, job)
        assert job["job"]["status"] in {"done", "done_with_warnings"}, (tag, job)
    assert license_module.get_license_status()["files_used"] == 92
