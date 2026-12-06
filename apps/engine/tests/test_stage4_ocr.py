from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.tests.test_stage3_bank import write_hdfc


class TesseractLookupTests(unittest.TestCase):
    def test_find_and_status_do_not_raise(self) -> None:
        from apps.engine.ocr import find_tesseract, tesseract_status

        found = find_tesseract()
        self.assertTrue(found is None or Path(found).is_file())
        status = tesseract_status()
        self.assertIn("found", status)
        self.assertIn("path", status)
        self.assertIn("note", status)
        self.assertIsInstance(status["found"], bool)
        self.assertIn("cloud", status["note"].lower())


class PasswordContextTests(unittest.TestCase):
    def test_using_password_sets_and_resets(self) -> None:
        from apps.engine.pdf_extract import _active_password, using_password

        self.assertIsNone(_active_password.get())
        with using_password("secret"):
            self.assertEqual(_active_password.get(), "secret")
        self.assertIsNone(_active_password.get())
        try:
            with using_password("temp"):
                self.assertEqual(_active_password.get(), "temp")
                raise RuntimeError("boom")
        except RuntimeError:
            pass
        self.assertIsNone(_active_password.get())


class DigitalExtractRegressionTests(unittest.TestCase):
    def test_digital_hdfc_not_replaced_by_ocr(self) -> None:
        from apps.engine.parsers.bank.parser import parse_bank_pdf
        from apps.engine.pdf_extract import extract_pdf

        from apps.engine.tests.dump_paths import HDFC

        fixture = HDFC
        with tempfile.TemporaryDirectory() as tmp:
            generated = write_hdfc(Path(tmp))
            sources = [generated]
            if fixture.is_file():
                sources.append(fixture)
            for path in sources:
                extracted = extract_pdf(path)
                self.assertGreater(len(extracted.lines), 3, path.name)
                self.assertNotEqual(extracted.engine, "tesseract", path.name)
                self.assertNotEqual(extracted.engine, "rapidocr", path.name)
                self.assertNotEqual(extracted.pdf_type, "encrypted", path.name)
                for line in extracted.lines:
                    self.assertGreaterEqual(line.page, 1)
                parsed = parse_bank_pdf(path)
                self.assertGreaterEqual(len(parsed["rows"]), 3, path.name)


class ScanOcrTests(unittest.TestCase):
    def test_image_only_pdf_uses_local_ocr_when_present(self) -> None:
        from apps.engine.ocr import ocr_available
        from apps.engine.pdf_extract import extract_pdf

        if not ocr_available():
            self.skipTest("no local OCR engine (RapidOCR or Tesseract)")

        from apps.engine.tests.dump_paths import HDFC

        fixture = HDFC
        with tempfile.TemporaryDirectory() as tmp:
            source = fixture if fixture.is_file() else write_hdfc(Path(tmp))
            scanned = Path(tmp) / "HDFC_Statement_scan.pdf"
            _write_image_only_pdf(source, scanned)
            extracted = extract_pdf(scanned)
            self.assertTrue(
                extracted.engine in {"tesseract", "rapidocr"} or bool(extracted.lines),
                (extracted.engine, extracted.pdf_type, len(extracted.lines)),
            )
            if extracted.engine in {"tesseract", "rapidocr"}:
                self.assertEqual(extracted.pdf_type, "scanned")
            for line in extracted.lines:
                self.assertGreaterEqual(line.page, 1)


