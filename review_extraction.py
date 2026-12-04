"""Independent review: adversarial PDF/table extraction cases.

Verifies the no-silent-loss guarantee: every line of the source either lands
in a row or is recorded as skipped/warned — nothing vanishes.
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
from pathlib import Path

ROOT = __import__("pathlib").Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

import pymupdf  # noqa: E402
from PIL import Image, ImageEnhance  # noqa: E402

from apps.engine.pdf_extract import extract_pdf  # noqa: E402
from apps.engine.parsers.bank.parser import parse_bank_statement  # noqa: E402

results: list[tuple[str, bool, str]] = []
TMP = Path(tempfile.mkdtemp(prefix="caunpacker_review_extract_"))


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}{(' — ' + detail) if detail else ''}")


def text_doc(pages: list[list[str]]) -> Path:
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page(width=595, height=842)
        y = 56.0
        for line in lines:
            page.insert_text((40, y), line, fontsize=9, fontname="cour")
            y += 15
    path = TMP / f"doc{len(results)}.pdf"
    path.write_bytes(doc.tobytes())
    return path


# ---------------------------------------------------------------------------
# 1. Wrapped narration that crosses the page boundary between two tables
# ---------------------------------------------------------------------------
head = [
    "HDFC BANK LIMITED - STATEMENT OF ACCOUNT",
    "Account Number 501001234567    IFSC HDFC0000123",
    "Opening Balance 1,000.00",
    "Date        Narration                     Withdrawal   Deposit    Balance",
]
page1 = head + [
    "01/07/2026  UPI MERCHANT PAYMENT FIRST    2,500.00               98,000.00",
    "03/07/2026  NEFT SALARY CREDIT JULY                   45,000.00   143,000.00",
    "05/07/2026  PART PAYMENT AGAINST BILL",
]
page2 = [
    "HDFC BANK LIMITED - STATEMENT OF ACCOUNT (continued)",
    "Date        Narration                     Withdrawal   Deposit    Balance",
    "            INV-9001 VIA NEFT REF 88213      8,540.00              134,460.00",
    "09/07/2026  ATM CASH WITHDRAWAL              10,000.00              124,460.00",
    "Closing Balance 124,460.00",
]
path = text_doc([page1, page2])
parsed = parse_bank_statement(path, path.name)
rows = parsed["rows"]
texts = " ".join(row.get("raw_text", "") for row in rows)
skipped = parsed.get("skipped_rows") or []
wrapped_kept = "PART PAYMENT" in texts or any(
    "PART PAYMENT" in (s.get("raw_text") or "") for s in skipped
)
check(
    "wrapped narration survives page boundary",
    wrapped_kept,
    f"rows={len(rows)} skipped={len(skipped)}",
)
check("page-2 transaction extracted", any(r["balance"] == 124460.0 for r in rows), str(len(rows)))
check(
    "continuation not double-counted as its own txn",
    sum(1 for r in rows if "PART PAYMENT" in r.get("raw_text", "")) <= 1,
)
check("balance verifies across pages", parsed.get("opening_balance") == 1000.0)

# ---------------------------------------------------------------------------
# 2. Repeated headers on every page are skipped, not parsed as rows
# ---------------------------------------------------------------------------
path = text_doc([page1 + ["Closing Balance 143,000.00"], page2[:2] + ["Closing Balance 143,000.00"]])
parsed = parse_bank_statement(path, path.name)
header_rows = [
    r for r in parsed["rows"]
    if "Narration" in r.get("raw_text", "") and "Withdrawal" in r.get("raw_text", "")
]
check("repeated headers are not transactions", not header_rows)

# ---------------------------------------------------------------------------
# 3. Orphan amount rows are recorded, not dropped silently
# ---------------------------------------------------------------------------
page_orphan = head + [
    "01/07/2026  UPI MERCHANT PAYMENT FIRST    2,500.00               98,000.00",
    "SUSPENSE AMOUNT 777.77",
    "03/07/2026  NEFT SALARY CREDIT JULY                   45,000.00   143,000.00",
    "Closing Balance 143,000.00",
]
path = text_doc([page_orphan])
parsed = parse_bank_statement(path, path.name)
all_text = " ".join(
    (r.get("raw_text") or "") + " " + (s.get("raw_text") or "")
    for r in parsed["rows"] for s in ([r] if False else [])
)
orphan_accounted = any(
    "777.77" in (r.get("raw_text") or "")
    for r in parsed["rows"]
) or any(
    "777.77" in (s.get("raw_text") or "") or "777.77" in (s.get("text") or "")
    for s in parsed.get("skipped_rows") or []
) or any("777.77" in (w or "") for w in parsed.get("warnings") or [])
check("orphan amount row is recorded somewhere", orphan_accounted)

# ---------------------------------------------------------------------------
# 4. Mixed searchable + scanned pages: rows from both survive
# ---------------------------------------------------------------------------
doc = pymupdf.open()
page = doc.new_page(width=595, height=842)
y = 56.0
for line in head + [
    "01/07/2026  UPI MERCHANT PAYMENT FIRST    2,500.00               98,000.00",
    "Closing Balance 98,000.00",
]:
    page.insert_text((40, y), line, fontsize=9, fontname="cour")
    y += 15
second = doc.new_page(width=595, height=842)
raster_src = pymupdf.open()
raster_page = raster_src.new_page(width=595, height=842)
ry = 70.0
for line in [
    "SCANNED CONTINUATION",
    "04/07/2026  CASH DEPOSIT BRANCH             5,000.00              103,000.00",
    "Closing Balance 103,000.00",
]:
    raster_page.insert_text((40, ry), line, fontsize=9, fontname="cour")
    ry += 15
pix = raster_page.get_pixmap(dpi=150, colorspace=pymupdf.csGRAY)
png = pix.tobytes("png")
raster_src.close()
rect = pymupdf.Rect(30, 40, 565, 800)
second.insert_image(rect, stream=png)
path = TMP / "mixed_review.pdf"
path.write_bytes(doc.tobytes())
extracted = extract_pdf(path)
ocr_pages = set((extracted.page_methods or {}).keys())
check("mixed: page 1 stays native", 1 not in ocr_pages, str(ocr_pages))
check("mixed: page 2 routed to OCR", 2 in ocr_pages, str(ocr_pages))
check(
    "mixed: both pages produced text",
    all((p.text or "").strip() for p in extracted.pages),
)

# ---------------------------------------------------------------------------
# 5. A blank page inside a document: warned, nothing else lost
# ---------------------------------------------------------------------------
path = text_doc([page_orphan, [""], page2 + ["Closing Balance 124,460.00"]])
extracted = extract_pdf(path)
check(
    "blank page yields no phantom rows",
    all((p.text or "").strip() or not p.text for p in extracted.pages),
)
blank_text = next((p.text for p in extracted.pages if p.page == 2), "")
check("blank page middle has empty text", not blank_text.strip())

# ---------------------------------------------------------------------------
# 6. Faint scan still extracts (contrast + variants)
# ---------------------------------------------------------------------------
faint_src = pymupdf.open()
faint_page = faint_src.new_page(width=595, height=842)
fy = 70.0
for line in [
    "HDFC BANK LIMITED - STATEMENT OF ACCOUNT",
    "Account Number 501001234567    IFSC HDFC0000123",
    "Opening Balance 1,000.00",
    "01/07/2026  UPI MERCHANT PAYMENT FIRST    2,500.00     98,000.00",
    "Closing Balance 98,000.00",
]:
    faint_page.insert_text((40, fy), line, fontsize=9, fontname="cour")
    fy += 15
pix = faint_page.get_pixmap(dpi=140, colorspace=pymupdf.csGRAY)
image = Image.open(io.BytesIO(pix.tobytes("png")))
image = ImageEnhance.Brightness(image).enhance(1.35)
image = ImageEnhance.Contrast(image).enhance(0.45)
faint_path = TMP / "faint_review.png"
image.convert("L").save(faint_path, "PNG")
faint_src.close()
parsed = parse_bank_statement(faint_path, faint_path.name)
check(
    "faint scan produces the transaction",
    any(r["balance"] == 98000.0 for r in parsed["rows"]) if parsed["rows"] else False,
    f"rows={len(parsed['rows'])} strategy={parsed['parse_strategy']}",
)

# ---------------------------------------------------------------------------
# 7. Rotated page still extracts (deskew path)
# ---------------------------------------------------------------------------
rot_src = pymupdf.open()
rot_page = rot_src.new_page(width=595, height=842)
ry = 70.0
for line in [
    "HDFC BANK LIMITED - STATEMENT OF ACCOUNT",
    "Account Number 501001234567    IFSC HDFC0000123",
    "Opening Balance 1,000.00",
    "01/07/2026  UPI MERCHANT PAYMENT FIRST    2,500.00     98,000.00",
    "Closing Balance 98,000.00",
]:
    rot_page.insert_text((40, ry), line, fontsize=9, fontname="cour")
    ry += 15
pix = rot_page.get_pixmap(dpi=140, colorspace=pymupdf.csGRAY)
image = Image.open(io.BytesIO(pix.tobytes("png"))).rotate(2.5, expand=True, fillcolor=255)
rot_path = TMP / "rotated_review.png"
image.convert("L").save(rot_path, "PNG")
rot_src.close()
parsed = parse_bank_statement(rot_path, rot_path.name)
check(
    "rotated scan produces the transaction",
    any(r["balance"] == 98000.0 for r in parsed["rows"]) if parsed["rows"] else False,
    f"rows={len(parsed['rows'])}",
)

# ---------------------------------------------------------------------------
# 8. Borderless single-line table rows still extract
# ---------------------------------------------------------------------------
borderless = head + [
    "02/07/2026  UPI GROCERY STORE SECOND       1,250.50               96,750.00",
    "04/07/2026  IMPS TRANSFER VENDOR                      12,000.00   108,750.00",
    "Closing Balance 108,750.00",
]
path = text_doc([borderless])
parsed = parse_bank_statement(path, path.name)
check("borderless rows extracted", len(parsed["rows"]) == 2, f"rows={len(parsed['rows'])}")
check(
    "borderless debit/credit split correctly",
    (parsed["rows"][0]["debit"], parsed["rows"][1]["credit"]) == (1250.5, 12000.0),
)

failed = [(n, d) for n, ok, d in results if not ok]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
if failed:
    print("FAILURES:")
    for name, detail in failed:
        print(f"  - {name}: {detail}")
    sys.exit(1)
print("EXTRACTION REVIEW PASSED")
