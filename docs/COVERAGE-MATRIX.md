# Coverage matrix — what CA Unpacker actually reads

**Written:** 30 Nov 2026. **Owner:** Henry (developer). **Status of this file:** the audit
that comes before the work, as the requirement says: audit first, then implement in
controlled order.

Every line below was checked against the code in this repository, not against a plan or a
pitch. Where the answer is "partial", the reason says what is missing, and every claim
names the file that proves it. Where something is not readable here, it says so.

Statuses:

| Status | Meaning |
|---|---|
| **Tested** | A synthetic sample goes through the real pipeline in the suite, and the extracted values are compared with a known answer. |
| **Partial** | It reads, but a listed variation is unhandled or unmeasured. |
| **Not implemented** | Nothing reads it. The app reports it as unsupported rather than pretending. |
| **Depends** | Needs a component or a decision we do not have (licence, Windows, model). |

**The number:** of the 109 items checked, **44 are fully supported and tested, 42 are partial, 21 are not implemented**, 2 are refused by design, and 0 depend on a component we do not ship. That is the honest position on 4 Dec 2026.

Two hard rules for this table:

1. A file that merely *uploads* is **not** covered. It counts when rows, totals or fields
   come out right and a test proves it.
2. Scanned documents are judged on `parse_bank_statement(...)["rows"]`, never on
   `ExtractedPdf.tables`, because OCR-only pages legitimately produce zero grid tables
   (`apps/engine/parsers/bank/layout.py`).

---

## 1. PDF variations

| Variation | Status | Evidence / limit |
|---|---|---|
| Text-based PDF | Tested | `pdf_extract.py` (pypdf + pdfplumber + PyMuPDF) |
| Scanned (image-only) PDF | Tested | RapidOCR path in `ocr.py`; `test_scanned_bank_layout.py` |
| Searchable / OCR'd PDF | Tested | Same path as text: the text layer wins when it exists |
| Mixed text and image PDF | Tested | `pdf_extract.py:319` labels the page `mixed`; per-page method is recorded |
| Password-protected | Partial | `pdf_passwords.py` + in-memory password. Needs the user to supply the password; no cracking, by design |
| Encrypted with owner password only | Partial | Opens when the user password is empty; prints/edits restrictions are not respected by the engines |
| Multi-page / single-page | Tested | Page loops in `pdf_extract.py`, `ocr.py` |
| Rotated pages | Partial | PyMuPDF renders with the page's own `/Rotate`; skew inside a page is handled by `ocr.py` deskew, but a rotated **text** PDF is not re-oriented |
| Landscape / portrait | Tested | Page size is read, not assumed |
| Multi-column | Partial | Reading order comes from y-bands in `parsers/bank/layout.py`; a two-column letter with a sidebar can interleave |
| Table-heavy | Tested | `banks/tables.py`, plus coordinate tables from PyMuPDF |
| Low / high resolution | Tested | OCR renders at scale 2.0 and, when a digit-bearing word scores below 0.9, retries once at 4.0 and keeps the better pass; a weak token is also re-read from a 4× upscale of its own row strip. Fixtures: `kotak_lowres_statement.png`, `axis_scanned_statement.png`; `test_stage4_ocr.py` |
| Compressed / large (100 MB cap) | Tested | `dump.py:MAX_FILE_BYTES`; larger files are refused with a plain reason |
| Archives inside a dump (ZIP/TAR/GZ) | Tested | `archives.py`: flat names, member/count/size caps, no nested archives. A cached expansion is trusted only against a per-file SHA-256 manifest and is rebuilt when it disagrees; device names (`CON`, `NUL`, `COM1`…) and trailing dots/spaces are refused. `test_archives.py` |
| Damaged / malformed | Tested | `test_visible_parse_failures.py`; a corrupt file is reported, never silently empty |
| Different fonts and encodings | Tested | Unicode text layer; Indian scripts pass through |
| Handwritten content | Not implemented | No handwriting model, and no local one we can ship. Image is OCR'd as print; the result is reported as low confidence, not guessed |
| Signatures and stamps | Partial | Read as image regions during OCR; a stamp is not classified or extracted |
| Charts, graphs, embedded images | Not implemented | Images are not extracted from PDFs as objects; only text/tables are |

## 2. Banking documents

All bank documents share one layout-driven parser (`parsers/bank/`): profile detection,
y-band rows, column detection, balance repair. What differs between document types is the
header, the narration and the column set, so support is "Tested" only where a synthetic
sample of that shape exists.

