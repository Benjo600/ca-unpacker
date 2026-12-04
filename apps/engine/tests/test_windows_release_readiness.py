"""Synthetic release fixtures. No client documents or network services."""
from __future__ import annotations

import io
import os
import subprocess
import tempfile

import pytest
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.pdfgen import canvas

from apps.engine import ocr, pdf_extract, safety

SECRET = "synthetic-test-password"
TOKEN = "Verification amount 5271.39"


def _text_pdf() -> bytes:
    buffer = io.BytesIO()
    doc = canvas.Canvas(buffer, pagesize=(612, 792))
    doc.drawString(72, 720, "Synthetic accounting document")
    doc.drawString(72, 690, TOKEN)
    doc.save()
    return buffer.getvalue()


def _encrypt(path, original):
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(original)).pages:
        writer.add_page(page)
    writer.encrypt(SECRET)
    with path.open("wb") as handle:
        writer.write(handle)


def test_password_routing_and_no_unlocked_disk_copy(tmp_path, monkeypatch):
    plain = tmp_path / "native.pdf"
    plain.write_bytes(_text_pdf())
    locked = tmp_path / "locked.pdf"
    _encrypt(locked, plain.read_bytes())

    assert pdf_extract.extract_pdf(locked).pdf_type == "encrypted"
    assert pdf_extract.extract_pdf(locked, "wrong").pdf_type == "encrypted"
    before = locked.read_bytes()
    expected = pdf_extract.extract_pdf(plain)

    def no_temp(*args, **kwargs):
        pytest.fail("Encrypted PDF extraction must not create an unlocked temp file.")

    monkeypatch.setattr(tempfile, "mkstemp", no_temp)
    unlocked = pdf_extract.extract_pdf(locked, SECRET)
    assert unlocked.page_count == expected.page_count == 1
    assert TOKEN in unlocked.pages[0].text
    assert TOKEN in expected.pages[0].text
    assert locked.read_bytes() == before


def test_ocr_of_encrypted_page_receives_png_bytes_without_disk(tmp_path, monkeypatch):
    raster = io.BytesIO()
    Image.new("RGB", (400, 300), "white").save(raster, "PNG")
    original = io.BytesIO()
    doc = canvas.Canvas(original, pagesize=(400, 300))
    from reportlab.lib.utils import ImageReader

    doc.drawImage(ImageReader(raster), 0, 0, width=400, height=300)
    doc.save()
    locked = tmp_path / "scan.pdf"
    _encrypt(locked, original.getvalue())

    def no_temp(*args, **kwargs):
        pytest.fail("PDF OCR should keep rendered pages off disk.")

    def recognise(image, *args):
        assert isinstance(image, bytes) and image.startswith(b"\x89PNG\r\n\x1a\n")
        return [(1.0, 2.0, 30.0, 8.0, TOKEN, 0.99)], "test-ocr"

    monkeypatch.setattr(tempfile, "mkstemp", no_temp)
    monkeypatch.setattr(tempfile, "TemporaryDirectory", no_temp)
    monkeypatch.setattr(ocr, "ocr_available", lambda: True)
    monkeypatch.setattr(ocr, "_rapidocr_words", recognise)
    result = pdf_extract.extract_pdf(locked, SECRET)
    assert result.page_count == 1
    assert TOKEN in result.pages[0].text
    assert result.page_methods[1] == "test-ocr"


def test_tesseract_reads_in_memory_when_available():
    if ocr.find_tesseract() is None:
        pytest.skip("Tesseract is optional")
    buffer = io.BytesIO()
    image = Image.new("RGB", (950, 140), "white")
    ImageDraw.Draw(image).text((40, 35), TOKEN, font=ImageFont.load_default(size=50), fill="black")
    image.save(buffer, "PNG")
    words, engine = ocr._tesseract_words(buffer.getvalue(), 950, 140, 1)
    assert engine == "tesseract"
    assert "5271.39" in [word[4] for word in words]


def _folder_link(link, target):
    if os.name == "nt":
        result = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
        if result.returncode:
            pytest.fail("Could not create a local Windows test junction")
    else:
        link.symlink_to(target, target_is_directory=True)


@pytest.mark.parametrize("stage", ["snapshot", "restore"])
def test_backups_reject_folder_redirection_without_changing_live_copy(tmp_path, monkeypatch, stage):
    library = tmp_path / "library"
    monkeypatch.setattr(safety, "get_library_path", lambda: library)
    live = tmp_path / "export"
    live.mkdir()
    original = live / "synthetic.xlsx"
    original.write_bytes(b"live pack content")
    other = tmp_path / "other"
    other.mkdir()
    if stage == "snapshot":
        _folder_link(live / "redirect", other)
        with pytest.raises(ValueError, match="linked"):
            safety.snapshot(live, purge_first=False)
        assert not safety.list_snapshots()
    else:
        backup = safety.snapshot(live, purge_first=False)
        saved = safety.snapshots_root() / backup["id"] / safety.CONTENT_DIR_NAME
        _folder_link(saved / "redirect", other)
        with pytest.raises(ValueError, match="linked"):
            safety.restore_snapshot(backup["id"], live, protect_current=False)
        assert sorted(p.name for p in live.iterdir()) == [original.name]
    assert original.read_bytes() == b"live pack content"
    assert not list(tmp_path.glob(".ca_unpacker_restore_*"))


def test_user_output_folder_probe_does_not_overwrite_existing_files(tmp_path, monkeypatch):
    from apps.engine import settings

    monkeypatch.setattr(settings, "save_settings", lambda value: None)
    existing = tmp_path / ".ca_unpacker_write_test"
    existing.write_bytes(b"user data")
    assert settings.set_output_root(str(tmp_path)) == tmp_path
    assert existing.read_bytes() == b"user data"
    assert list(tmp_path.iterdir()) == [existing]
    with pytest.raises(ValueError, match="Choose a folder"):
        settings.set_output_root(" ")


def test_review_preview_keeps_pending_middle_rows_and_counts_hidden_flags():
    from apps.engine.pipeline import _sample_review_rows

    rows = [{"row_id": i} for i in range(25)]
    rows[10]["flags"] = ["check_amount"]
    rows[11]["approval"] = "pending"
    rows[12]["validation_flags"] = ["check_date"]
    result, count, hidden = _sample_review_rows(rows, 1)
    assert [row["row_id"] for row in result] == [10, 11]
    assert (count, hidden) == (3, 1)
    result, count, hidden = _sample_review_rows(rows[:7], 4)
    assert result == rows[:7]
    assert (count, hidden) == (0, 0)
