"""Published client-period workbooks keep their evidence and gain export IDs."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import UUID

from openpyxl import Workbook, load_workbook

from apps.engine.pack.export_identity import workbook_export_scope
from apps.engine.pipeline import get_period_pack, list_pack_versions, open_pack_path, parse_period, restore_pack_version
from apps.engine.private_workbook import save_workbook
from apps.engine.tests.test_pack_integrity import _make_period, workspace


def _workbook_metadata(path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        detail = book["Export Details"]
        assert book.sheetnames[-1] == detail.title
        return book.sheetnames[0], dict(detail.iter_rows(max_col=2, values_only=True))
    finally:
        book.close()


def test_published_pack_and_each_workbook_have_matching_ids(workspace):
    _, source = workspace
    period_id = _make_period("Export IDs", source)
    first = get_period_pack(period_id)
    pack_id = first["pack_export_id"]
    assert UUID(hex=pack_id).version == 4
    manifest = json.loads((Path(first["path"]) / "pack_summary.json").read_text(encoding="utf-8"))
    assert manifest["pack_export_id"] == pack_id
    workbook_ids = {}
    for output in first["outputs"]:
        path = Path(output["path"])
        if path.suffix != ".xlsx":
            assert "export_id" not in output
            continue
        first_sheet, fields = _workbook_metadata(path)
        assert first_sheet != "Export Details"
        assert fields["Pack Export ID"] == pack_id
        assert fields["Workbook Export ID"] == output["export_id"]
        assert UUID(hex=output["export_id"]).version == 5
        workbook_ids[output["key"]] = output["export_id"]
    assert {"bank", "preflight"} <= workbook_ids.keys()
    assert len(set(workbook_ids.values())) == len(workbook_ids)

    bank_path = open_pack_path(period_id, "bank")
    parse_period(period_id)
    second = get_period_pack(period_id)
    assert second["pack_export_id"] != pack_id
    assert open_pack_path(period_id, "bank") == bank_path
    _, fields = _workbook_metadata(bank_path)
    assert fields["Workbook Export ID"] != workbook_ids["bank"]

    previous = list_pack_versions(period_id)[0]
    restore_pack_version(period_id, previous["id"])
    assert get_period_pack(period_id)["pack_export_id"] == pack_id
    _, fields = _workbook_metadata(bank_path)
    assert fields["Workbook Export ID"] == workbook_ids["bank"]


def test_scope_does_not_stamp_other_workbooks_or_leak_after_an_error(tmp_path):
    staging = tmp_path / "staging"
    staging.mkdir()
    outside = tmp_path / "standalone.xlsx"
    try:
        with workbook_export_scope(staging) as scope:
            save_workbook(Workbook(), outside)
            assert scope.emitted == {}
            raise ValueError("synthetic interruption")
    except ValueError:
        pass

    after = staging / "after.xlsx"
    save_workbook(Workbook(), after)
    for path in (outside, after):
        book = load_workbook(path, read_only=True)
        try:
            assert "Export Details" not in book.sheetnames
        finally:
            book.close()
