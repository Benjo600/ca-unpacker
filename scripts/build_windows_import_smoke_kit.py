"""Generate synthetic-only inputs for a manual Windows import/export check."""
from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader, PdfWriter
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

PASSWORD = "synthetic-test-password"
LINES = (
    "HDFC Bank Account Statement",
    "Account Number 00000000000001",
    "IFSC HDFC0000000",
    "Opening Balance 150000.00",
    "01/07/2026 UPI Merchant Withdrawal 2500.00 147500.00",
    "03/07/2026 NEFT Inward Deposit 18000.00 165500.00",
    "05/07/2026 Cheque Withdrawal 1000.00 164500.00",
    "Closing Balance 164500.00",
    "SYNTHETIC TEST ONLY - NOT A REAL BANK STATEMENT",
)


def _pdf(image: Image.Image | None = None) -> bytes:
    buffer = io.BytesIO()
    doc = canvas.Canvas(buffer, pagesize=(612, 432), invariant=True)
    if image is None:
        doc.setFont("Helvetica", 13)
        for index, line in enumerate(LINES):
            doc.drawString(26, 400 - 38 * index, line)
    else:
        doc.drawImage(ImageReader(image), 0, 0, width=612, height=432)
    doc.save()
    return buffer.getvalue()


def _save_locked(path: Path, document: bytes) -> None:
    writer = PdfWriter()
    for page in PdfReader(io.BytesIO(document)).pages:
        writer.add_page(page)
    writer.encrypt(PASSWORD)
    with path.open("xb") as target:
        writer.write(target)


def build_kit(output: Path) -> None:
    """Use only a new destination, so existing test data cannot be overwritten."""
    output.mkdir()
    image = Image.new("RGB", (1600, 1130), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=40)
    for index, line in enumerate(LINES):
        draw.text((40, 35 + 112 * index), line, font=font, fill="black")

    plain = _pdf()
    (output / "01_HDFC_native.pdf").write_bytes(plain)
    _save_locked(output / "02_HDFC_password.pdf", plain)
    _save_locked(output / "03_HDFC_password_scan.pdf", _pdf(image))
    image.save(output / "04_HDFC_clear_photo.jpg", quality=95)
    # Intentionally below the threshold where transcribing amounts is credible.
    image.resize((64, 45), Image.Resampling.BILINEAR).save(output / "05_HDFC_unreadable.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New destination folder; must not exist")
    args = parser.parse_args()
    try:
        build_kit(args.output)
    except FileExistsError:
        parser.error("choose a new output folder; existing files were not overwritten")
    print(f"Synthetic fixtures created: {args.output}")
    print(f"Fixture-only PDF password: {PASSWORD}")


if __name__ == "__main__":
    main()
