"""Source review must work independently of whether OCR returned any rows."""

import pytest
from PIL import Image
from pypdf import PdfWriter

from apps.desktop.app import DesktopApi
from apps.engine import ocr
from apps.engine.clients import create_client
from apps.engine.db import reset_engine
from apps.engine.dump import ingest_paths, list_period_files, start_job
from apps.engine.pdf_extract import ExtractedPdf
from apps.engine.periods import create_period
from apps.engine.preview import source_file_path
from apps.engine.tests.test_stage3_bank import write_hdfc


@pytest.fixture
def office_period(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "library"))
    reset_engine()
    try:
        yield create_period(create_client("Synthetic review")["id"], "Jul 2026")["id"]
    finally:
        reset_engine()


def _import_review_source(period_id, original, reason):
    original_bytes = original.read_bytes()
    job = ingest_paths(start_job(period_id)["id"], [str(original)])
    assert job["status"] == "done_with_warnings"
    item, = list_period_files(period_id)
    assert item["original_name"] == original.name
    assert item["needs_review"] and item["parse_reason_code"] == reason
    # Prove the source link reads the retained library copy, not the dropped file.
    original.unlink()
    stored = source_file_path(item["id"])
    assert stored is not None and stored.read_bytes() == original_bytes
    return item, stored


def test_blurry_raster_with_pdf_extension_previews_from_its_review_entry(office_period, tmp_path, monkeypatch):
    source = tmp_path / "scan.pdf"
    Image.new("RGB", (40, 25), "#dedede").save(source, format="PNG")
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "ocr_image_page", lambda *args, **kwargs: ([], [], "none"))
    item, _ = _import_review_source(office_period, source, "low_quality_image")

    api = DesktopApi()
    preview = api.get_file_preview(item["id"])
    assert preview["ok"] and preview["preview_type"] == "image", preview
    assert preview["image"]["width"] == 40
    # Do not loosen the extension checks for handing files to the OS.
    assert not api.open_source_file(item["id"])["ok"]


def test_mixed_pdf_preserves_preview_of_page_that_ocr_could_not_read(office_period, tmp_path, monkeypatch):
    scanned = tmp_path / "image-page.pdf"
    Image.new("RGB", (180, 100), "#dedede").save(scanned, format="PDF")
    source = tmp_path / "mixed_statement.pdf"
    writer = PdfWriter()
    writer.append(write_hdfc(tmp_path))
    writer.append(scanned)
    with source.open("wb") as handle:
        writer.write(handle)

    def failed_ocr(_path, wanted, **_kwargs):
        assert wanted == [2]
        return ExtractedPdf(pdf_type="scanned", page_count=2)

    monkeypatch.setattr(ocr, "ocr_pdf_pages", failed_ocr)
    item, _ = _import_review_source(office_period, source, "incomplete_page_coverage")

    preview = DesktopApi().get_file_preview(item["id"], 2)
    assert preview["ok"] and preview["preview_type"] == "pdf", preview
    assert (preview["page"], preview["page_count"]) == (2, 2)
    assert preview["image"]["data_url"].startswith("data:image/")


def test_corrupt_image_remains_linked_when_it_cannot_render(office_period, tmp_path, monkeypatch):
    source = tmp_path / "corrupt.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n")
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    item, stored = _import_review_source(office_period, source, "image_unreadable")

    api = DesktopApi()
    preview = api.get_file_preview(item["id"])
    assert not preview["ok"] and preview["reason"] == "unreadable"
    opened = []
    monkeypatch.setattr("apps.desktop.app._open_path", opened.append)
    assert api.open_source_file(item["id"])["ok"]
    assert opened == [str(stored)]
