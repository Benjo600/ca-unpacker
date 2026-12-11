"""Exact contributors to the existing expense-head totals."""

import hashlib
from pathlib import Path

from openpyxl import load_workbook

from apps.engine.pack.gstr_export_evidence import source_reference
from apps.engine.pack.treatment_xlsx import write_treatment_workbook
from apps.engine.tests.fixtures_invoice_layouts import lines_at, write_pdf
from apps.engine.tests.test_treatment import make_profile
from apps.engine.treatment import evaluate_treatment


def test_expense_sources_match_real_assignment_not_samples_or_purchase_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    # "rent" and "court" match different heads. The first head wins.
    items = [{"description": "Court rent", "amount": 2} for _ in range(5)]
    items += [{"description": "Clerk", "amount": 7}, {"description": "Widgets", "amount": 11}]
    purchases = [{"description": "Court", "amount": 999}]
    profile = make_profile()
    refs = {id(row): source_reference(3, "a" * 64, position)
            for position, row in enumerate(items, start=1) if position != 3}
    args = dict(profile=profile, line_item_rows=items, purchase_rows=purchases)
    sources = []
    report = evaluate_treatment(**args, resolve_source_row=lambda row: refs.get(id(row)),
                                expense_head_sources=sources)
    assert report == evaluate_treatment(**args)
    assert [(head["head"], head["count"], head["amount"]) for head in report["expense_heads"]] == [
        ("Court and filing fees", 5, 10.0), ("Clerk and junior salary", 1, 7.0),
    ]
    assert report["unmapped"]["amount"] == 11.0
    assert len(report["expense_heads"][0]["samples"]) == 4
    assert sources == [
        [refs.get(id(row)) for row in items[:5]], [refs[id(items[5])]], [refs[id(items[6])]],
    ]

    fallback = []
    purchase_ref = source_reference(4, "b" * 64, 1)
    evaluate_treatment(profile=profile, purchase_rows=purchases,
                       resolve_source_row=lambda row: purchase_ref if row is purchases[0] else None,
                       expense_head_sources=fallback)
    assert fallback == [[purchase_ref]]

    workbook = tmp_path / "treatment.xlsx"
    write_treatment_workbook(workbook, report, expense_head_sources=sources)
    with workbook.open("rb") as stream:
        book = load_workbook(stream)
        sheet = book["Expense heads"]
        evidence = book["Evidence Sources"]
        assert "exact source unavailable" in evidence["B4"].value
        assert [evidence[f"{col}4"].value for col in "CDE"] == [None, None, None]
        assert [sheet[f"A{row}"].hyperlink.location for row in (2, 3, 4)] == [
            "'Evidence Sources'!A2", "'Evidence Sources'!A7", "'Evidence Sources'!A8",
        ]
        book.close()


def test_intake_links_all_expense_contributors_across_same_name_invoices(tmp_path, monkeypatch):
    from apps.engine.clients import create_client
    from apps.engine.db import StoredFile, get_session, reset_engine
    from apps.engine.dump import ingest_paths, start_job
    from apps.engine.firm import save_firm
    from apps.engine.periods import create_period
    from apps.engine.pipeline import get_period_pack

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    try:
        paths = []
        for n in (1, 2):
            lines = [
                "TAX INVOICE", f"Invoice No EXP/00{n}", f"Invoice Date 0{n}/07/2026",
                "Supplier Example Vendor", "Supplier GSTIN 27AAPFU0939F1ZV",
                "Description Qty Rate Taxable Amount",
                "Court rent A 1 100.00 100.00 118.00",
                "Court rent B 1 200.00 200.00 236.00",
                "Court rent C 1 300.00 300.00 354.00",
                "Widgets 1 100.00 100.00 118.00",
                "Taxable value 700.00", "CGST 63.00  SGST 63.00", "Invoice value 826.00",
            ]
            paths.append(write_pdf(tmp_path / str(n) / "Invoice same.pdf", [lines_at(lines)]))
        save_firm("Synthetic sources")
        client = create_client("Fixture firm", profile={
            "profession_key": "lawyer", "entity_type": "proprietorship", "gst_registered": True,
        })
        period = create_period(client["id"], "Jul 2026")
        ingest_paths(start_job(period["id"])["id"], list(map(str, paths)))
        pack = get_period_pack(period["id"])
        assert pack and not pack.get("blocked")
        treatment = pack["treatment"]
        assert [(head["head"], head["count"], head["amount"]) for head in treatment["expense_heads"]] == [
            ("Court and filing fees", 6, 1416.0),
        ]
        assert (treatment["unmapped"]["count"], treatment["unmapped"]["amount"]) == (2, 236.0)
        with get_session() as session:
            stored = {row.content_sha256: row.id for row in session.query(StoredFile)
                      .filter_by(period_id=period["id"])}
        digests = {hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
        assert set(stored) == digests
        output = next(item for item in pack["outputs"] if item["key"] == "treatment")
        with Path(output["path"]).open("rb") as stream:
            book = load_workbook(stream)
            sheet, evidence = book["Expense heads"], book["Evidence Sources"]
            assert [list(row[:3]) for row in sheet.values][1:] == [
                ["Court and filing fees", 6, 1416], ["Not matched to a suggested head", 2, 236],
            ]
            for excel_row, positions in ((2, range(1, 4)), (3, (4,))):
                rows = [row for row in evidence.iter_rows(min_row=2)
                        if row[0].hyperlink.location == f"'Expense heads'!A{excel_row}"]
                expected = {(stored[digest], digest, pos) for digest in digests for pos in positions}
                assert len(rows) == len(expected)
                assert {(row[2].value, row[3].value, row[4].value) for row in rows} == expected
                assert all(row[0].hyperlink.target is None for row in rows)
                assert all("contributor" in row[1].value.lower() for row in rows)
                link = sheet[f"A{excel_row}"].hyperlink
                assert link.location == f"'Evidence Sources'!A{rows[0][0].row}"
                assert link.target is None
            book.close()
    finally:
        reset_engine()


def test_contributors_link_to_the_correct_evidence_page(tmp_path, monkeypatch):
    import pytest

    from apps.engine.pack import source_evidence_xlsx, treatment_xlsx

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(source_evidence_xlsx, "MAX_EVIDENCE_DATA_ROWS", 2)
    monkeypatch.setattr(treatment_xlsx, "MAX_EVIDENCE_DATA_ROWS", 2)
    rows = [{"description": "Court", "amount": 1}, {"description": "Court", "amount": 2},
            {"description": "Widgets", "amount": 3}]
    treatment = evaluate_treatment(profile=make_profile(), line_item_rows=rows)
    path = tmp_path / "treatment.xlsx"
    source = source_reference(8, "a" * 64, 1)
    with pytest.raises(ValueError, match="every counted contributor"):
        write_treatment_workbook(path, treatment, expense_head_sources=[[source], [None]])
    assert not path.exists()
    write_treatment_workbook(path, treatment, expense_head_sources=[[source, None], [None]])
    with path.open("rb") as stream:
        book = load_workbook(stream)
        assert book["Expense heads"]["A3"].hyperlink.location == "'Evidence Sources 2'!A2"
        assert book["Evidence Sources 2"]["A2"].hyperlink.location == "'Expense heads'!A3"
        book.close()
