from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

from apps.engine.archives import ArchiveLimit, open_bounded_zip, validate_zip_metadata
from apps.engine.import_limits import ImportTooLarge, load_gstr_json
from apps.engine.kinds import IMAGE_SUFFIXES, SPREADSHEET_SUFFIXES, TALLY_SUFFIXES
from apps.engine.parsers.office import OFFICE_SUFFIXES
from apps.engine.parsers.sap.signatures import SapSignature, detect_sap, detect_sap_text
from apps.engine.parsers.sap.tables import read_table_samples

GSTIN_RE = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][A-Z0-9]Z[A-Z0-9]\b", re.I)

# Magic-byte signatures.  A file's extension is a claim; its first bytes are
# evidence.  (Phase 2: do not trust file extensions alone.)
_SNIFF_LENGTH = 16
_SIGNATURES = (
    (b"%PDF", "pdf"),
    (b"PK\x03\x04", "zip"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole"),  # legacy .xls / .doc
    (b"\xff\xd8\xff", "image"),
    (b"\x89PNG\r\n\x1a\n", "image"),
    (b"II*\x00", "image"),
    (b"MM\x00*", "image"),
    (b"GIF8", "image"),
    (b"\x1f\x8b", "gzip"),
)


def sniff_file_kind(path: Path) -> str:
    """Identify the actual content type from magic bytes, never the extension.

    Returns one of ``pdf``, ``zip``, ``ole``, ``image``, ``webp``, ``gzip``,
    ``text``, or ``unknown``.  Read failures return ``unknown`` — callers keep
    their extension-based fallback in that case.
    """
    try:
        with open(path, "rb") as handle:
            head = handle.read(_SNIFF_LENGTH)
    except OSError:
        return "unknown"
    if not head:
        return "unknown"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"BM") and head[6:10] == b"\0" * 4:
        return "image"
    for signature, kind in _SIGNATURES:
        if head.startswith(signature):
            return kind
    if b"\x00" not in head[:512]:
        return "text"
    return "unknown"

def is_raster_path(path: Path) -> bool:
    content = sniff_file_kind(path)
    if content in {"image", "webp"}:
        return True
    return content not in {"pdf", "zip", "ole", "gzip"} and path.suffix.lower() in IMAGE_SUFFIXES


BANK_HINTS = (
    "opening balance",
    "closing balance",
    "withdrawal",
    "deposit",
    "narration",
    "cheque",
    "chq",
    "transaction",
    "debit",
    "credit",
    "account number",
    "ifsc",
    # A card statement shares almost no wording with a bank ledger: no
    # "withdrawal", no "closing balance", only Dr/Cr columns and an amount due.
    "credit card statement",
    "credit card",
    "total amount due",
    "minimum amount due",
    "payment due date",
)

INVOICE_HINTS = (
    "tax invoice",
    "invoice no",
    "invoice number",
    "irn",
    "hsn",
    "taxable",
    "place of supply",
    "bill of supply",
)

TALLY_MARKERS = ("tallymessage", "<voucher", "daybook", "exportedby", "tallyprime")

ZOHO_HEADERS = {
    "invoice number",
    "gst treatment",
    "place of supply",
    "gst identification number (gstin)",
    "item tax %",
}

VENDOR_STATEMENT_HINTS = (
    "vendor statement",
    "supplier statement",
    "statement of account",
    "creditor statement",
    "vendor account statement",
)

