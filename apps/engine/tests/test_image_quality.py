"""Standalone images: verified clean rows in, unreliable rows out."""

from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image, ImageDraw, ImageFont

from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.dump import ingest_paths, list_period_files, start_job
from apps.engine.ocr import _image_quality_issue, ocr_available, ocr_image_page
from apps.engine.pdf_extract import WordBox
from apps.engine.periods import create_period
from apps.engine.pipeline import get_period_pack


def _boxes(values: list[tuple[str, float]]) -> list[WordBox]:
    return [WordBox(1, token, i * 40, 50, 30, 10, conf) for i, (token, conf) in enumerate(values)]


def test_clear_words_are_not_rejected_just_because_the_crop_is_small():
    words = _boxes([(w, .96) for w in "TAX INVOICE GSTIN TOTAL 100.00".split()])
    assert _image_quality_issue(210, 145, words) is None


@pytest.mark.parametrize(
    "dimensions,values",
    [
        ((1600, 900), []),
        ((150, 60), [("Garbled", .91)]),
        ((1600, 900), [("TOTAL", .44), ("100.00", .49), ("INVOICE", .47)]),
        ((1600, 900), [("TOTAL", .94), ("98·000.00", .98)]),
    ],
)
def test_unreliable_ocr_cannot_pass_the_image_quality_gate(dimensions, values):
    assert _image_quality_issue(*dimensions, _boxes(values)) == "low_quality_image"


def test_weak_rapidocr_uses_better_alternate_but_not_a_fragment(tmp_path):
    image = tmp_path / "image.png"
    low = [(i * 40, 50, 30, 10, token, .50) for i, token in enumerate("TAX INVOICE TOTAL 123.00 PENDING".split())]
    high = [(x, y, w, h, "129.00" if token == "123.00" else token, .96) for x, y, w, h, token, _ in low]
    for alternate, expected in ((high, "tesseract"), (high[:2], "rapidocr")):
        with (
            patch("apps.engine.ocr._variant_sequence_for", return_value=[("original", image)]),
            patch("apps.engine.ocr._rapidocr_words", return_value=(low, "rapidocr")),
            patch("apps.engine.ocr._tesseract_words", return_value=(alternate, "tesseract")) as fallback,
        ):
            _, words, engine = ocr_image_page(image, 1, 1000, 800, 1, try_alternate_engine=True)
        fallback.assert_called_once()
        assert engine == expected
        assert words[3].text == ("129.00" if expected == "tesseract" else "123.00")


