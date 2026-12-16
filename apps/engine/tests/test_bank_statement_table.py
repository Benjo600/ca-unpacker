from datetime import date

import pytest
from openpyxl import Workbook, load_workbook

from apps.engine.classifier import classify_path
from apps.engine.parsers.bank import parse_bank_statement


HEADER = "Date,Description,Debit,Credit,Balance"


def _xlsx(path, *rows):
    wb = Workbook()
    wb.active.title = "Transactions"
    wb.active.append(HEADER.split(","))
    for row in rows:
        wb.active.append(row)
    wb.save(path)


def test_bank_table_real_intake_and_export(tmp_path, monkeypatch):
    from apps.engine.clients import create_client
    from apps.engine.db import reset_engine
    from apps.engine.dump import ingest_paths, list_period_files, start_job
    from apps.engine.firm import save_firm
    from apps.engine.periods import create_period
    from apps.engine.pipeline import get_period_pack
    from apps.engine.settings import set_output_root

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    try:
        save_firm("Synthetic firm")
        set_output_root(str(tmp_path / "output"))
        period = create_period(create_client("Dummy bank client")["id"], "Jul 2026")["id"]
        csv = tmp_path / "Bank_000.csv"
        csv.write_text(f"{HEADER}\n01/07/2026,Deposit 0,,1000,1000\n")
        excel = tmp_path / "Bank_001.xlsx"
        _xlsx(excel, ["01/07/2026", "Deposit 1", None, 3001, 3001])
        bad = tmp_path / "Bank_002.csv"
        bad.write_text(f"{HEADER}\n01/07/2026,Deposit 2,,999,999\n02/07/2026,Oops,10,,999\n")
        ingest_paths(start_job(period)["id"], [str(csv), str(excel), str(bad)])
        files = {f["original_name"]: f for f in list_period_files(period)}
        for path in (csv, excel):
            assert files[path.name]["kind"] == "bank"
            assert files[path.name]["parse_outcome"] == "processed"
            assert files[path.name]["parser_id"] == "bank_table"
        assert files[bad.name]["parse_outcome"] == "needs_review"
        assert "row 3" in files[bad.name]["classify_reason"]
        pack = get_period_pack(period)
        assert next(out["rows"] for out in pack["outputs"] if out["key"] == "bank") == 2
        assert pack["balance_status"] == "unverified"
        book = load_workbook(next(tmp_path.rglob("Bank_Statement_Cleaned.xlsx")))
        try:
            entries = [row for ws in book if ws["B1"].value == "Description"
                       for row in ws.iter_rows(min_row=2, values_only=True)]
            assert sorted((r[1], r[4], r[5], r[6]) for r in entries) == [
                ("Deposit 0", 1000, 1000, "Bank_000.csv · CSV row 2"),
                ("Deposit 1", 3001, 3001, "Bank_001.xlsx · Transactions row 2"),
            ]
            assert all(r[0].date() == date(2026, 7, 1) for r in entries)
            evidence = str(list(book["Evidence Sources"].values))
            assert all(files[p.name]["content_sha256"] in evidence for p in (csv, excel))
        finally:
            book.close()
    finally:
        reset_engine()


def test_native_dates_and_reversed_rows_are_traced(tmp_path):
    path = tmp_path / "Bank.xlsx"
    _xlsx(path, [date(2026, 7, 2), "UPI coffee", 10.13, 0, -0.01],
          ["2026-07-01", "Deposit", None, 10.12, 10.12])
    parsed = parse_bank_statement(path)
    assert parsed["statement_order"] == "newest_first"
    assert [r["source_row"] for r in parsed["rows"]] == [3, 2]
    assert parsed["rows"][1]["balance"] == -0.01


@pytest.mark.parametrize("line", [
    "31/02/2026,Invalid day,1,,99", "2026-07-02,Ambiguous,20,10,90",
    "02/07/2026,Negative debit,-1,,101", "02/07/2026,No balance,3,,",
    "02/07/2026,Broken,5,,95.01", "02/07/2026,Precision,0.111,,99.889",
    "02/07/2026,NaN,NaN,,100", "02/07/2026,Extra,10,,90,0", "Totals",
])
def test_invalid_row_withholds_entire_statement(tmp_path, line):
    path = tmp_path / "Bank.csv"
    path.write_text(f"{HEADER}\n01/07/2026,Deposit,,100,100\n{line}\n")
    assert classify_path(path).kind == "bank"
    parsed = parse_bank_statement(path)
    assert parsed["rows"] == []
    assert "row 3" in parsed["warnings"][0]


def test_formulas_and_multiple_sheets_not_silently_imported(tmp_path):
    path = tmp_path / "Bank.xlsx"
    _xlsx(path, ["01/07/2026", "Deposit", "=0", 500, 500])
    assert not parse_bank_statement(path)["rows"]
    wb = load_workbook(path)
    wb.create_sheet("Second")
    wb.save(path)
    assert classify_path(path).kind != "bank"
    assert not parse_bank_statement(path)["rows"]


@pytest.mark.parametrize("name,header,description", [
    ("register.csv", HEADER, "Cash sale"), ("Invoice.csv", HEADER, "Deposit"),
    ("Bank.csv", "Date,Invoice,Debit,Credit,Balance", "Deposit"),
    ("Bank.csv", "Date,Description,Debit,Debit,Balance", "Deposit"),
])
def test_does_not_claim_other_ledgers(tmp_path, name, header, description):
    path = tmp_path / name
    path.write_text(f"{header}\n01/07/2026,{description},,500,500\n")
    assert classify_path(path).kind != "bank"