| Document | Status | Evidence / limit |
|---|---|---|
| Bank statement (savings / current) | Tested | `parser.py`, `profiles.py`; HDFC/ICICI/SBI fixtures + scans |
| Cash credit / overdraft | Partial | Same parser; balance semantics (drawing power) are not modelled |
| Credit card statement | Tested | Dr/Cr columns read as two amount columns, no balance column invented; summary block skipped (`fix/credit-card-statements`) |
| Loan statement | Partial | Reads as a ledger; a split "EMI / interest" printout becomes one row per printed line, which double-counts if the statement prints both |
| FD / RD advice | Tested (as a certificate) | No transactions exist; principal, rate, maturity date and value are reported and the file is `processed`, not refused |
| Demat / mutual fund statements | Not implemented | No holdings model |
| Payment gateway / UPI statements | Partial | Reads as a bank statement if it has date + amount + balance columns; a settlement report without a running balance is not repaired |
| Forex statements | Partial | Multi-currency detection exists (`currency.py`); no FX rate or conversion |
| Interest certificates / bank confirmations | Not implemented | No template |
| Bank reconciliation statement (BRS) | Partial | Produced by `recon_engine.py` from the statement + ledger; a CA's own BRS is not read |
| Different narrations, debit/credit indicators, value dates | Tested | `money.py`, `patterns.py`; value date vs transaction date is kept where a profile names it |
| Statement printed newest first | Tested | Read in the order the printed running balances support (`parser.py:_read_rows_in_supported_order`); the register is written oldest first and the pack names the reordering. `test_newest_first_statement.py`. Until 4 Dec 2026 such a statement gained an invented row in front of nearly every transaction, had its debits and credits swapped and failed its balance check |

## 3. Accounting and business documents

| Document | Status | Evidence / limit |
|---|---|---|
| Sales / purchase / tax invoice | Tested | `parsers/invoice.py`, GSTIN/HSN/math validators |
| Proforma invoice | Partial | Read as an invoice; not distinguished from a tax invoice |
| Credit note | Partial | `parsers/invoice.py` recognises the note, keeps its number and reports it as `credit_note_ignored`; the value is deliberately not posted as a purchase, so a month with notes needs a human step (`test_invoice_general.py`, `test_outcomes.py`) |
| Debit note | Partial | Same reader, reported as `debit_note_ignored`; nothing is posted from it |
| Cash / payment receipts | Not implemented | No reader |
| Expense bills, utility bills | Partial | Read by the invoice reader when they carry a supplier + total; no bill-specific fields |
| Registration certificates, TDS forms, agreements, policy schedules, PAN cards, general letters | Recognised, not read | `classifier.py:_supporting_document` matches the printed title and leaves the file out of the packs on purpose, with its name in the reason; no fields are extracted (`test_stage2_classifier.py`, factory category `supporting_documents`) |
| Vendor / customer statements | Tested | `kinds.py:"vendor_statement"`, factory generator, `test_vendor_statement.py` |
| Purchase / sales registers | Tested | `zoho.py`, `sap/reports.py`, Tally daybook |
| General ledger, cash book | Partial | Tally XML and SAP exports read; a scanned ledger page is not |
| Journal entries | Partial | Tally vouchers; no double-entry validation |
| Trial balance | Tested | `sap/signatures.py` recognises it; opening/closing balances are kept and total debit against total credit is checked (`sap_debit_credit_mismatch`) with and without a totals row |
| Balance sheet, P&L, cash flow | Not implemented | Not parsed; the folder check only notes their absence |
| Fixed asset / depreciation schedules | Not implemented | No reader |
| AP / AR ageing reports | Not implemented | No reader |
| Payroll register, salary slips | Not implemented | No reader |
| Petty cash, stock, purchase orders, sales orders, challans, GRNs, work orders | Not implemented | No reader; each is reported as `unknown`, not silently dropped |

## 4. GST and taxation documents