@pytest.fixture
def period(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    reset_engine()
    try:
        yield create_period(create_client("OCR synthetic")["id"], "Jul 2026")["id"]
    finally:
        reset_engine()


def test_recognised_low_quality_image_is_reviewed_before_any_rows_are_parsed(period, tmp_path):
    from apps.engine.classifier import Classification
    from apps.engine.pdf_extract import ExtractedPdf

    source = tmp_path / "invoice.png"
    Image.new("RGB", (100, 60), "white").save(source)
    with (
        patch("apps.engine.dump.classify_path", return_value=Classification("invoice", .9, "invoice")),
        patch("apps.engine.ocr.extract_image", return_value=ExtractedPdf(
            pdf_type="image_based", page_count=1, image_review_code="low_quality_image"
        )),
        patch("apps.engine.pipeline._dispatch_stored") as dispatch,
    ):
        result = ingest_paths(start_job(period)["id"], [str(source)])
    dispatch.assert_not_called()
    assert result["status"] == "done_with_warnings"
    file = list_period_files(period)[0]
    assert file["kind"] == "invoice"
    assert file["parse_outcome"] == "needs_review"
    assert file["parse_reason_code"] == "low_quality_image"
    assert file["parse_row_count"] == 0
    assert "Low-quality image" in file["parse_reason_message"]


def test_real_ocr_keeps_clean_bank_photo_and_flags_degraded_copy(period, tmp_path):
    if not ocr_available():
        pytest.skip("No local OCR engine installed")

    # One hand-graded ledger: withdrawals 2,500 and 1,000, deposit 18,000.
    image = Image.new("RGB", (1500, 1000), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)
    for index, line in enumerate((
        "HDFC Bank Account Statement",
        "Account Number 50100123456789",
        "IFSC HDFC0001234",
        "Opening Balance 150000.00",
        "01/07/2026 UPI Merchant Withdrawal 2500.00 147500.00",
        "03/07/2026 NEFT Inward Deposit 18000.00 165500.00",
        "05/07/2026 Cheque Withdrawal 1000.00 164500.00",
        "Closing Balance 164500.00",
    )):
        draw.text((40, 32 + 112 * index), line, font=font, fill="black")
    clean = tmp_path / "HDFC_Statement_clean.jpg"
    degraded = tmp_path / "HDFC_Statement_blurry.png"
    image.save(clean, quality=93)
    image.resize((65, 42), Image.Resampling.BILINEAR).save(degraded)

    result = ingest_paths(start_job(period)["id"], [str(clean), str(degraded)])
    assert result["status"] == "done_with_warnings", result
    files = {file["original_name"]: file for file in list_period_files(period)}
    assert files[clean.name]["parse_outcome"] == "processed", files[clean.name]
    assert files[clean.name]["parse_row_count"] == 3
    assert files[degraded.name]["parse_reason_code"] == "low_quality_image", files[degraded.name]
    assert files[degraded.name]["parse_row_count"] == 0

    pack = get_period_pack(period)
    # Some OCR engines miss the printed NEFT deposit and infer its amount
    # from the balance gap. The inferred row can even carry the next row's
    # date, so never treat an arithmetically balanced draft as proof.
    from apps.engine.pipeline import get_period_preview
    bank_file = next(group for group in get_period_preview(period)["files"] if group["kind"] == "bank")
    inferred = [row for row in bank_file["preview"] if row.get("needs_approval")]
    assert pack["all_match"] is (not inferred)
    assert pack["files"][0]["withheld_row_count"] == len(inferred)
    from openpyxl import load_workbook

    outputs = {item["key"]: item for item in pack["outputs"]}
    bank = load_workbook(Path(outputs["bank"]["path"]), read_only=True, data_only=True)
    try:
        rows = list(bank["Transactions"].values)
        header = list(rows[0])
        assert sum((line[header.index("Debit")] or 0) for line in rows[1:]) == 3500
        credit_total = sum((line[header.index("Credit")] or 0) for line in rows[1:])
        if inferred:
            assert len(inferred) == 1 and inferred[0]["credit"] == 18000
            assert credit_total == 0
            assert pack["files"][0]["computed_closing"] == 146500
            assert any(name.startswith("Approve ") for name in bank.sheetnames)
        else:
            assert credit_total == 18000
            assert pack["files"][0]["computed_closing"] == 164500
            deposit = next(line for line in rows[1:] if line[header.index("Credit")] == 18000)
            assert str(deposit[header.index("Date")]).startswith("2026-07-03")
    finally:
        bank.close()


def test_real_ocr_imports_readable_invoice_image_with_known_totals(period, tmp_path):
    if not ocr_available():
        pytest.skip("No local OCR engine installed")

    from apps.engine.benchmarks.synth import INVOICE_TRUTH, make_scanned_invoice
    from apps.engine.pipeline import get_period_preview

    path = make_scanned_invoice(tmp_path / "Invoice_Clear.png")
    result = ingest_paths(start_job(period)["id"], [str(path)])
    file = list_period_files(period)[0]
    assert file["parse_outcome"] == "processed", (result["status"], file)

    extracted = get_period_preview(period)["files"]
    records = next(group["preview"] for group in extracted if group["kind"] == "invoice")
    header = next(row for row in records if row.get("invoice_value") is not None)
    assert header["invoice_number"] == INVOICE_TRUTH["invoice_number"]
    assert header["taxable_value"] == float(INVOICE_TRUTH["taxable_value"])
    assert header["invoice_value"] == float(INVOICE_TRUTH["invoice_value"])


@pytest.mark.parametrize(
    "code",
    ["image_unreadable", "image_ocr_unavailable", "image_ocr_failed"],
)
def test_other_image_failures_are_not_mislabelled_as_low_quality(code):
    from apps.engine.outcomes import FileOutcome, image_review_outcome

    outcome = image_review_outcome(code)
    assert outcome and outcome.outcome is FileOutcome.NEEDS_REVIEW
    assert "low-quality" not in outcome.reason_message.lower()


def test_corrupt_scan_is_flagged_and_absent_from_export(period, tmp_path, monkeypatch):
    from openpyxl import load_workbook

    from apps.engine.tests.test_stage3_bank import write_hdfc

    clean = write_hdfc(tmp_path)
    broken = tmp_path / "HDFC_Statement_corrupt_scan.png"
    # Valid image signature, deliberately incomplete image content.
    broken.write_bytes(b"\x89PNG\r\n\x1a\n")
    # Ensure this checks the inability to open the image, even on a machine
    # without an OCR engine. Pillow still opens the actual fixture.
    monkeypatch.setattr("apps.engine.ocr.ocr_available", lambda: True)

    result = ingest_paths(start_job(period)["id"], [str(broken), str(clean)])
    assert result["status"] == "done_with_warnings"
    files = {file["original_name"]: file for file in list_period_files(period)}
    assert files[broken.name]["parse_outcome"] == "needs_review"
    assert files[broken.name]["parse_reason_code"] == "image_unreadable"
    assert files[broken.name]["parse_row_count"] == 0
    assert files[clean.name]["parse_outcome"] == "processed"

    pack = get_period_pack(period)
    assert [file["filename"] for file in pack["files"]] == [clean.name]
    bank_path = next(file["path"] for file in pack["outputs"] if file["key"] == "bank")
    workbook = load_workbook(bank_path, read_only=True, data_only=True)
    try:
        header, *rows = workbook["Transactions"].values
        assert len(rows) == 3
        assert sum(row[header.index("Debit")] or 0 for row in rows) == 3500
        assert sum(row[header.index("Credit")] or 0 for row in rows) == 18000
    finally:
        workbook.close()