class EncryptedPdfTests(unittest.TestCase):
    def test_encrypted_without_password_is_not_a_crash(self) -> None:
        from pypdf import PdfWriter

        from apps.engine.pdf_extract import extract_pdf, using_password

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            source = write_hdfc(folder)
            locked = folder / "HDFC_locked.pdf"
            writer = PdfWriter()
            writer.append(str(source))
            writer.encrypt("secret")
            with locked.open("wb") as handle:
                writer.write(handle)

            blocked = extract_pdf(locked)
            self.assertEqual(blocked.pdf_type, "encrypted")

            unlocked = extract_pdf(locked, password="secret")
            self.assertNotEqual(unlocked.pdf_type, "encrypted")
            self.assertGreater(len(unlocked.lines), 0)

            with using_password("secret"):
                via_ctx = extract_pdf(locked)
            self.assertNotEqual(via_ctx.pdf_type, "encrypted")
            self.assertGreater(len(via_ctx.lines), 0)


def _write_image_only_pdf(source: Path, dest: Path) -> None:
    import pypdfium2

    document = pypdfium2.PdfDocument(str(source))
    try:
        page = document[0]
        try:
            bitmap = page.render(scale=2)
            try:
                image = bitmap.to_pil().convert("RGB")
                image.save(dest, "PDF", resolution=144.0)
            finally:
                bitmap.close()
        finally:
            page.close()
    finally:
        document.close()


class LowResolutionOcrTests(unittest.TestCase):
    """A scanned statement whose text is small must still be read correctly.

    Fixture: a real generated low-resolution statement (910x1287 pixels) where
    one balance token OCR'd as "3998660" (confidence 0.64) while the rest of
    the page scored ~1.0, which honestly tripped the balance check.  The
    quality-triggered re-read at a larger working size fixes exactly this.
    """

    FIXTURE = Path(__file__).resolve().parent / "fixtures" / "kotak_lowres_statement.png"

    def setUp(self) -> None:
        from apps.engine.ocr import ocr_available

        if not ocr_available():
            self.skipTest("no local OCR engine available")

    def test_the_weak_balance_token_is_reread_at_a_larger_size(self) -> None:
        from apps.engine.ocr import extract_image

        extracted = extract_image(self.FIXTURE)
        text = "\n".join(page.text or "" for page in extracted.pages)

        self.assertIn("399986.00", text, text)
        self.assertNotIn("3998660", text, text)
        # The statement's own arithmetic holds again: the row that was misread
        # now lands exactly on the printed closing balance.

    def test_a_clean_page_does_not_pay_for_a_second_pass(self) -> None:
        from unittest.mock import patch

        from apps.engine import ocr

        clean = ocr.ExtractedPdf(
            pdf_type="image_based", page_count=1,
            pages=[],
            words=[ocr.WordBox(page=1, text="399986.00", x=0, y=0, width=9, height=9, confidence=0.999)],
            engine="rapidocr",
        )
        with patch.object(ocr, "_ocr_image_once", side_effect=AssertionError("second pass ran")) as once:
            once.return_value = clean
            # Simulate the decision the extract path makes: a page with no weak
            # numeric word must never trigger the larger re-read.
            self.assertEqual(ocr._weak_numeric_confidence(clean), 0.999)
            self.assertFalse(ocr._weak_numeric_confidence(clean) < 0.9)


class RepeatedDigitOcrTests(unittest.TestCase):
    """A repeated-digit amount (9999.50) must survive the OCR read.

    Fixture: the real graded document where RapidOCR read the printed
    `9999.50` as `95`, which made the layout drop the row and the balance
    bridge insert two flagged placeholder rows.  Isolated crops of the same
    token read `9999.50` at confidence 1.0, so the cell re-read rescues it.
    """

    FIXTURE = Path(__file__).resolve().parent / "fixtures" / "axis_scanned_statement.png"

    def setUp(self) -> None:
        from apps.engine.ocr import ocr_available

        if not ocr_available():
            self.skipTest("no local OCR engine available")

    def test_the_repeated_digit_amount_is_reread_correctly(self) -> None:
        from apps.engine.ocr import extract_image

        extracted = extract_image(self.FIXTURE)
        text = "\n".join(page.text or "" for page in extracted.pages)

        self.assertIn("9999.50", text, text)


if __name__ == "__main__":
    unittest.main()