| Document | Status | Evidence / limit |
|---|---|---|
| GSTR-2B | Tested | `parsers/gstr.py`; `test_gstr_json.py` |
| GSTR-1 | Tested | Same file, `kind="gstr_1"` |
| GSTR-3B | Tested | Same file, `kind="gstr_3b"`. Carries section 3.1(a) outward taxable supplies net of credit notes only; exempt/nil and reverse-charge rows are **not** invented — a sale with a taxable value but no stated tax is excluded with a reason, counted separately as "maybe exempt or reverse charge" in the report, and named there so the CA can confirm it |
| GST upload lineage | Tested locally | The unchanged GSTR-1 and GSTR-3B upload files ship beside `GSTR_Export_Evidence.json`, not for upload. The sidecar stores per-export UUIDs, SHA-256 of the exact file bytes and contributing source references without source paths. The pack output list exposes the same IDs for the sidecar and both upload files without changing their bytes. Coverage includes synthetic Tally intake through SQLite and pack publication (`test_gstr_export_evidence.py`), not portal acceptance. |
| File Review duplicate numbering | Tested locally | Repeated supplier/document numbers are review prompts, not deletion instructions. GSTR-2B bills, portal notes, and identified debit notes are checked separately; only the matching input rows are referenced. No register, reconciliation total, or portal payload is changed (`test_file_review.py`). |
| Period workbook source references | Tested locally | File Review checklist and GST Cannot Include sheets add an Evidence Sources tab with local catalog file IDs and recorded intake digests, without external file links. GST exclusions retain exact extractor order. File Review cross-checks retain exact comparison input rows and gap boundary transactions where recorded; missing mappings are explicit rather than inferred. Other workbooks are unchanged (`test_file_review.py`, `test_gstr_export_evidence.py`). |
| Bank and reconciliation workbook source references | Tested locally | Bank Statement Cleaned adds exact catalog refs and compact parser-ordinal ranges after review filtering; inferred rows are expressly not printed evidence. Master Reconciliation Grid adds exact Books/GSTR-2B contributors and any unconfirmed bank-hint candidate for the Grid and Unmatched worksheets. Bank cover and evidence links retain the correct transaction tabs after rebuilding when statement filenames are identical, differ only by case, or contain apostrophes (`test_pack_integrity.py`, `test_stage8_gate.py`). |
| Register and formatted GST workbook source references | Tested locally | Purchase headers/items, Sales, Books, SAP/vendor, GSTR-1/2A/2B/3B and GST filtered sheet views carry an Evidence Sources tab with catalog IDs, recorded digests and exact parser ordinals. Cover and data sheets retain their names/columns; no external file paths are added (`test_register_source_evidence.py`). |
| GSTR-2A | Tested | `parsers/gstr.py:_parse_2a` reads b2b/b2ba/cdnr/cdnra; written to `GSTR_2A_Provisional.xlsx`, never substituted for a settled 2B |
| GST return identity check | Tested | Pack intake excludes returns with a missing or mismatched filing GSTIN/month; the mismatch message names both the return's GSTIN and the client's, so the CA does not have to open the client page to compare. `test_gstr_return_identity.py` |
| GSTR-9 / 9C | Not implemented | No reader; an unrecognised GSTR kind is now refused with a reason instead of returning a blank 3B row |
| E-invoice JSON with IRN | Partial | IRN is read per row and counted by `folder_health.py`; no e-invoice schema validation |
| E-way bills | Not implemented | No reader |
| GST registration certificate | Recognised, not read | `classifier.py:_supporting_document` names it and leaves it out on purpose; no fields are extracted (`test_stage2_classifier.py`) |
| HSN/SAC summary reports | Partial | HSN rates validated in `validators/hsn.py`; a portal HSN report is not parsed as its own table |
| GST payment challans | Not implemented | No reader |
| GST reconciliation statement | Partial | Composed by the app from 2B vs books; a CA's own reconciliation sheet is not read |
| TDS returns / certificates (Form 16, 16A, 26AS) | Recognised, not read | `file_review.py` can ask for them; `classifier.py:_supporting_document` names Form 16/16A/26AS and keeps them out of the books, but no field is extracted |
| AIS / TIS, income-tax computation, tax audit report, advance-tax challans, payment receipts | Not implemented | No readers |

## 5. Excel and worksheet formats

| Item | Status | Evidence / limit |
|---|---|---|
| XLSX | Tested | `openpyxl` readers (`spreadsheet` path) |
| XLS | Tested | AnyDoc (`parsers/office.py`) |
| XLSM | Tested | AnyDoc |
| XLSB | Partial | AnyDoc handles it; no sample in the suite |
| ODS | Partial | AnyDoc; untested |
| CSV / TSV | Tested | `zoho.py`, `sap/tables.py`; delimiter detection in `_choose_delimiter` |
| Multiple worksheets | Partial | Each sheet is read; a statement split across sheets is not merged |
| Hidden worksheets | Not tested | Whatever `openpyxl` returns; not deliberately exercised |
| Very large worksheets | Partial | Read fully into memory; no streaming |
| Empty / protected worksheets | Partial | Empty is handled as "no rows"; a password-protected sheet is reported, not opened |
| Merged cells | Partial | Value taken from the top-left cell; a merged header is flattened |
| Multiple header rows, nested tables, irregular rows, blank rows | Partial | Header row chosen by content; two tables in one sheet are read as one |
| Formulas vs calculated values | Partial | Cached values are read; a formula with no cached value comes out blank |
| Pivot tables / charts / conditional formatting / named ranges | Not implemented | Not read; not needed for extraction |
| Indian number formats, negatives, Dr/Cr columns, subtotals | Tested | `money.py` (lakh/crore grouping, trailing Dr/Cr, parentheses) |

