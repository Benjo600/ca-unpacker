"""Readable and unreadable PDFs must produce different, actionable outcomes."""

from PIL import Image

from make_test_dump import pdf_with_text

from apps.engine import ocr
from apps.engine.classifier import classify_path
from apps.engine.dump import ingest_paths, list_period_files, start_job
from apps.engine.pdf_extract import ExtractedPdf, LineBox, PageText
from apps.engine.pipeline import parse_period_banks

from apps.engine.tests.test_scan_review_source import office_period


def test_corrupt_pdfs_are_retained_for_review_without_exporting_rows(office_period, tmp_path):
    renamed = tmp_path / "incomplete-download.pdf"
    renamed.write_bytes(b"Download did not finish.")
    truncated = tmp_path / "truncated-statement.pdf"
    truncated.write_bytes(b"%PDF-1.7\n")
    readable = tmp_path / "notes.pdf"
    readable.write_bytes(pdf_with_text(["Meeting notes", "Call on Thursday."]))

    job = ingest_paths(
        start_job(office_period)["id"], [str(path) for path in (renamed, truncated, readable)]
    )
    assert job["status"] == "done_with_warnings"
    assert job["run_outcome_counts"] == {
        "processed": 0, "needs_review": 2, "failed": 0, "unclassified": 1
    }

    # A rebuild must preserve the same diagnosis rather than overwriting it.
    parse_period_banks(office_period)
    files = {record["original_name"]: record for record in list_period_files(office_period)}
    for source in (renamed, truncated):
        record = files[source.name]
        assert record["storage_key"]
        assert record["parse_outcome"] == "needs_review"
        assert record["parse_reason_code"] == "pdf_unreadable"
        assert record["parse_row_count"] == 0
        assert "Download or export a new PDF copy" in record["parse_reason_message"]
        assert "No rows from this file were exported." in record["parse_reason_message"]

    assert files[readable.name]["parse_reason_code"] == "unknown_type"
    assert files[readable.name]["parse_outcome"] == "unclassified"


def test_valid_blank_scan_is_read_by_ocr_before_reporting_no_text(office_period, tmp_path, monkeypatch):
    source = tmp_path / "scan.pdf"
    Image.new("RGB", (180, 100), "#dedede").save(source, format="PDF")
    calls = []

    def no_text_from_ocr(_path, wanted, **_kwargs):
        calls.append(wanted)
        return ExtractedPdf(pdf_type="scanned", page_count=1)

    monkeypatch.setattr(ocr, "ocr_pdf_pages", no_text_from_ocr)
    ingest_paths(start_job(office_period)["id"], [str(source)])

    assert calls == [[1]]
    record, = list_period_files(office_period)
    assert record["parse_outcome"] == "needs_review"
    assert record["parse_reason_code"] == "pdf_no_readable_text"
    assert "clearer scan or a searchable PDF" in record["parse_reason_message"]


def test_scan_with_readable_ocr_text_can_still_be_classified(tmp_path, monkeypatch):
    source = tmp_path / "scan.pdf"
    Image.new("RGB", (180, 100), "#dedede").save(source, format="PDF")
    text = "Opening balance 100.00\nWithdrawal 20.00\nClosing balance 80.00"

    def readable_ocr(_path, wanted, **_kwargs):
        assert wanted == [1]
        return ExtractedPdf(
            pdf_type="scanned",
            page_count=1,
            pages=[PageText(page=1, text=text)],
            lines=[LineBox(page=1, text=part, x=0, y=0, width=150, height=12)
                   for part in text.splitlines()],
        )

    monkeypatch.setattr(ocr, "ocr_pdf_pages", readable_ocr)
    result = classify_path(source)
    assert result.kind == "bank"
    assert result.review_code is None

