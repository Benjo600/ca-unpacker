"""Build the small independent noisy/mixed-page validation set.

This is deliberately separate from ``build_corpus.py`` and ``tools/docfactory``:
it authors its own fictional, anonymised statements and renders them with a
different layout/noise pass. Every party, account number, IFSC and amount is
invented; no client document is read or copied. The set exists to give field
accuracy a separately labelled ``independent_anonymized`` baseline rather than
blending it with the synthetic factory score.

Usage:
    python tools/independent_validation.py --out <directory>
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont
import pymupdf

TRUTH_ORIGIN = "independent_anonymized"
SEED = 20261215
PAGE_W, PAGE_H = 595, 842

OPENING = "120000.00"
CLOSING = "126875.25"
ROWS = [
    ("03/08/2026", "NEFT INWARD", "Deposit", "15000.00", "135000.00"),
    ("05/08/2026", "UPI merchant", "Withdrawal", "2250.50", "132749.50"),
    ("08/08/2026", "Cheque 445566", "Withdrawal", "6000.00", "126749.50"),
    ("12/08/2026", "Interest Credit", "Deposit", "125.75", "126875.25"),
]
HEADER = [
    "HDFC Bank Account Statement",
    "Account Number 50990000123456",
    "IFSC HDFC0009876",
    "Statement Period 01/08/2026 to 31/08/2026",
    f"Opening Balance {OPENING}",
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in (
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _statement_image(rows, *, include_header: bool = True, noise: int = 0, closing: str | None = None) -> Image.Image:
    width, height = 1275, 1650
    image = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(image)
    font = _font(27)
    y = 110
    if include_header:
        for line in HEADER:
            draw.text((80, y), line, fill=20, font=font)
            y += 56
        y += 10
        draw.text((80, y), "Date", fill=20, font=font)
        draw.text((300, y), "Narration", fill=20, font=font)
        draw.text((760, y), "Type", fill=20, font=font)
        draw.text((970, y), "Amount", fill=20, font=font)
        draw.text((1130, y), "Balance", fill=20, font=font)
        y += 56
    for date, narration, kind, amount, balance in rows:
        draw.text((80, y), date, fill=20, font=font)
        draw.text((300, y), narration, fill=20, font=font)
        draw.text((760, y), kind, fill=20, font=font)
        draw.text((970, y), amount, fill=20, font=font)
        draw.text((1130, y), balance, fill=20, font=font)
        y += 56
    if closing:
        draw.text((80, y), f"Closing Balance {closing}", fill=20, font=font)
    if noise:
        rng = random.Random(SEED + noise)
        for _ in range(noise):
            x = rng.randrange(width)
            py = rng.randrange(height)
            shade = rng.choice((150, 180, 200, 230))
            draw.point((x, py), fill=shade)
        image = image.filter(ImageFilter.GaussianBlur(radius=0.45))
        image = image.rotate(0.7, expand=True, fillcolor=255, resample=Image.Resampling.BICUBIC)
    return image


def _png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _write_text_pdf(path: Path, lines: list[str], *, fontsize: float = 10.0) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    y = 56.0
    for line in lines:
        page.insert_text((40, y), line, fontsize=fontsize, fontname="cour")
        y += 18.0
    doc.set_metadata({})
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path, garbage=3, deflate=True, no_new_id=1)
    doc.close()


def _write_mixed_pdf(path: Path, first_page: list[str], second_page_image: Image.Image) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    y = 56.0
    for line in first_page:
        page.insert_text((40, y), line, fontsize=10.0, fontname="cour")
        y += 18.0
    image_page = doc.new_page(width=PAGE_W, height=PAGE_H)
    image_page.insert_image(image_page.rect, stream=_png_bytes(second_page_image))
    doc.set_metadata({})
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path, garbage=3, deflate=True, no_new_id=1)
    doc.close()


def _facts(rows):
    facts = []
    for date, narration, kind, amount, balance in rows:
        debit = amount if kind == "Withdrawal" else ""
        credit = amount if kind == "Deposit" else ""
        # The parser keeps the printed Type word in the narration, so the
        # ground truth mirrors the printed line exactly.
        facts.append([date, f"{narration} {kind}", debit, credit, balance])
    return facts


def _entry(path: str, *, family: str, rows: int, facts_mode: str, requires: list[str]) -> dict:
    fact_rows = _facts(ROWS)
    total_debit = sum(float(row[2] or 0) for row in fact_rows)
    total_credit = sum(float(row[3] or 0) for row in fact_rows)
    return {
        "path": path,
        "family": family,
        "kind": "bank",
        "outcome": "processed",
        "rows": rows,
        "line_items": None,
        "totals": {"debit": total_debit, "credit": total_credit},
        "balance_status": "match",
        "flags": [],
        "notes": "Independently authored fictional/anonymised noisy validation document.",
        "requires": requires,
        "facts": fact_rows,
        "facts_mode": facts_mode,
        "truth_origin": TRUTH_ORIGIN,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_validation_set(root: Path) -> dict:
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)

    noisy_path = root / "noisy_scan_hdfc_aug2026.png"
    _statement_image(ROWS, noise=180, closing=CLOSING).save(noisy_path, "PNG")

    mixed_path = root / "mixed_pages_hdfc_aug2026.pdf"
    first_page = [*HEADER, f"{ROWS[0][0]} {ROWS[0][1]} {ROWS[0][2]} {ROWS[0][3]} {ROWS[0][4]}",
                  f"{ROWS[1][0]} {ROWS[1][1]} {ROWS[1][2]} {ROWS[1][3]} {ROWS[1][4]}"]
    second_page_lines = [
        f"{ROWS[2][0]} {ROWS[2][1]} {ROWS[2][2]} {ROWS[2][3]} {ROWS[2][4]}",
        f"{ROWS[3][0]} {ROWS[3][1]} {ROWS[3][2]} {ROWS[3][3]} {ROWS[3][4]}",
        f"Closing Balance {CLOSING}",
    ]
    # Render the continuation page as a mildly noisy scan; insert as an image
    # page in the same PDF so the document has both text and image pages.
    second_image = _statement_image(ROWS[2:], include_header=False, noise=90, closing=CLOSING)
    _write_mixed_pdf(mixed_path, first_page, second_image)

    entries = []
    for path, family, facts_mode in (
        (noisy_path, "bank_scan", "amounts"),
        (mixed_path, "bank_pdf", "full"),
    ):
        entry = _entry(path.name, family=family, rows=len(ROWS), facts_mode=facts_mode, requires=["ocr"])
        entry["sha256"] = _sha256(path)
        entry["size"] = path.stat().st_size
        entries.append(entry)

    manifest = {
        "corpus": "ca-unpacker-independent-validation",
        "fictional": True,
        "profile": "independent-validation",
        "seed": SEED,
        "generated_by": "tools/independent_validation.py",
        "truth_origin": TRUTH_ORIGIN,
        "provenance": (
            "Independently authored fictional/anonymised statements with invented "
            "parties, accounts and amounts. No real client document was used."
        ),
        "file_count": len(entries),
        "total_bytes": sum(entry["size"] for entry in entries),
        "files": sorted(entries, key=lambda item: item["path"]),
    }
    (root / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    manifest = build_validation_set(args.out)
    print(f"Wrote {manifest['file_count']} independent validation documents to {args.out}")


if __name__ == "__main__":
    main()