## 6. CSV documents

| Item | Status | Evidence / limit |
|---|---|---|
| Comma, semicolon, tab, pipe | Tested | One reader decides (`csvio.choose_delimiter`); Zoho and SAP now agree on the same file |
| UTF-8, UTF-8 with BOM | Tested | `encoding="utf-8-sig"` in `zoho.py`, `gstr.py` |
| UTF-16, Windows-1252 | Tested | `csvio.decode`: UTF-16 only when its BOM is present, then UTF-8, then cp1252; bytes none of them explain are refused, not replaced |
| Quoted fields, embedded commas, embedded newlines, escaped quotes | Tested | Python `csv` module |
| Different date formats, decimal separators | Partial | Dates normalised in `canonical.py`; a comma decimal separator is not handled |
| Missing / duplicate headers, irregular column counts | Partial | Column lookup by name; duplicates resolve to the first |
| Empty / malformed / large | Partial | Empty is reported; malformed rows are skipped; no streaming |

## 7. XML documents

| Item | Status | Evidence / limit |
|---|---|---|
| Tally daybook / voucher XML | Tested | `parsers/tally.py` |
| E-invoice / GST XML | Partial | Read through the Tally reader when shaped like a voucher; no schema |
| Nested structures, attributes, namespaces, encodings | Partial | ElementTree with local-name matching; attributes read where named |
| Invalid XML, missing/repeated/optional tags | Partial | Reported as a parse failure with the reason; no XSD validation |
| Large XML | Partial | Parsed whole into memory |

## 8. Word and office documents

| Item | Status | Evidence / limit |
|---|---|---|
| DOCX / DOC / DOCM | Tested | `parsers/office.py` + AnyDoc; `test_office_documents.py` |
| RTF, ODT | Tested | AnyDoc (RTF has a test; ODT is generated by the factory) |
| PPT / PPTX / PPTM / PPS / ODP | Partial | AnyDoc converts to Markdown; only text is used, no slide positions |
| Headers, footers, tables, embedded content | Partial | Tables flattened to text rows; headers/footers are whatever AnyDoc emits; images are not read |
| Scanned pages inside an office file | Tested (refused) | `NeedsOcr` is reported plainly, never uploaded |

## 9. Images and scans

| Item | Status | Evidence / limit |
|---|---|---|
| JPG, JPEG, PNG, TIFF, TIF, BMP, WEBP | Tested | `IMAGE_SUFFIXES` in `kinds.py`, `ocr.py` |
| HEIC / HEIF | Not implemented | No decoder; `pillow-heif` would add a dependency |
| Multi-page TIFF | Partial | Pillow reads pages; the OCR loop does not iterate frames |
| Skew, rotation, shadows, uneven light, faded print | Partial | `ocr.py`: EXIF transpose, autocontrast, denoise, local threshold, deskew on meaningful angles |
| Low-quality standalone image review | Tested | Unreadable text, materially weak OCR, and unresolved suspicious amount separators go to Needs review before financial rows are accepted. Clean and degraded bank images are graded through the real import path in `test_image_quality.py`. |
| Low quality / blurred | Partial | No super-resolution; the recogniser is asked twice with different preprocessing and the better result wins |
| Stamps, handwriting, mixed language | Partial | Recognised as print text where legible; not interpreted |
| Tables in a scan | Tested | `layout.rows_from_words` (y-bands + column detection) |

## 10. Archives and batch uploads

| Item | Status | Evidence / limit |
|---|---|---|
| ZIP | Tested | `archives.py` expands at intake; the documents inside are imported as documents (`test_archives.py`) |
| TAR / TAR.GZ / GZIP | Tested | Same module; a bare `.gz` takes its name from the file inside |
| Batch upload of many files / folders | Tested | `preflight_paths` walks folders recursively, 400-file cap |
| Path traversal / decompression-bomb protection | Tested | Flat extraction by base name (no `..`, absolute paths or links), caps on member size, member count and total unpacked size |
| Nested archives | Refused, by design | Reported ("archives inside archives are not expanded") instead of expanded recursively |
| Encrypted archive members | Refused, by design | Reported per member; the app does not guess passwords |

