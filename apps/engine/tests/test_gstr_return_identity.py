"""Declared GST registration and filing month must match the workspace."""
import json
from pathlib import Path

import pytest

from apps.engine.clients import create_client
from apps.engine.db import ExtractedRow, get_session, reset_engine
from apps.engine.dump import ingest_paths, start_job
from apps.engine.periods import create_period

CLIENT = "29AABCR9603R1ZM"
VENDOR = "27AAPFU0939F1ZV"


@pytest.mark.parametrize(
    "recipient,filing,client_gstin,expected",
    [
        (CLIENT, "072026", CLIENT, "rows_extracted"),
        (CLIENT.lower(), "2026-07", CLIENT, "rows_extracted"),
        (VENDOR, "072026", CLIENT, "gstr_wrong_client"),
        (CLIENT, "082026", CLIENT, "gstr_wrong_period"),
        (None, "072026", CLIENT, "gstr_identity_missing"),
        (CLIENT, "132026", CLIENT, "gstr_period_invalid"),
        (CLIENT, "072026", None, "gstr_client_unconfigured"),
    ],
)
def test_portal_return_identity_checked_before_storage(
    tmp_path, monkeypatch, recipient, filing, client_gstin, expected,
):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    reset_engine()
    try:
        client = create_client("Synthetic recipient", gstin=client_gstin)
        period = create_period(client["id"], "Jul 2026")
        path = tmp_path / "GSTR-2B.json"
        path.write_text(json.dumps({"data": {
            "gstin": recipient,
            "rtnprd": filing,
            "docdata": {"b2b": [{"ctin": VENDOR, "inv": [
                {"inum": "TEST-1", "dt": "30-06-2026", "val": 100}
            ]}]},
        }}))
        result = ingest_paths(start_job(period["id"])["id"], [str(path)])
        source = result["files"][0]
        assert source["parse_reason_code"] == expected
        with get_session() as session:
            rows = session.query(ExtractedRow).filter_by(period_id=period["id"]).all()
            assert len(rows) == int(expected == "rows_extracted")
            if rows:
                assert json.loads(rows[0].payload_json)["gstin"] == VENDOR
    finally:
        reset_engine()


def test_blocked_removal_restores_the_source_and_does_not_report_success(tmp_path, monkeypatch):
    from apps.engine.db import StoredFile
    from apps.engine.library import resolve_storage_key
    from apps.engine import removal

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    reset_engine()
    try:
        client = create_client("Synthetic recipient", gstin=CLIENT)
        period = create_period(client["id"], "Jul 2026")
        path = tmp_path / "GSTR-2B.json"
        path.write_text(json.dumps({"gstin": CLIENT, "rtnprd": "072026",
            "data": {"docdata": {"b2b": [{"ctin": VENDOR, "inv": [
                {"inum": "TEST-1", "dt": "30-06-2026", "val": 100}
            ]}]}}}))
        job = ingest_paths(start_job(period["id"])["id"], [str(path)])
        file_id = job["files"][0]["id"]
        reparse = removal.reparse_period
        calls = []

        def block_once(period_id):
            calls.append(period_id)
            if len(calls) == 1:
                return {"blocked": True, "preflight": {"blocking": [{"code": "output_destination"}]}}
            return reparse(period_id)

        monkeypatch.setattr(removal, "reparse_period", block_once)
        with pytest.raises(removal.FileRemovalError, match="could not be rebuilt"):
            removal.remove_period_file(file_id)
        with get_session() as session:
            source = session.get(StoredFile, file_id)
            assert resolve_storage_key(source.storage_key).read_bytes() == path.read_bytes()
            assert session.query(ExtractedRow).filter_by(file_id=file_id).count() == 1
    finally:
        reset_engine()