# Documents a CA keeps next to the books but that are not books: registration
# certificates, tax certificates, agreements and policy schedules.  Their titles
# are distinctive, so they can be recognised and left out on purpose instead of
# being called an unreadable bill because a GSTIN appears on them.
SUPPORTING_DOCUMENT_HINTS: tuple[tuple[str, str], ...] = (
    ("form gst reg-06", "GST registration certificate"),
    ("registration certificate", "registration certificate"),
    ("certificate of registration", "registration certificate"),
    ("form 16a", "TDS certificate"),
    ("form 16 ", "TDS certificate"),
    ("certificate under section 203", "TDS certificate"),
    ("form 26as", "Form 26AS statement"),
    ("permanent account number", "PAN card"),
    ("policy schedule", "insurance policy"),
    ("sum insured", "insurance policy"),
    ("leave and licence", "rent agreement"),
    ("leave and license", "rent agreement"),
    ("shop and establishment", "shop and establishment certificate"),
    ("udyam registration", "Udyam registration certificate"),
    ("to whomsoever it may concern", "bank or general letter"),
)


@dataclass(frozen=True)
class Classification:
    kind: str
    confidence: float
    reason: str
    review_code: str | None = None


def classify_path(path: Path) -> Classification:
    name = path.name.lower()
    suffix = path.suffix.lower()

    # Office formats AnyDoc reads in-process: Word, PowerPoint, RTF,
    # OpenDocument, EPUB and the legacy Excel family.  They are read and
    # classified by their content instead of being refused for their extension.
    # Content first: a renamed file is classified by what it actually is.
    content = sniff_file_kind(path)
    if content == "zip":
        try:
            validate_zip_metadata(path)
        except ArchiveLimit:
            return Classification("unknown", 0.2, "ZIP directory exceeds its entry or size limit")
        except (OSError, zipfile.BadZipFile):
            return Classification("unknown", 0.2, "zip archive content could not be read")
    if suffix in OFFICE_SUFFIXES and suffix not in SPREADSHEET_SUFFIXES and content not in {"pdf", "image", "webp"}:
        return _classify_office(path, name, suffix)
    mismatch = ""
    if content not in {"unknown", "text"} and not _content_matches_suffix(content, suffix):
        mismatch = f" · content is {content}, extension was {suffix or 'missing'}"

    if content == "pdf":
        return _classify_pdf(path, name, mismatch)
    if content == "zip":
        if suffix == ".xlsx":
            return _classify_spreadsheet(path, name, mismatch)
        if suffix == ".zip":
            return _classify_zip(path, name, mismatch)
        return Classification(
            "unknown", 0.2, f"zip archive content with a {suffix or 'missing'} extension{mismatch}"
        )
    if content == "ole":
        return Classification(
            "unknown",
            0.9,
            f"a legacy Office binary carrying a {suffix or 'missing'} extension; "
            f"save it as .doc/.xls or .docx/.xlsx{mismatch}",
        )
    if content in {"image", "webp"}:
        return _classify_image(path, name, mismatch)
    if content == "gzip":
        return Classification(
            "unknown", 0.2, f"gzip archive content with a {suffix or 'missing'} extension{mismatch}"
        )

    if suffix == ".json":
        return _classify_json(path, name)
    if suffix == ".zip":
        return _classify_zip(path, name)
    if suffix in TALLY_SUFFIXES:
        return _classify_tally_text(path, name)
    if suffix in SPREADSHEET_SUFFIXES:
        return _classify_spreadsheet(path, name)
    if suffix in IMAGE_SUFFIXES:
        return _classify_image(path, name)
    if suffix == ".pdf":
        # Files with a .pdf suffix but no supported signature cannot be
        # opened as PDFs. Recognised renamed images and archives route above.
        return Classification(
            "unknown", 0.2, "No readable PDF document was found in this file", "pdf_unreadable"
        )
    return Classification("unknown", 0.2, "no matching file type")


def _content_matches_suffix(content: str, suffix: str) -> bool:
    matches = {
        "pdf": {".pdf"},
        "zip": {".zip", ".xlsx", ".docx", ".jar"},
        "ole": {".xls", ".doc", ".msi"},
        "image": {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".gif"},
        "webp": {".webp"},
        "gzip": {".gz", ".tgz"},
    }
    return suffix in matches.get(content, set())