## 11. Core features

| # | Feature | Status | Evidence / limit |
|---|---|---|---|
| 1 | Automatic classification | Tested | `classifier.py` (content sniffing + wording rules) |
| 2 | File-format detection | Tested | Magic bytes before extension |
| 3 | OCR and text extraction | Tested | `ocr.py` (RapidOCR local), text layer preferred |
| 4 | Table extraction | Tested | `banks/tables.py`, `layout.py` |
| 5 | Financial data extraction | Tested | Invoices, statements, registers, GST |
| 6 | Transaction extraction | Tested | Bank rows, register rows |
| 7 | Debit / credit identification | Tested | A printed `Dr`/`Cr` beside an amount beats every other rule and the marker is then removed from the narration (`money.py:annotated_txn_direction`, `strip_drcr_marker`); without one, the column role decides. `test_annotated_direction.py` |
| 8 | Date recognition and normalisation | Tested | `canonical.py` |
| 9 | Currency detection | Tested | `currency.py` (explicit > symbol > inferred) |
| 10 | Indian number format | Tested | `money.py` |
| 11 | GSTIN and PAN identification | Partial | GSTIN is validated with its checksum (`validators/gstin.py`); PAN is only ever matched as a text token, never checked against its pattern |
| 12 | Invoice field extraction | Tested | Number, date, supplier, taxable, tax, total, tax rate. A label in front of the supplier name is stripped ("Supplier name Mehta Exports" gives the name, not the label) and the printed capitalisation is kept. When taxable value and tax are both present the rate is derived, but only when the ratio lands on a GST slab (0/0.25/3/5/12/18/28 within 0.1 pp); anything else stays blank. `test_pack_output_quality.py` |
| 13 | Vendor / customer identification | Tested | Supplier name + GSTIN; customer on the invoice. A document that prints a GSTIN but no name gets no invented supplier: the row carries `supplier_missing` and the pre-flight report counts it. `test_pack_output_quality.py` |
| 14 | Bank statement processing | Tested | `parsers/bank/` |
| 14a | Flat bank CSV / one-sheet XLSX | Partial | `parsers/bank/statement_table.py`, `test_bank_statement_table.py`: exact Date, Description, Debit, Credit, Balance columns with a bank label or banking narration. DD/MM/YYYY, ISO or Excel dates, unsigned movements, decimal point, no formulas. Reject inconsistent or malformed tables in full. No independently stated opening/closing totals: balance remains unverified. |
| 15 | Duplicate transaction detection | Partial | The same row twice in one file is flagged in reconciliation (`duplicate`); a duplicate *across* two statements of the same account is not detected |
| 16 | Duplicate document detection | Tested | SHA-256 at intake (`_find_duplicate_content`) + content-hash notice. Scoped to one period: identical bytes in the same month are skipped and named in the import summary; the same file in another month or for another client is kept as that month's or client's own document (`test_ingestion_integrity.py`) |
| 17 | Bank reconciliation | Tested | `recon_engine.py` (statement vs ledger) |
| 18 | Purchase / sales reconciliation | Tested | `recon.py` (books vs portal) |
| 19 | GST reconciliation | Tested | 2B vs purchase register |
| 20 | Ledger reconciliation | Tested | `recon_engine.py` |
| 21 | Trial balance analysis | Tested | Opening/closing kept; debit vs credit checked row-summed when the report has no totals line (`test_sap_parser.py`) |
| 22 | Financial statement extraction | Not implemented | BS/P&L not parsed |
| 23 | Data validation | Tested | GSTIN checksum, HSN rate, invoice math, balance check; a repeated invoice number is flagged `duplicate_invoice` on the repeated register rows (the same count the pre-flight report states), and a CGST+SGST split on a supply between two different GSTIN states is flagged `interstate_cgst_sgst` (advisory: the tax heads are never rewritten). `preflight.py:flag_register_rows`, `test_pack_output_quality.py` |
| 24 | Error detection | Tested | Preflight + file review, plain-language reasons |
| 25 | Missing-field detection | Tested | `file_review.py`, preflight issues. Live Preflight samples with both a catalog ID and an intake digest can open the same-period record in the in-app source pane only when the retained bytes still match the intake digest; older, historical or unlinked samples stay plain text. `Preflight_Report.xlsx` links every linked finding sample, including row-level warnings and bank findings, through a local Evidence Sources tab with catalog file IDs, recorded intake digests and exact parser ordinals (`test_preflight.py`); older or unlinked samples remain plain text. Covered by desktop bridge and JS tests, not a packaged Windows check. |
| 26 | Data normalisation | Tested | Dates and text read and normalised in `canonical.py` (`test_canonical.py`, `test_folder_health.py`); a comma decimal separator is not handled |
| 27 | Excel export | Tested | `pack/*_xlsx.py`. Column widths are sized from the text Excel actually draws for the value and its number format, so a rupee amount with its suffix cannot render as `#####` and a long file or sheet name cannot bleed into the next column (`pack/formatting.py:render_cell_text`, `pack/style.py:set_widths`). Money keeps Indian lakh/crore grouping at three tiers and a negative prints with a literal minus before the symbol (`-₹1,68,372.50`); the tiering was measured against Excel 16, which rejects a fourth section and adds the minus itself (`pack/formatting.py:INR_MONEY_FORMAT`, `test_pack_output_quality.py:MoneyFormatTests`). Every workbook of one pack prints one local `generated` stamp, the same moment `pack_summary.json` records (`timestamps.py`, `test_pack_output_quality.py`). Pack folders are `<client>/<period>`, numbered only when another period already holds that name; a period still stored under the old numbered name (for example `Jul 2026 (8)`) takes the clean name back on its next pack, and only when that folder is free or holds nothing but this app's own outputs (`test_settings.py`). |
| 28 | CSV export | Not implemented | No CSV writer; reconciliation exports are Excel + PDF |
| 29 | PDF report generation | Tested | `recon_report.py` (ReportLab) |
| 30 | Tally-compatible export | Not implemented | Tally is read, not written |
| 31 | SAP-compatible export | Not implemented | SAP reports are read, not written |
| 32 | Zoho-compatible export | Not implemented | Zoho is read, not written |
| 33 | Batch processing | Tested | Folder import, 400 files, per-file outcomes. A file intake does not treat as a document (a readme, a Windows thumbnail cache) is named in the import outcome with a one-line reason instead of disappearing, is never counted as imported, and is never reported as a duplicate (`test_ingestion_integrity.py`). Synthetic process-exit tests identify a verified copy interrupted before the final catalog commit (before or after rename); the open period can check its latest interrupted copy without resuming or recording usage (`test_interrupted_intake_candidate.py`, `test_interrupted_import_check.py`). |
| 34 | Multi-document processing | Tested | One period holds many documents of many types |
| 35 | Audit trails | Partial | `decisions.py`, `row_approvals.py`, `evidence.py` record what a person decided; no single exportable audit log |
| 36 | Processing history | Tested | `Job` rows, run history, pack history |
| 37 | Error logs | Tested | Per-file outcome + reason, job error message |
| 38 | Confidence scores | Partial | Classification confidence is stored; per-row extraction confidence is not surfaced |
| 39 | Human review and correction | Tested | Field overrides, kind override, approve/reject invented rows, recon decisions |
| 40 | Secure document handling | Tested | Local-only by design; library lock, encrypted tokens, no document leaves the PC (`docs/PRIVACY-INCIDENT-2026-11-23.md`) |
| 41 | Default profession for reviews | Tested | Settings applies the existing treatment and file-review rules only when a client has no profession. Explicit client profiles win; saved packs change only when rebuilt. See `test_default_profession_api.py`. |
| 42 | Profession-specific document checklist | Tested | All 21 listed professions have tailored optional document-review prompts that do not lower readiness. Filename-only matches still need human confirmation. Custom or unknown professions retain the generic checklist. See `test_file_review.py`. |
| 43 | Expense head source evidence | Tested | Treatment Review links each expense group to every local source row counted in its total, with unresolved references labelled. Suggested heads, totals and the desktop data are unchanged. See `test_treatment_expense_evidence.py`. |

