"""End-to-end pack isolation, bank review, and restore using synthetic documents."""
from __future__ import annotations

from copy import deepcopy
import hashlib
from pathlib import Path

import pytest
from openpyxl import load_workbook
from openpyxl.utils import quote_sheetname

from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.dump import ingest_paths, start_job
from apps.engine.periods import create_period
from apps.engine.pipeline import (
    get_period_pack, get_period_preview, list_pack_versions,
    open_pack_path, parse_period, restore_pack_version,
)
from apps.engine.recon_datasets import _all_extracted
from apps.engine.reports import list_reports
from apps.engine.row_approvals import decide_row
from apps.engine.settings import period_output_dir, set_output_root
from apps.engine.tests.test_stage3_bank import write_hdfc
from apps.engine.validators.balance import check_balance


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    reset_engine()
    export = tmp_path / "shared-exports"
    set_output_root(str(export))
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    yield export, write_hdfc(inbox)
    reset_engine()


def _make_period(name: str, path: Path) -> int:
    pid = create_period(create_client(name)["id"], "Jul 2026")["id"]
    ingest_paths(start_job(pid)["id"], [str(path)])
    return pid


def _transaction_details(path: str) -> tuple[list, list[str]]:
    with Path(path).open("rb") as handle:
        workbook = load_workbook(handle, read_only=True, data_only=True)
        try:
            transactions = list(workbook["Transactions"].values)[1:]
            return [row[1] for row in transactions], workbook.sheetnames
        finally:
            workbook.close()


def _workbook_values(path: str) -> list:
    with Path(path).open("rb") as handle:
        workbook = load_workbook(handle, read_only=True, data_only=True)
        try:
            return [value for sheet in workbook.worksheets for row in sheet.values for value in row]
        finally:
            workbook.close()


def test_colliding_client_names_have_separate_packs_and_no_cross_restore(workspace):
    export, source = workspace
    legacy = period_output_dir("A/B Traders", "Jul 2026")
    assert legacy == period_output_dir("A B Traders", "Jul 2026")
    untouched = legacy / "old-file.xlsx"
    untouched.write_bytes(b"an unverified legacy file")
    first = _make_period("A/B Traders", source)
    old_first = Path(open_pack_path(first, "bank")).read_bytes()
    second = _make_period("A B Traders", source)
    assert Path(open_pack_path(first, "bank")).parent != Path(open_pack_path(second, "bank")).parent
    assert Path(open_pack_path(first, "bank")).read_bytes() == old_first
    assert untouched.read_bytes() == b"an unverified legacy file"
    assert set(p["period_id"] for p in list_reports()["packs"]) == {first, second}
    parse_period(first)
    version = list_pack_versions(first)[0]["id"]
    with pytest.raises(ValueError, match="does not belong"):
        restore_pack_version(second, version)
    assert Path(get_period_pack(second)["path"]).is_relative_to(export)


def _bank_evidence(path: str):
    book = load_workbook(path)
    try:
        assert book.sheetnames[:2] == ["Balance Check", "Transactions"]
        return [
            (row[0].hyperlink.location, row[0].hyperlink.target, *(cell.value for cell in row[1:]))
            for row in book["Evidence Sources"].iter_rows(min_row=2)
        ]
    finally:
        book.close()


def test_real_bank_workbook_records_source_digest_and_compact_parser_range(workspace):
    from apps.engine.db import StoredFile, get_session

    _, source = workspace
    pid = _make_period("Evidence Ledger", source)
    with get_session() as session:
        file_id = session.query(StoredFile).filter_by(period_id=pid).one().id
    evidence = _bank_evidence(open_pack_path(pid, "bank"))
    assert len(evidence) == 1
    row_count = get_period_pack(pid)["files"][0]["row_count"]
    assert row_count >= 2
    assert evidence[0] == (
        "'Transactions'!A2", None, "Bank parser row",
        file_id, hashlib.sha256(source.read_bytes()).hexdigest(), f"1–{row_count}",
    )