def classify_from_text(name: str, page_count: int, text: str) -> Classification:
    lowered = text.lower()
    bank_hits = sum(1 for hint in BANK_HINTS if hint in lowered)
    invoice_hits = sum(1 for hint in INVOICE_HINTS if hint in lowered)
    has_gstin = bool(GSTIN_RE.search(text.upper()))
    filename = name.lower()
    filename_text = filename.replace("_", " ").replace("-", " ")

    if "credit card" in lowered and (
        "amount due" in lowered or "card statement" in lowered or "card no" in lowered
    ):
        return Classification("bank", 0.85, "credit-card statement wording")
    if re.search(r"no transactions? (?:were |have been )?(?:posted|recorded|found)", lowered) and (
        "account number" in lowered or "statement" in lowered or "account no" in lowered
    ):
        # An empty month is still a statement. Refusing it as "unknown" made a
        # clean, valid file look like a format the app cannot read.
        return Classification("bank", 0.75, "the statement says no transactions were posted")

    if any(token in lowered for token in ("fixed deposit", "recurring deposit", "term deposit")) and (
        "maturity" in lowered or "rate of interest" in lowered
    ):
        # A deposit advice is not a ledger: it has no transactions. It is still
        # a bank document, and the parser reads its facts instead of rows.
        return Classification("bank", 0.8, "deposit-advice wording")

    if any(hint in filename_text for hint in VENDOR_STATEMENT_HINTS):
        return Classification(
            "vendor_statement", 0.85, "filename looks like a vendor/supplier statement"
        )
    if _filename_says_gstr(filename, "2a"):
        return Classification("gstr_2a", 0.8, "filename looks like GSTR-2A")
    if _filename_says_gstr(filename, "2b"):
        return Classification("gstr_2b", 0.8, "filename looks like GSTR-2B")
    if _filename_says_gstr(filename, "3b"):
        return Classification("gstr_3b", 0.8, "filename looks like GSTR-3B")
    if _filename_says_gstr(filename, "1") or "gstr-1" in filename or "gstr1" in filename:
        return Classification("gstr_1", 0.75, "filename looks like GSTR-1")

    sap = detect_sap_text(text, filename=name)
    if sap is not None:
        return Classification("sap", sap.confidence, sap.reason)

    if bank_hits >= 3 or (bank_hits >= 2 and page_count >= 3):
        return Classification("bank", 0.9, f"bank wording ({bank_hits} hits), {page_count} pages")
    if page_count <= 2 and bank_hits < 3:
        certificate = _supporting_document(text)
        if certificate and invoice_hits == 0:
            return Classification(
                "unknown",
                0.35,
                f"{certificate} kept out of the books on purpose; it is not a bill",
            )
    if invoice_hits >= 2 or (has_gstin and ("invoice" in lowered or "tax invoice" in lowered)):
        return Classification("invoice", 0.85, "invoice wording or GSTIN on a short document")
    if page_count >= 3 and bank_hits >= 1:
        return Classification("bank", 0.6, "multi-page PDF with bank wording")
    if page_count <= 2 and (has_gstin or "invoice" in filename):
        return Classification("invoice", 0.55, "short PDF with GSTIN or invoice in the name")
    return Classification("unknown", 0.3, "PDF did not match bank or invoice wording")


def _supporting_document(text: str) -> str | None:
    """Return the name of a supporting document, or ``None`` for a real source.

    Only the printed title is trusted, so an invoice that happens to mention a
    policy number is not demoted.
    """
    lowered = text.lower()
    for hint, label in SUPPORTING_DOCUMENT_HINTS:
        if hint in lowered:
            return label
    return None


def _filename_says_gstr(name: str, token: str) -> bool:
    """True when the file name names a GSTR form, not when it merely contains it.

    ``Invoice_igst_115.pdf`` used to match "gst" + "1" and was argued into
    GSTR-1, so an IGST bill vanished from the invoices.  "gstr" is distinctive
    enough to match anywhere; a bare "gst" must not be the tail of "igst",
    "cgst" or "sgst".
    """
    pattern = rf"(?:gstr|(?<![a-z])gst)[\s._-]*{re.escape(token)}(?![0-9])"
    return re.search(pattern, name.lower()) is not None