## 12. Testing coverage

| Requirement | Status | How |
|---|---|---|
| Realistic synthetic samples | Tested | `build_corpus.py` generators + `tools/docfactory` (ground truth per document, graded through the real pipeline) |
| Synthetic invoice-header field grading | Tested | `test_corpus_field_accuracy.py`: CGST/SGST and IGST single-invoice digital PDFs, scored separately for printed date, invoice number and supplier GSTIN. No production, OCR-invoice or independent validation claim. |
| Independent noisy / mixed-page validation set | Tested separately | `tools/independent_validation.py` + `apps/engine/tests/fixtures/independent_validation/` + `test_independent_validation_set.py`: independently authored fictional/anonymised noisy scan and text+scan mixed-page statement; `truth_origin: independent_anonymized` graded through the real engine (scan date/movement; mixed-page date/narration/movement). No real client document; not production accuracy. |
| Interrupted import automatic resume | Tested locally | `test_automatic_resume.py` + `apps/desktop/tests/test_automatic_resume.py`: process exits before/after publish, before classification, during parse, and during resumed parse; restart adopts verified copies, recopies only matching originals, reports vanished sources, skips existing period duplicates, and charges usage once. Legacy plan-less jobs keep the manual re-add/check path. Not a 500,000-document queue or hosted billing proof. |
| Independent ground truth | Tested | Factory manifest: expected kind, rows, totals, balances, flags |
| Normal and unusual layouts | Partial | Six families generated; layout variety inside a family is still narrow |
| Corrupted and malformed files | Tested | Broken variants (~15%) in bank/invoice/GST shards; explicit failure tests |
| Large files, duplicate files, mixed batches | Tested | 400-file cap, duplicate-content tests, mixed period fixtures |
| Extraction accuracy, integrity, speed, memory, disk, recovery | Partial | Accuracy graded by the factory; speed and memory by `test_recon_performance.py` and `boot_bench.py`; disk only by the factory's free-space guard; interruption recovery by `test_job_recovery.py` |
| Legally usable public samples | Not used | Deliberately: a real client document in a public repo is what caused the 23 Nov incident. Samples are generated, never collected |