def test_same_name_statements_trace_to_distinct_transactions_after_rebuild(workspace):
    from apps.engine.db import StoredFile, get_session

    _export, original = workspace
    source = original.with_name("HDFC_Firm's_Statement_Jul2026.pdf")
    source.write_bytes(original.read_bytes())
    another_folder = source.parent / "second-client-account"
    another_folder.mkdir()
    other = another_folder / source.name
    # Keep the synthetic PDF stream length and cross-reference offsets intact.
    other.write_bytes(source.read_bytes().replace(b"merchant", b"supplier")
                      .replace(b"50100123456789", b"50100123456790"))
    third_folder = source.parent / "third-client-account"
    third_folder.mkdir()
    case_variant = third_folder / source.name.lower()
    case_variant.write_bytes(source.read_bytes().replace(b"merchant", b"contract")
                             .replace(b"50100123456789", b"50100123456791"))
    labels_by_digest = {
        hashlib.sha256(source.read_bytes()).hexdigest(): "UPI merchant",
        hashlib.sha256(other.read_bytes()).hexdigest(): "UPI supplier",
        hashlib.sha256(case_variant.read_bytes()).hexdigest(): "UPI contract",
    }
    assert len(labels_by_digest) == 3

    pid = create_period(create_client("Synthetic bank accounts")["id"], "Jul 2026")["id"]
    sources = (source, other, case_variant)
    ingest_paths(start_job(pid)["id"], [str(path) for path in sources])
    with get_session() as session:
        files = session.query(StoredFile).filter_by(period_id=pid).all()
        assert len(files) == 3
        assert sorted(item.original_name for item in files) == sorted(path.name for path in sources)
        catalog = {item.content_sha256: item.id for item in files}
    assert set(catalog) == set(labels_by_digest)
    assert len(set(catalog.values())) == 3

    def published_evidence():
        book = load_workbook(open_pack_path(pid, "bank"))
        try:
            seen = {}
            for row in book["Evidence Sources"].iter_rows(min_row=2):
                link = row[0].hyperlink
                assert link is not None and link.target is None
                title, cell = link.location.rsplit("!", 1)
                title = title[1:-1].replace("''", "'")
                assert title not in seen
                assert cell == "A2"
                sheet = book[title]
                assert labels_by_digest[row[3].value] in sheet["B2"].value
                assert row[1].value == "Bank parser row"
                assert row[2].value == catalog[row[3].value]
                assert row[4].value == f"1–{sheet.max_row - 1}"
                seen[title] = (row[2].value, row[3].value)
            assert set(seen.values()) == {(file_id, digest) for digest, file_id in catalog.items()}
            cover = book["Balance Check"]
            assert {cover.cell(number, 3).value for number in range(5, 8)} == set(seen)
            assert {cell.hyperlink.location for cell in cover["A"] if cell.hyperlink} >= {
                f"{quote_sheetname(name)}!A1" for name in seen
            }
            assert all(str(path) not in str(list(book["Evidence Sources"].values)) for path in sources)
            return seen
        finally:
            book.close()

    before = published_evidence()
    parse_period(pid)
    assert published_evidence() == before


def test_evidence_continues_on_a_new_sheet_without_renaming_an_existing_sheet(monkeypatch):
    from openpyxl import Workbook
    from apps.engine.pack import source_evidence_xlsx as evidence

    book = Workbook()
    book.active.title = "Evidence Sources"
    book.active["A1"] = "Existing user data"
    monkeypatch.setattr(evidence, "MAX_EVIDENCE_DATA_ROWS", 2)
    first = evidence.write_evidence_sheet(
        book, (("Evidence Sources", row, "Unresolved", None) for row in range(2, 6)),
    )
    assert first != "Evidence Sources"
    assert book["Evidence Sources"]["A1"].value == "Existing user data"
    assert len(book.worksheets) == 3
    assert [sheet.max_row for sheet in book.worksheets[1:]] == [3, 3]
    assert book.worksheets[-1]["A2"].hyperlink.location == "'Evidence Sources'!A4"
    assert book.worksheets[-1]["A2"].hyperlink.target is None


