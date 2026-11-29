# Office documents (Word, PowerPoint, RTF, legacy Excel)

The engine reads office files in-process with Firecrawl's AnyDoc
(`firecrawl-anydoc`), the same family as the `pdf-inspector` library already
used for PDFs. Nothing leaves the PC: the reader makes no network calls, ships
no models, and the app never passes AnyDoc's optional `ocr="hosted"` argument.

## What is read

| Family | Extensions |
|---|---|
| Word | `.doc`, `.docx`, `.docm` |
| PowerPoint | `.ppt`, `.pptx`, `.pptm`, `.pps`, `.ppsx`, `.ppsm`, `.pot` |
| Excel | `.xls`, `.xlsm`, `.xlsb` (`.xlsx`/`.csv` keep their existing books readers) |
| OpenDocument | `.odt`, `.ods`, `.odp` |
| Other | `.rtf`, `.epub` |

The file's content decides the format, not its extension, so a renamed `.docx`
still converts.

## How it flows through the engine

1. `apps/engine/parsers/office.py` converts the file to Markdown and reshapes it
   into the same `ExtractedPdf` the PDF and OCR readers return.
2. `classifier.py` reads the converted text and applies the existing wording
   rules: a document mentioning withdrawals, deposits and a balance is a bank
   statement; invoice wording or a GSTIN makes it an invoice.
3. The existing parsers take over. Bank tables become transactions through
   `banks/tables.py`; invoice lines become line items and a summary record.

Lines carry **synthetic coordinates** (one row per Markdown line). They give a
stable reading order, and they are not evidence of page position: a citation's
bounding box points at the converted row, not at the original Word layout.

## Deliberate limits

- **Scanned pages inside an office file are refused, not uploaded.** AnyDoc
  reports `NeedsOcr`; the file is marked unknown with a plain reason, and the
  user can import the page as an image so the local recogniser reads it.
- **Password-protected files** are reported as such and not attempted.
- **Word tables are read as text.** Merged cells, footnotes and text boxes come
  out flattened; a merged-cell statement can put a value in the wrong column.
- **A statement with no closing balance is repaired, not refused.** The shared
  bank-table logic fills gaps from the running balance, so rows can be invented
  (and flagged `inferred_from_balance`) when the opening or closing line is
  missing. This is the same behaviour PDF tables already have.
- **Spreadsheet bank statements are still classified by the books rules.** An
  `.xlsx` statement is only read as a bank statement if it is imported as an
  office document *and* classified as bank; today `.xlsx` goes through the
  Zoho/SAP path first.

## Adding a format

AnyDoc's format list is fixed and versioned. If a new extension appears, add it
to `OFFICE_SUFFIXES` in `office.py`, pin the AnyDoc release that reads it, and
extend `test_office_documents.py`.