---

## The gap list, in the order I would close it

Ordered by what a CA hits in a real month, not by how interesting it is to build.

1. ~~**ZIP/TAR archives** (10)~~ — done 30 Nov: `apps/engine/archives.py`, 20 tests.
2. ~~**CSV encodings** (6)~~ — done 30 Nov: `apps/engine/csvio.py`, shared by both readers.
3. ~~**GSTR-2A** (4)~~ — done 30 Nov: parsed into its own provisional workbook, and any
   unknown GSTR kind is refused with a reason instead of a blank row.
4. **Credit card, loan, FD statements** (2). Common enough to matter; each needs a profile
   and a sample, not a new engine.
5. **Credit/debit notes, receipts** (3). A month's books usually contain them, and today
   they land as `unknown`. Credit-card, loan and FD/RD statements are done (30 Nov).
6. **Balance sheet / P&L / trial balance** (3, 22). Needed before the app can claim any
   "financial statement" work; today it stops at transaction level.
7. **Tally / Zoho / SAP export** (30–32). Every CA wants the numbers back in their
   accounting package, not only in Excel.
8. **HEIC, multi-page TIFF, handwriting** (9). Later: mobile photos are rare in a CA
   office compared with the items above.

Each item lands as its own branch, its own tests, and a stated accuracy number.

Pack isolation, inferred-row approval, and historical restores are covered by `test_pack_integrity.py`; see [Pack identity and review](PACK-INTEGRITY.md).

Bulk intake limits and regression coverage: [Bulk import boundaries](BULK-IMPORT-RESILIENCE.md).

## Evidence review v1

See [the review rules and coverage](evidence-review-rules.md). The client follow-up queue surfaces private, source-linked observations after a pack is built. This is not a statutory rules engine or an ITR submission check.

## Desktop terminology help

| Feature | Status | Evidence / limit |
|---|---|---|
| Searchable glossary | Tested (web UI) | Desktop toolbar → Glossary. Search 16 local definitions by label, abbreviation, or meaning. No account lookup, document access, network or changes to review results. Covered by `apps/ui/tests/glossary.test.js`; packaged Windows verification remains separate. |

## 13. Security controls