def _classify_json(path: Path, name: str) -> Classification:
    if _filename_says_gstr(name, "2a"):
        return Classification("gstr_2a", 0.95, "filename is GSTR-2A JSON")
    if _filename_says_gstr(name, "2b"):
        return Classification("gstr_2b", 0.95, "filename is GSTR-2B JSON")
    if _filename_says_gstr(name, "3b"):
        return Classification("gstr_3b", 0.95, "filename is GSTR-3B JSON")
    if _filename_says_gstr(name, "1") or "gstr-1" in name or "gstr1" in name:
        return Classification("gstr_1", 0.9, "filename is GSTR-1 JSON")

    try:
        payload = load_gstr_json(path)
    except ImportTooLarge:
        return Classification("unknown", 0.2, "JSON exceeds the import size limit")
    except (OSError, ValueError, RecursionError):
        return Classification("unknown", 0.2, "JSON could not be read")

    if not isinstance(payload, dict):
        return Classification("unknown", 0.2, "JSON is not an object")

    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    # 2A and 2B share the b2b/inv shape. 2B (the portal's settled statement) is
    # the one that carries itcsum and docdata; 2A also carries cdnra, impg, isd,
    # tds or tcs. Call 2A only when one of those inward markers is present, so a
    # GSTR-1 outward file keeps its own name.
    inward_only = {"cdnra", "impg", "impgsez", "isd", "tds", "tcs"}
    outward_markers = {"b2cl", "b2cs", "hsn", "gtstrp"}
    if (
        isinstance(data, dict)
        and "b2b" in data
        and inward_only.intersection(data)
        and not outward_markers.intersection(data)
    ):
        return Classification("gstr_2a", 0.9, "JSON schema looks like GSTR-2A")
    if isinstance(data, dict) and (
        any(key in data for key in ("docdata", "itcsum", "impsum"))
        or "docdata" in payload
    ):
        return Classification("gstr_2b", 0.92, "JSON schema looks like GSTR-2B")
    if any(key in payload for key in ("sup_details", "inter_sup", "inward_sup")):
        return Classification("gstr_3b", 0.92, "JSON schema looks like GSTR-3B")
    if any(key in payload for key in ("b2b", "b2cl", "b2cs", "cdnr", "hsn")):
        return Classification("gstr_1", 0.9, "JSON schema looks like GSTR-1")
    return Classification("unknown", 0.35, "JSON did not match a GSTR schema")


def _classify_tally_text(path: Path, name: str) -> Classification:
    if "zoho" in name:
        return Classification("zoho", 0.7, "filename mentions Zoho")
    try:
        with path.open("rb") as stream:
            sample = stream.read(8000).decode("utf-8", errors="ignore").lower()
    except OSError:
        return Classification("unknown", 0.2, "file could not be read")
    if any(marker in sample for marker in TALLY_MARKERS):
        return Classification("tally", 0.9, "Tally XML / export markers")
    if "zoho" in sample:
        return Classification("zoho", 0.6, "Zoho mentioned in file")
    return Classification("unknown", 0.3, "text/xml did not look like Tally")


def _classify_zip(path: Path, name: str, mismatch: str = "") -> Classification:
    if "tally" in name or "daybook" in name or "backup" in name:
        guessed = "tally"
    else:
        guessed = None
    try:
        with open_bounded_zip(path) as archive:
            names = archive.namelist()
            for inner in names[:30]:
                lower = inner.lower()
                if not (lower.endswith(".xml") or lower.endswith(".txt")):
                    continue
                with archive.open(inner) as handle:
                    sample = handle.read(6000).decode("utf-8", errors="ignore").lower()
                if any(marker in sample for marker in TALLY_MARKERS):
                    return Classification(
                        "tally", 0.92, f"zip contains Tally export ({Path(inner).name}){mismatch}"
                    )
    except ArchiveLimit:
        return Classification("unknown", 0.2, "ZIP directory exceeds its entry or size limit")
    except (OSError, zipfile.BadZipFile):
        return Classification("unknown", 0.2, f"zip could not be read{mismatch}")
    if guessed:
        return Classification("tally", 0.55, f"zip name looks like a Tally backup{mismatch}")
    return Classification("unknown", 0.3, f"zip did not contain a Tally export{mismatch}")


