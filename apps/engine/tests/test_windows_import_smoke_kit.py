"""Check the fixture generator and its manual acceptance answers on a local engine."""

from openpyxl import load_workbook
import pytest

from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.dump import ingest_paths, list_period_files, reparse_period, start_job
from apps.engine.ocr import ocr_available
from apps.engine.pdf_passwords import clear_all_passwords, set_file_password
from apps.engine.periods import create_period
from apps.engine.pipeline import get_period_pack
from scripts.build_windows_import_smoke_kit import PASSWORD, build_kit

EXPECTED = {
    "2026-07-01": (2500, 0, 147500),
    "2026-07-03": (0, 18000, 165500),
    "2026-07-05": (1000, 0, 164500),
}


@pytest.fixture
def kit(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    reset_engine()
    path = tmp_path / "fixtures"
    build_kit(path)
    try:
        yield path
    finally:
        clear_all_passwords()
        reset_engine()


def test_generator_keeps_existing_fixtures(kit):
    names = [p.name for p in sorted(kit.iterdir())]
    assert names == [
        "01_HDFC_native.pdf", "02_HDFC_password.pdf", "03_HDFC_password_scan.pdf",
        "04_HDFC_clear_photo.jpg", "05_HDFC_unreadable.png",
    ]
    original = {p.name: p.read_bytes() for p in kit.iterdir()}
    with pytest.raises(FileExistsError):
        build_kit(kit)
    assert {p.name: p.read_bytes() for p in kit.iterdir()} == original


@pytest.mark.parametrize("number,locked,needs_ocr", [
    (1, False, False), (2, True, False), (3, True, True), (4, False, True),
])
def test_known_statement_import_and_workbook(kit, number, locked, needs_ocr):
    if needs_ocr and not ocr_available():
        pytest.skip("No local OCR engine installed")
    source = next(kit.glob(f"0{number}_*"))
    original = source.read_bytes()
    period = create_period(create_client(f"Synthetic version {number}")["id"], "Jul 2026")["id"]
    ingest_paths(start_job(period)["id"], [str(source)])
    # Pair the degraded image with its clear counterpart to verify the pack's
    # Transactions sheet is not polluted by the unreadable input.
    if number == 4:
        unreadable = kit / "05_HDFC_unreadable.png"
        ingest_paths(start_job(period)["id"], [str(unreadable)])
        bad = next(f for f in list_period_files(period) if f["original_name"] == unreadable.name)
        assert bad["parse_outcome"] == "needs_review"
        assert bad["parse_row_count"] == 0

    record = next(f for f in list_period_files(period) if f["original_name"] == source.name)
    if locked:
        assert record["needs_password"]
        assert record["parse_row_count"] == 0
        set_file_password(record["id"], PASSWORD)
        reparse_period(period)

    record = next(f for f in list_period_files(period) if f["id"] == record["id"])
    assert record["parse_outcome"] == "processed", record
    assert record["parse_row_count"] == 3
    assert source.read_bytes() == original

    pack = get_period_pack(period)
    assert pack["all_match"]
    output = next(item["path"] for item in pack["outputs"] if item["key"] == "bank")
    workbook = load_workbook(output, read_only=True, data_only=True)
    try:
        header, *rows = workbook["Transactions"].values
        date, debit, credit, balance = map(header.index, ("Date", "Debit", "Credit", "Balance"))
        assert len(rows) == 3
        assert {
            str(row[date])[:10]: (row[debit] or 0, row[credit] or 0, row[balance]) for row in rows
        } == EXPECTED
    finally:
        workbook.close()
