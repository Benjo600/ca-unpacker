"""Needs Review evidence follows retained catalog records, not filenames."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from openpyxl import load_workbook

from apps.engine.db import reset_engine


@pytest.fixture
def library(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    reset_engine()
    yield tmp_path
    reset_engine()


def test_normal_intake_keeps_same_name_review_workbook_sources_distinct(library):
    from apps.engine.clients import create_client
    from apps.engine.db import StoredFile, get_session
    from apps.engine.dump import ingest_paths, start_job
    from apps.engine.firm import save_firm
    from apps.engine.periods import create_period
    from apps.engine.pipeline import get_period_pack
    from apps.engine.tests.dump_paths import TALLY_XML

    source_paths = []
    for folder, contents in (("jan", b"synthetic unreadable A"), ("feb", b"synthetic unreadable B")):
        directory = library / folder
        directory.mkdir()
        path = directory / "Office 'copy'.png"
        path.write_bytes(contents)
        source_paths.append(path)
    save_firm("Synthetic review firm")
    client = create_client("Synthetic client")
    period = create_period(client["id"], "Jul 2026")
    ingest_paths(start_job(period["id"])["id"], [str(TALLY_XML), *map(str, source_paths)])
    pack = get_period_pack(period["id"])
    assert pack and not pack.get("blocked")
    output = next(item for item in pack["outputs"] if item["key"] == "needs_review")
    assert output["rows"] == 2
    expected_digests = {hashlib.sha256(path.read_bytes()).hexdigest() for path in source_paths}
    with get_session() as session:
        stored = [(row.id, row.content_sha256) for row in session.query(StoredFile)
                  .filter_by(period_id=period["id"], original_name=source_paths[0].name)
                  .order_by(StoredFile.id)]
    assert {digest for _, digest in stored} == expected_digests
    assert len(stored) == 2
    with Path(output["path"]).open("rb") as stream:
        book = load_workbook(stream)
        display = book["Needs review"]
        evidence = book["Evidence Sources"]
        assert [cell.value for cell in display[1]] == ["File", "Detected type", "Status", "Reason"]
        assert [(row[2].value, row[3].value) for row in evidence[2:3]] == stored
        for n in (2, 3):
            cell = display[f"A{n}"]
            assert cell.value == source_paths[0].name
            assert cell.hyperlink.location == f"'Evidence Sources'!A{n}"
            assert cell.hyperlink.target is None
            assert evidence[f"A{n}"].hyperlink.location == f"'Needs review'!A{n}"
            assert evidence[f"A{n}"].hyperlink.target is None
            assert evidence[f"E{n}"].value is None
        book.close()


def test_unavailable_original_and_missing_legacy_digest_are_not_invented(library):
    from apps.engine.pack.gstr_export_evidence import source_reference
    from apps.engine.pack.table_xlsx import write_table

    output = library / "Needs_Review.xlsx"
    rows = [{"file": "Unavailable.pdf"}, {"file": "Legacy.pdf"}]
    write_table(output, "Needs review", rows, [("File", "file")],
                file_source_refs=[None, source_reference(721, None, None)])
    with output.open("rb") as stream:
        book = load_workbook(stream)
        display = book["Needs review"]
        evidence = book["Evidence Sources"]
        assert display["A2"].hyperlink is None
        assert (evidence["C2"].value, evidence["D2"].value) == (None, None)
        assert "original not retained" in evidence["B2"].value
        assert (evidence["C3"].value, evidence["D3"].value) == (721, None)
        assert "local ID only" in evidence["B3"].value
        assert display["A3"].hyperlink.location == "'Evidence Sources'!A3"
        book.close()


def test_review_links_round_trip_across_evidence_pages(library, monkeypatch):
    from apps.engine.pack import source_evidence_xlsx
    from apps.engine.pack.gstr_export_evidence import source_reference
    from apps.engine.pack.table_xlsx import write_table

    monkeypatch.setattr(source_evidence_xlsx, "MAX_EVIDENCE_DATA_ROWS", 2)
    output = library / "Paged_Review.xlsx"
    refs = [source_reference(91, "a" * 64, None), None, source_reference(92, "b" * 64, None)]
    write_table(output, "Needs review", [{"file": "Same.pdf"}] * 3,
                [("File", "file")], file_source_refs=refs)
    with output.open("rb") as stream:
        book = load_workbook(stream)
        review = book["Needs review"]
        assert review["A2"].hyperlink.location == "'Evidence Sources'!A2"
        assert review["A3"].hyperlink is None
        assert review["A4"].hyperlink.location == "'Evidence Sources 2'!A2"
        later = book["Evidence Sources 2"]
        assert (later["C2"].value, later["D2"].value) == (92, "b" * 64)
        assert later["A2"].hyperlink.location == "'Needs review'!A4"
        assert later["A2"].hyperlink.target is None
        book.close()
