"""Local Treatment sample evidence without changing accounting results."""

from __future__ import annotations

import hashlib
from pathlib import Path

from openpyxl import load_workbook

from apps.engine.pack.gstr_export_evidence import source_reference
from apps.engine.pack.treatment_xlsx import write_treatment_workbook
from apps.engine.tests.test_treatment import bank_payment, make_profile
from apps.engine.treatment import evaluate_treatment


def test_transformed_flags_keep_trusted_sample_identity_not_display_text(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    first = bank_payment(75000, "PROFESSIONAL FEES SERVER")
    second = bank_payment(78000, "PROFESSIONAL FEES COMPUTER", date="2026-07-07")
    first["source"] = second["source"] = "Same 'display'.pdf"
    second["source_ref"] = source_reference(999, "e" * 64, 99)
    args = {"profile": make_profile(), "bank_rows": [first, second]}
    sources = []
    result = evaluate_treatment(
        **args, sample_sources=sources, resolve_source_row=lambda row: (
            source_reference(17, "a" * 64, 3) if row is first else None
        ),
    )
    assert result == evaluate_treatment(**args)
    indexed = {flag["code"]: refs for flag, refs in zip(result["flags"], sources)}
    for code in ("capital_candidates", "tds_194j"):
        assert indexed[code] == [source_reference(17, "a" * 64, 3), None]

    path = tmp_path / "Treatment_Review.xlsx"
    write_treatment_workbook(path, result, sample_sources=sources)
    with path.open("rb") as stream:
        book = load_workbook(stream)
        sheet, evidence = book["Treatment notes"], book["Evidence Sources"]
        rows = list(evidence.iter_rows(min_row=2))
        assert len(rows) == 4
        assert [(row[2].value, row[3].value, row[4].value) for row in rows] == [
            (17, "a" * 64, 3), (None, None, None),
        ] * 2
        for i, row in enumerate(rows, start=2):
            link = row[0].hyperlink
            assert link.target is None
            target = int(link.location.rsplit("A", 1)[-1])
            if i % 2 == 0:
                assert sheet[f"C{target}"].hyperlink.location == f"'Evidence Sources'!A{i}"
                assert sheet[f"C{target}"].hyperlink.target is None
            else:
                assert "exact source unavailable" in row[1].value
        book.close()


def test_normal_intake_treatment_workbook_traces_two_same_name_statements(tmp_path, monkeypatch):
    from apps.engine.clients import create_client
    from apps.engine.db import StoredFile, get_session, reset_engine
    from apps.engine.dump import ingest_paths, start_job
    from apps.engine.firm import save_firm
    from apps.engine.periods import create_period
    from apps.engine.pipeline import get_period_pack
    from make_test_dump import pdf_with_text

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    try:
        paths = []
        for n, amount in enumerate((75000, 78000), start=1):
            folder = tmp_path / str(n)
            folder.mkdir()
            path = folder / "Statement 'copy'.pdf"
            path.write_bytes(pdf_with_text([
                "HDFC Bank Statement",
                f"Account Number 5091002345678{n}",
                "IFSC HDFC0001234",
                "Opening Balance 100,000.00",
                f"0{n}/07/2026 NEFT DR PROFESSIONAL FEES SERVER {amount:,.2f} 0.00 {100000-amount:,.2f}",
                f"Closing Balance {100000-amount:,.2f}",
            ]))
            paths.append(path)
        save_firm("Synthetic sources")
        client = create_client("Fixture firm", profile={"profession_key": "lawyer",
                                                         "entity_type": "proprietorship"})
        period = create_period(client["id"], "Jul 2026")
        ingest_paths(start_job(period["id"])["id"], list(map(str, paths)))
        pack = get_period_pack(period["id"])
        assert pack and not pack.get("blocked")
        tds = next(flag for flag in pack["treatment"]["flags"] if flag["code"] == "tds_194j")
        assert tds["observed"]["total"] == 153000
        assert tds["observed"]["count"] == 2
        with get_session() as session:
            stored = {row.content_sha256: row.id for row in session.query(StoredFile)
                      .filter_by(period_id=period["id"])}
        digests = {hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}
        assert set(stored) == digests
        output = next(item for item in pack["outputs"] if item["key"] == "treatment")
        with Path(output["path"]).open("rb") as stream:
            book = load_workbook(stream)
            evidence = book["Evidence Sources"]
            notes = book["Treatment notes"]
            target = next(row[0].row for row in notes.iter_rows(min_row=2)
                          if "194J" in str(row[2].value))
            rows = [row for row in evidence.iter_rows(min_row=2)
                    if row[0].hyperlink.location == f"'Treatment notes'!A{target}"]
            assert {(row[2].value, row[3].value, row[4].value) for row in rows} == {
                (stored[digest], digest, 1) for digest in digests
            }
            assert all(row[0].hyperlink.target is None for row in rows)
            book.close()
    finally:
        reset_engine()