def _fake_dispatch(name: str, *, inferred: bool):
    def parse(_stored, _path, _kind):
        rows = [
            {"date": "2026-07-01", "description": name, "debit": 10, "balance": 90},
            {"date": "2026-07-03", "description": "Confirmed withdrawal", "debit": 10, "balance": 70 if inferred else 80},
        ]
        if inferred:
            rows.insert(1, {
                "date": "2026-07-02", "description": "Inferred adjustment", "debit": 10,
                "balance": 80, "needs_approval": True, "flags": ["inferred_from_balance"],
                "source_page": 1, "source_bbox": "10,10,100,20",
            })
        return deepcopy(rows), {
            "check": check_balance(deepcopy(rows), 100, 70 if inferred else 80),
            "meta": {"filename": "Synthetic bank statement"},
        }
    return parse


def test_pending_rejected_and_approved_rows_flow_to_all_bank_outputs(workspace, monkeypatch):
    _export, source = workspace
    monkeypatch.setattr("apps.engine.pipeline._dispatch_stored", _fake_dispatch("First withdrawal", inferred=True))
    pid = _make_period("Review Ledger", source)
    path = open_pack_path(pid, "bank")
    details, sheets = _transaction_details(path)
    assert "Inferred adjustment" not in details
    # The pending row is withheld from Transactions, so nothing claims it as
    # printed evidence either: only the two statement rows carry source rows.
    assert not any(name.startswith("Approve ") for name in sheets)
    assert "Inferred adjustment" not in _workbook_values(path)
    assert [entry[-1] for entry in _bank_evidence(path)] == [1, 3]
    bank = get_period_pack(pid)["files"][0]
    assert bank["row_count"] == 2
    assert bank["computed_closing"] == 80
    assert bank["status"] == "mismatch"
    assert "Inferred adjustment" not in {row.get("description") for row in _all_extracted(pid)}

    review = next(row for group in get_period_preview(pid)["files"] for row in group["preview"] if row.get("needs_approval"))
    assert decide_row(review["row_id"], "rejected")["ok"]
    assert get_period_pack(pid)["rebuild_required"]
    with pytest.raises(ValueError, match="Rebuild"):
        open_pack_path(pid, "bank")
    parse_period(pid)
    path = open_pack_path(pid, "bank")
    details, sheets = _transaction_details(path)
    assert "Inferred adjustment" not in details
    assert not any(name.startswith("Approve ") for name in sheets)
    assert "Inferred adjustment" not in _workbook_values(path)
    assert [entry[-1] for entry in _bank_evidence(open_pack_path(pid, "bank"))] == [1, 3]

    review = next(row for group in get_period_preview(pid)["files"] for row in group["preview"] if row.get("needs_approval"))
    assert decide_row(review["row_id"], "approved")["ok"]
    parse_period(pid)
    assert "Inferred adjustment" in _transaction_details(open_pack_path(pid, "bank"))[0]
    assert _bank_evidence(open_pack_path(pid, "bank"))[1][2] == "Approved inferred — not printed on the statement"
    assert "Inferred adjustment" in {row.get("description") for row in _all_extracted(pid)}
    assert get_period_pack(pid)["files"][0]["computed_closing"] == 70


def test_restored_excel_never_shows_preview_or_totals_from_newer_run(workspace, monkeypatch):
    _, source = workspace
    monkeypatch.setattr("apps.engine.pipeline._dispatch_stored", _fake_dispatch("Older withdrawal", inferred=False))
    pid = _make_period("History Ledger", source)
    older = get_period_pack(pid)["pack_generation"]
    monkeypatch.setattr("apps.engine.pipeline._dispatch_stored", _fake_dispatch("Newer withdrawal", inferred=True))
    parse_period(pid)
    current = get_period_pack(pid)
    assert current["pack_generation"] != older
    assert get_period_preview(pid)["files"]
    version = list_pack_versions(pid)[0]["id"]
    restore_pack_version(pid, version)
    restored = get_period_pack(pid)
    assert restored["historical"]
    assert restored["pack_generation"] == older
    assert restored["row_count"] == 2
    assert "Older withdrawal" in _transaction_details(open_pack_path(pid, "bank"))[0]
    assert get_period_preview(pid) == {"files": [], "historical": True}
    assert next(p for p in list_reports()["packs"] if p["period_id"] == pid)["historical"]
    parse_period(pid)
    assert not get_period_pack(pid).get("historical")
    assert get_period_preview(pid)["files"]