def _classify_spreadsheet(path: Path, name: str, mismatch: str = "") -> Classification:
    name_words = name.replace("_", " ").replace("-", " ")
    if any(hint in name_words for hint in VENDOR_STATEMENT_HINTS):
        return Classification(
            "vendor_statement", 0.88, f"filename looks like a vendor/supplier statement{mismatch}"
        )
    if "zoho" in name or "books" in name:
        return Classification("zoho", 0.8, f"filename looks like a Zoho export{mismatch}")
    suffix = path.suffix.lower()
    if suffix not in {".csv", ".xlsx", ".xls"}:
        return Classification("unknown", 0.35, f"spreadsheet is not a supported export{mismatch}")
    samples = read_table_samples(path)
    if not samples:
        return Classification("unknown", 0.2, f"spreadsheet could not be read{mismatch}")
    first_row = samples[0][1][0] if samples[0][1] else []
    cells = {str(cell).strip().lower() for cell in first_row if str(cell).strip()}
    if _zoho_header_match(cells):
        return Classification("zoho", 0.88, f"Spreadsheet headers look like Zoho Books{mismatch}")
    sap = _sap_spreadsheet_signature(samples, name)
    if sap is not None:
        return Classification("sap", sap.confidence, f"{sap.reason}{mismatch}")
    from apps.engine.parsers.bank.statement_table import looks_like_bank_table

    if looks_like_bank_table(samples, name):
        return Classification("bank", 0.85, f"Bank transaction table with running balance{mismatch}")
    if suffix == ".csv":
        return Classification("unknown", 0.3, f"CSV headers did not match a supported export{mismatch}")
    return Classification("unknown", 0.35, f"spreadsheet is not a supported export{mismatch}")


def _sap_spreadsheet_signature(
    samples: list[tuple[str | None, list[list]]], name: str
) -> SapSignature | None:
    best: SapSignature | None = None
    for sheet, matrix in samples:
        context_lines: list[str] = [sheet or ""]
        for row in matrix[:60]:
            cells = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
            if not cells:
                continue
            signature = detect_sap(cells, context="\n".join(context_lines), filename=name)
            if signature is not None and (best is None or signature.confidence > best.confidence):
                best = signature
            context_lines.append(" ".join(cells))
    return best


def _zoho_header_match(cells: set[str]) -> bool:
    return bool(cells & ZOHO_HEADERS) or "invoice number" in cells


def _filename_invoice_hint(name: str) -> bool:
    return any(token in name for token in ("inv", "invoice", "bill", "tax"))


def _has_printed_invoice_text(text: str) -> bool:
    if not text or not text.strip():
        return False
    if GSTIN_RE.search(text.upper()):
        return True
    lowered = text.lower()
    if any(hint in lowered for hint in INVOICE_HINTS):
        return True
    return "invoice" in lowered


def _image_too_small(path: Path) -> bool:
    try:
        from PIL import Image

        with Image.open(path) as image:
            width, height = image.size
    except Exception:
        return False
    return width < 8 or height < 8


def _ocr_available() -> bool:
    from apps.engine.ocr import ocr_available

    try:
        return bool(ocr_available())
    except Exception:
        return False


def _ocr_image_text(path: Path) -> str:
    # extract_image() applies EXIF orientation and safe scaling, so the same
    # local OCR engine that parses JPG/PNG files also classifies them.
    from apps.engine.ocr import extract_image

    try:
        extracted = extract_image(path)
    except Exception:
        return ""
    return "\n".join(page.text for page in extracted.pages if page.text).strip()


