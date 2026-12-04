from apps.engine import classifier, ocr, outcomes, pdf_extract
from apps.engine.dump import _safe_name
from apps.engine.pdf_extract import ExtractedPdf, LineBox, PageText


def test_incomplete_ocr_retains_native_text_on_failed_page(monkeypatch, tmp_path):
    native = ExtractedPdf(
        pdf_type="mixed", page_count=2,
        pages=[PageText(1, "old"), PageText(2, "ref 123")],
        lines=[LineBox(2, "ref 123", 0, 0, 1, 1)],
    )
    partial = ExtractedPdf(
        pdf_type="scanned", page_count=2,
        pages=[PageText(1, "reference recovered"), PageText(2, "")],
        lines=[LineBox(1, "reference recovered", 0, 0, 1, 1)],
        page_methods={1: "ocr:example"},
    )
    monkeypatch.setattr(ocr, "ocr_pdf_pages", lambda *_args, **_kwargs: partial)
    merged = pdf_extract._apply_ocr_to_pages(native, tmp_path / "example.pdf", None)
    assert {page.page: page.text for page in merged.pages} == {1: "reference recovered", 2: "ref 123"}
    assert outcomes.has_incomplete_page_coverage({"warnings": merged.warnings})
    result = outcomes.evaluate_file_outcome(
        kind="bank", rows=[{"amount": "10"}], parser_metadata={"warnings": merged.warnings},
    )
    assert result.outcome is outcomes.FileOutcome.NEEDS_REVIEW


def test_raster_type_survives_misleading_extension_and_long_filename(tmp_path):
    name = "Invoice" + "a" * 130 + ".jpg"
    assert _safe_name(name).endswith(".jpg")
    image = tmp_path / "renamed.pdf"
    from PIL import Image

    Image.new("RGB", (20, 20), "white").save(image, format="PNG")
    assert classifier.is_raster_path(image)
    assert classifier.classify_path(image).kind == "unknown"  # Blank image, not a PDF.
    pdf = tmp_path / "renamed.png"
    pdf.write_bytes(b"%PDF-1.4 example")
    assert not classifier.is_raster_path(pdf)