@pytest.mark.parametrize("remove_client", [False, True])
def test_deleting_one_client_or_period_never_removes_legacy_or_neighbor(workspace, remove_client):
    from apps.engine.clients import delete_client
    from apps.engine.periods import delete_period, get_period

    _, source = workspace
    # A folder with a file the app never writes is not adopted as a pack folder:
    # it keeps its name and a period that wants that name gets the numbered one.
    legacy = period_output_dir("C D Traders", "Jul 2026") / "old.xlsx"
    legacy.write_bytes(b"unknown legacy owner")
    first = _make_period("C/D Traders", source)
    second = _make_period("C D Traders", source)
    first_path = Path(open_pack_path(first, "bank"))
    second_path = Path(open_pack_path(second, "bank"))
    assert first_path.parent != second_path.parent
    assert legacy.parent not in (first_path.parent, second_path.parent)
    if remove_client:
        delete_client(get_period(first)["client_id"])
    else:
        delete_period(first)
    assert not first_path.exists()
    assert second_path.is_file()
    assert legacy.read_bytes() == b"unknown legacy owner"


def test_bank_metadata_only_pdf_repeats_are_held_and_not_counted(workspace):
    import pymupdf
    from apps.engine.db import ExtractedRow, StoredFile, get_session
    from apps.engine.preflight import load_report

    _, source = workspace
    variants = [source.parent / f"copy-{i}.pdf" for i in range(3)]
    with pymupdf.open(source) as pdf:
        for i, variant in enumerate(variants):
            pdf.set_metadata({"title": f"Different metadata {i}"})
            variant.write_bytes(pdf.tobytes())
    assert len({hashlib.sha256(p.read_bytes()).digest() for p in variants}) == 3
    pid = create_period(create_client("Metadata repeat test")["id"], "Jul 2026")["id"]
    ingest_paths(start_job(pid)["id"], [str(path) for path in variants])

    with get_session() as session:
        stored = session.query(StoredFile).filter_by(period_id=pid).order_by(StoredFile.id).all()
        assert len(stored) == 3
        assert [f.parse_reason_code for f in stored[1:]] == ["repeat_bank_pdf"] * 2
        assert all(f.storage_key for f in stored)
        assert session.query(ExtractedRow).filter_by(period_id=pid, kind="bank").count() == 3
    workbook = load_workbook(open_pack_path(pid, "bank"), data_only=True)
    try:
        transactions = list(workbook["Transactions"].values)[1:]
        assert len(transactions) == 3
        assert sum(row[4] or 0 for row in transactions) == 18000
    finally:
        workbook.close()
    finding = next(i for i in load_report(pid).issues if i.code == "repeat_bank_pdf")
    assert finding.count == 2
    assert {sample.file for sample in finding.samples} == {p.name for p in variants[1:]}


def test_identical_bank_amounts_in_different_pdf_accounts_are_not_held(workspace):
    from apps.engine.db import ExtractedRow, StoredFile, get_session

    _, source = workspace
    other = source.with_name("HDFC_same_rows_other_account.pdf")
    other.write_bytes(source.read_bytes().replace(b"50100123456789", b"50100123456790"))
    assert source.read_bytes() != other.read_bytes()
    pid = create_period(create_client("Distinct accounts test")["id"], "Jul 2026")["id"]
    ingest_paths(start_job(pid)["id"], [str(source), str(other)])
    with get_session() as session:
        stored = session.query(StoredFile).filter_by(period_id=pid).all()
        assert len(stored) == 2
        assert all(f.parse_reason_code != "repeat_bank_pdf" for f in stored)
        assert session.query(ExtractedRow).filter_by(period_id=pid, kind="bank").count() == 6
