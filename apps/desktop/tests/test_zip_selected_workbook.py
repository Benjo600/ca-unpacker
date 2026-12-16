"""Exercise simulated WebView drops through the bridge, without native Explorer."""
from zipfile import ZipFile

from openpyxl import load_workbook
from webview.dom import _dnd_state

from apps.desktop import app
from apps.engine import dump
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.firm import save_firm
from apps.engine.periods import create_period
from apps.engine.pipeline import get_period_pack
from scripts.build_windows_import_smoke_kit import build_kit


def test_repeat_drop_exports_only_selected_statement(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv("CA_UNPACKER_DEV", "1")
    reset_engine()
    try:
        save_firm("Synthetic Firm")
        period = create_period(create_client("Synthetic Client")["id"], "Jul 2026")["id"]
        kit = tmp_path / "fixtures"
        build_kit(kit)
        archive = tmp_path / "July.zip"
        names = ["05_HDFC_unreadable.png", "01_HDFC_native.pdf"]
        with ZipFile(archive, "w") as bundle:
            for name in names:
                bundle.write(kit / name, name)

        api = app.DesktopApi()

        def drop():
            monkeypatch.setitem(_dnd_state, "paths", [(archive.name, str(archive))])
            paths = api.take_drop_paths()["paths"]
            assert paths == [str(archive)]
            assert api.take_drop_paths()["paths"] == []
            listing = api.list_zip_import_members(paths[0])
            assert listing["ok"]
            assert [member["name"] for member in listing["members"]] == names
            return listing

        # A cancelled chooser never submits the first listing.
        drop()
        assert api.get_period_desk(period)["files"] == []
        listing = drop()

        def synchronous_job(period_id, worker):
            job = dump.start_job(period_id)
            worker(job["id"])
            return job

        monkeypatch.setattr(app, "_admit_job", synchronous_job)
        selection = {"path": str(archive), "snapshot": listing["snapshot"], "members": [1]}
        assert api.start_dump(period, [str(archive)], [selection])["ok"]
        source, = api.get_period_desk(period)["files"]
        assert source["original_name"] == names[1]
        assert source["parse_row_count"] == 3
        assert api.get_file_preview(source["id"])["ok"]
        pack = get_period_pack(period)
        assert pack["all_match"]
        output = next(item["path"] for item in pack["outputs"] if item["key"] == "bank")
        workbook = load_workbook(output, read_only=True, data_only=True)
        try:
            header, *rows = workbook["Transactions"].values
            date, debit, credit, balance = map(header.index, ("Date", "Debit", "Credit", "Balance"))
            assert [
                (str(row[date])[:10], row[debit] or 0, row[credit] or 0, row[balance])
                for row in rows
            ] == [
                ("2026-07-01", 2500, 0, 147500),
                ("2026-07-03", 0, 18000, 165500),
                ("2026-07-05", 1000, 0, 164500),
            ]
        finally:
            workbook.close()
    finally:
        reset_engine()