def _classify_image(path: Path, name: str, mismatch: str = "") -> Classification:
    # 1x1 / tiny bitmaps cannot hold printed GST invoice text.
    if _image_too_small(path):
        return Classification("unknown", 0.4, f"image; no printed invoice text{mismatch}")

    if _ocr_available():
        text = _ocr_image_text(path)
        result = classify_from_text(name, 1, text)
        if result.kind == "bank":
            if mismatch:
                return Classification(result.kind, result.confidence, f"{result.reason}{mismatch}")
            return result
        if _has_printed_invoice_text(text):
            if result.kind == "invoice":
                return result
            return Classification("invoice", 0.85, f"invoice wording or GSTIN on a short document{mismatch}")
        # OCR ran: filename must not promote junk/handwritten photos to invoice.
        if result.kind == "invoice" or not text.strip():
            return Classification("unknown", 0.4, f"image; no printed invoice text{mismatch}")
        if mismatch:
            return Classification(result.kind, result.confidence, f"{result.reason}{mismatch}")
        return result

    if _filename_invoice_hint(name):
        return Classification("invoice", 0.6, f"image name looks like an invoice{mismatch}")
    return Classification("unknown", 0.4, f"image; cannot read GSTIN without OCR yet{mismatch}")


def _classify_office(path: Path, name: str, suffix: str) -> Classification:
    """Classify a spreadsheet-less office document by what it says.

    AnyDoc converts it in-process, so the same wording rules used for PDFs and
    scans decide the kind. Nothing is uploaded; a scanned page inside the file
    fails here and the caller can offer the image path instead.
    """
    from apps.engine.parsers.office import anydoc_available, read_office_text

    if not anydoc_available():
        return Classification(
            "unknown", 0.5, f"{suffix} needs the office-document reader, which is not installed"
        )
    read = read_office_text(path)
    if read.needs_ocr:
        return Classification(
            "unknown",
            0.7,
            f"{suffix} holds scanned pages; import it as an image so the local recogniser reads it",
        )
    if read.error:
        return Classification("unknown", 0.5, f"{suffix} could not be read: {read.error}")
    result = classify_from_text(name, 1, read.text)
    if result.kind == "unknown":
        return Classification(
            "unknown",
            0.4,
            f"{suffix} read locally, but nothing in it looks like a bank statement, invoice or books export",
        )
    return Classification(
        result.kind,
        min(result.confidence, 0.85),
        f"{suffix} read locally · {result.reason}",
    )


def _classify_pdf(path: Path, name: str, mismatch: str = "") -> Classification:
    from apps.engine.pdf_extract import extract_pdf

    extracted = extract_pdf(path)
    if extracted.pdf_type == "encrypted":
        return Classification("unknown", 0.5, f"password-protected PDF{mismatch}")
    if extracted.page_count == 0:
        return Classification(
            "unknown", 0.2, f"No PDF pages could be opened{mismatch}", "pdf_unreadable"
        )
    text = "\n".join(page.text or "" for page in extracted.pages[:4]).strip()
    if not text:
        text = "\n".join(line.text for line in extracted.lines[:30]).strip()
    if text:
        # Scanned PDFs already carry OCR text when a local engine is present.
        result = classify_from_text(name, extracted.page_count, text)
        if mismatch:
            return Classification(result.kind, result.confidence, f"{result.reason}{mismatch}")
        return result
    # No digital or OCR text: the filename is the only remaining signal.
    result = classify_from_text(name, extracted.page_count, name)
    if result.kind == "unknown":
        return Classification(
            "unknown", result.confidence, f"No readable PDF text was found{mismatch}",
            "pdf_no_readable_text",
        )
    if mismatch:
        return Classification(result.kind, result.confidence, f"{result.reason}{mismatch}")
    return result