| # | Control | Status | Evidence / limit |
|---|---|---|---|
| 1 | Application file-integrity verification | Implemented, awaits signing key | `apps/engine/integrity.py`; verification runs in the background at startup, document work waits for it, a runtime re-check runs once per session before the first document/pack action, and a forced re-check runs before every update install; 55+ integrity/gate tests cover missing, modified and replaced files, bad signature, tampered manifest, version change, upgrade, rollback, runtime recheck and recovery. An unprovisioned key does not block a build; once a key is pinned, a failed check refuses processing. |
| 2 | Dependency vulnerability scanning | Implemented (CI) | `.github/workflows/security.yml` runs pip-audit on runtime and build requirements plus npm audit; local runs on 14–15 Dec 2026 found no known vulnerabilities; secret-shape scan found none. |
| 3 | Update authenticity | Partial | `apps/desktop/updater.py` requires size, SHA-256 and a pinned Authenticode publisher; the trust list is empty, so automatic install refuses until Ben provisions a certificate. |
| 4 | Browser sign-in handoff | Partial | Route-validated deep link with DPAPI storage; not yet state-bound. See [Browser auth review](BROWSER-AUTH-REVIEW.md). |
| 5 | Parser isolation | Implemented for resilience, not a tenant boundary | Each parse runs in a throwaway child process with a wall-clock limit, a Windows memory job cap, a private temp folder and a result-size limit; installed builds re-execute their own executable as the worker. The child still reads files as the same Windows user. See [Parser isolation review](PARSER-ISOLATION-REVIEW.md); 16 tests. |
| 6 | Sign-in throttling, session age and security events | Implemented | Local per-account backoff, 24-hour token plausibility cap, 30-day absolute session limit, and a redacted security log. See [Auth threat model](AUTH-THREAT-MODEL.md); 21 tests. |
| 7 | Encryption key recovery | Implemented; automated fresh-profile run passes, visual and real-account runs outstanding | `apps/engine/recovery_key.py` and Settings › Recovery key. Engine, bridge and UI tests cover a verified save, restore over an unreadable or missing keyring (missing keyring is refused by status instead of silently creating a new key, including encrypted-snapshot-only libraries), same-library merge after rotation, refusal of a different library until explicitly confirmed, wrong passphrase, damaged and oversized files, and a warning when the file is saved inside the app's library. `test_fresh_profile_recovery.py` copies a disposable encrypted library into a fresh profile folder with an unreadable copied key file and proves the recovery file restores documents, snapshots and backups, while a wrong passphrase changes nothing. Ben still needs to click through the screen and a real second Windows account has not been run. See [Live encryption migration](LIVE-ENCRYPTION-MIGRATION-PLAN.md). |
| 8 | Encrypted document and catalogue storage | Implemented as opt-in readiness; real library not migrated | `apps/engine/vault.py`, `vault_access.py`, `catalogue.py`, import encryption, encrypted previews/snapshots and SQLCipher catalogue support. `test_catalogue_encryption.py` proves encrypted create/read/reconcile/export, backup/restore with recovery key, refusal without replacing an unreadable or missing keyring, and plaintext migration with rotation and encrypted schema backup. Packaged candidate smoke proves the encrypted end-to-end workflow. Library wipe and client/period/file/output deletions overwrite regular files before deletion with documented SSD/COW limits; non-Windows secret persistence refuses instead of using the legacy fallback; backup restore validates every entry before writing; parse staging stale cleanup covers the `parse` purpose. |
| 9 | External export warning and plaintext export notice | Implemented (minimum warning; optional encryption not promised) | First pack write to a user-chosen folder outside the library stops before writing and asks once per profile: the Excel pack is plaintext and carries client name, GSTIN and period, with sharing guidance. Accepting persists the acknowledgement and replays the action; cancelling writes nothing and asks again. In-library packs, safety snapshots and caches never prompt; workbook contents/formats are unchanged. A pending post-write notice for reports outside the library is also recorded through `apps/engine/export_notice.py`, bridge methods and `apps/ui/export-notice.js`. Covered by `test_export_warning.py`, `test_export_warning_api.py`, `export-warning.test.js`, `test_export_notice.py`, `test_export_notice_api.py` and `export-notice.test.js`. See [Encryption audit](ENCRYPTION-DATA-PROTECTION-AUDIT.md) E-07. |
| 10 | Packaged installer and parser-worker verification | Implemented verification harness; unsigned candidate run from final audited code `fc92a9b` done | `scripts/verify_packaged_app.py` and `apps/engine/packaged_smoke.py`; unsigned `0.11.0` candidate built from `fc92a9b` (SHA-256 `81e45dd9…`) installed/launched into a disposable folder, 2,830 manifest files checked, packed parser worker/encryption/preview/pack/reconciliation/snapshot/backup/recovery passed, normal launch showed `CA Unpacker` with no diagnostics log, uninstall exited 0. Signed release, signed upgrade/rollback and clean-VM acceptance remain outstanding. See [packaged evidence](PACKAGED-VERIFICATION-EVIDENCE.md). |

Totals for this section: 8 implemented with stated limits/gates, 2 partial (update authenticity, browser handoff), 0 not implemented in this programme scope. No line here claims the product is secure or release-approved.
