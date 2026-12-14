"""Normal ZIP selection through the desktop bridge and existing intake."""
from contextlib import ExitStack
import zipfile

import pytest
from pathlib import Path
from unittest.mock import patch

from apps.desktop.app import DesktopApi
from apps.engine import archives, dump
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period

CSV = "Date,Description,Debit,Credit,Balance\n01/07/2026,Opening deposit,,1000,1000\n"


def write_zip(path, second="folder/other.csv"):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("folder/chosen.csv", CSV)
        bundle.writestr(second, CSV.replace("Opening deposit", "Other deposit"))


def test_archive_only_opens_selected_payload(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    path = tmp_path / "July.zip"
    write_zip(path)
    listed = archives.zip_members(path)
    assert [m["name"] for m in listed["members"]] == ["folder/chosen.csv", "folder/other.csv"]
    opened = []
    standard_open = zipfile.ZipFile.open

    def record(instance, member, *args, **kwargs):
        opened.append(member.filename)
        return standard_open(instance, member, *args, **kwargs)

    with patch.object(zipfile.ZipFile, "open", record), ExitStack() as stack:
        result = archives.expand(path, staging_stack=stack, selection={
            "snapshot": listed["snapshot"], "members": [0],
        })
        assert [member.name for member in result.paths] == ["chosen.csv"]
    assert opened == ["folder/chosen.csv"]


def test_desktop_selection_imports_one_member_through_normal_intake(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    reset_engine()
    try:
        save_firm("Synthetic Firm")
        client = create_client("Synthetic Client")
        period = create_period(client["id"], "Jul 2026")
        path = tmp_path / "July.zip"
        write_zip(path)
        api = DesktopApi()
        api._grant_paths([str(path)])
        listed = api.list_zip_import_members(str(path))
        assert listed["ok"]
        creation = {}

        def run_job(period_id, worker):
            job = dump.start_job(period_id)
            creation["response"] = worker(job["id"])
            return job

        with patch("apps.desktop.app._admit_job", run_job):
            started = api.start_dump(period["id"], [str(path)], [{
                "path": str(path), "snapshot": listed["snapshot"], "members": [0],
            }])
        assert started["ok"]
        assert creation["response"]["intake_accepted_count"] == 1
        assert [f["original_name"] for f in creation["response"]["files"]] == ["chosen.csv"]
    finally:
        reset_engine()


def test_changed_zip_requires_a_new_selection(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))

    filename = tmp_path / "July.zip"
    write_zip(filename)
    listed = archives.zip_members(filename)
    write_zip(filename, "folder/replacement-document.csv")
    with ExitStack() as stack, pytest.raises(ValueError, match="ZIP changed"):
        archives.expand(filename, staging_stack=stack, selection={
            "snapshot": listed["snapshot"], "members": [0],
        })
