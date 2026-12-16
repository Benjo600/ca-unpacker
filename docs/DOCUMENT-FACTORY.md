# Synthetic document factory

The factory builds the 20-million-document test corpus in **independent shards**,
each with its expected extraction result written from the same source values.
It is test tooling, not part of the shipped app.

```
python -m tools.docfactory plan     --target 500
python -m tools.docfactory generate --target 500 --shard-size 100 --workers 4
python -m tools.docfactory status
python -m tools.docfactory verify   --hashes
python -m tools.docfactory grade    --limit 5
python -m tools.docfactory export
```

The default root is `%LOCALAPPDATA%\CAUnpackerTestFactory` (override with
`--root` or `CA_FACTORY_ROOT`). Generated documents are never written into the
repository and are never committed. To resume a run, keep its target, shard size
and seed unchanged. Use a new root for a different plan.

## Shard layout

```
02_GENERATED_DOCUMENTS/shard-000123/
    docs/                # only documents; this is the app's input
    manifest.json        # ground truth: expected rows, totals, balances, flags
    manifest.csv         # the same rows for a human in Excel
    _factory.json        # completion marker: count, bytes, seed, hashes
```

The app is only ever pointed at `docs/`. The manifest sits outside it, so
expected answers cannot be ingested as input.

## Truth by construction

`tools/docfactory` imports the generators in `build_corpus.py`; it does not
re-implement them. Every document is written from values the generator already
knows, and the shard manifest records `doc_id`, path, category, seed, SHA-256,
size, expected kind, outcome, rows, line items, debit/credit/value/taxable,
balance status and flags.

A shard is built in a staging folder and renamed into place only after the file
count, sizes and (optionally) hashes agree. `--continue` behaviour is therefore
simple: a folder that exists is a folder that finished.

## Allocation

| Category | Planned | Status |
|---|---:|---|
| Bank statements | 4,000,000 | supported |
| Sales and purchase invoices | 3,600,000 | supported |
| GST invoices and returns | 2,400,000 | supported |
| SAP and accounting exports | 4,000,000 | supported |
| Sales and purchase registers | 2,000,000 | supported |
| Vendor and customer statements | 1,600,000 | supported (new generator) |
| Credit and debit notes | 700,000 | supported (new generator) |
| Receipts and expense documents | 700,000 | **unsupported** |
| Supporting documents | 600,000 | supported (new generator) |
| Malformed and edge cases | 400,000 | **partial** |

Supported allocation is 18,900,000 of the 20,000,000 target. The shortfall is
reported, never padded: `allocate()` caps each category at its planned target
and leaves unsupported categories at zero.

Reasons:

* **Receipts and expenses** — no parser contract exists for them yet, so there
  is nothing honest to assert against.
* **Malformed** — partly covered: broken variants are about 15% of bank, invoice
  and GST shards. A dedicated malformed generator does not exist yet.

## Measured on 2026-12-03 (this machine)

* Validation batch of 2,000 documents (24 shards, all families): generation
  62 s with `--workers 4`, ~20.8 MB; `verify --hashes` 2,000/2,000 match.
* Continuous run with `--workers 8` sustained ≈ 1,100 documents/minute
  (≈ 1 GB per 66,000 documents); no failed shards after 665 shards.
* Grading throughput (engine processing, one worker) ≈ 34 documents/second,
  so full-corpus grading is sampled by shard rather than run over every file.
* `factory_report.py` (repo root) rolls the per-shard grade CSVs into
  module-wise accuracy, keeps a baseline in `08_REGRESSION` and writes
  `11_REPORTS/latest.md`; skipped cases stay out of the accuracy denominator
  and are always printed. Covered by `test_factory_report.py` (19 tests).
* First aggregated sample: 314 bank documents graded, 314 pass (100.00%).
* Disk arithmetic at the observed ~15 KB per document: the full 20,000,000
  target needs ≈ 300 GB, more than this machine holds free, and three
  categories (receipts, supporting documents beyond certificates, and part of
  the malformed edge cases) have no generator yet. The plan reports the
  shortfall instead of padding; the honest ceiling for one day of generation
  is set by disk and CPU, not by the allocation table.

## Measured on 2026-11-30 (this machine)

* 500 documents in 8 shards: **32.7 s** generation, 5.2 MB, ~10 KB per document.
* `verify --hashes`: 500/500 files match their manifest.
* `grade` through the real pipeline: **500/500 pass** (banks 110, invoices 100,
  GST 70, SAP 140, registers 60, vendor statements 50).
* Single-worker throughput ≈ 15 documents/second; the SAP PDF variant is the
  slowest at ~5/second. With `--workers 4` a second, independent batch of 500
  documents took 14.5 s (≈ 34/second) and also passed 500/500 when graded.
* Re-running `generate` on a finished root reports "Nothing to do" and leaves
  the existing shards untouched.
* Projection at that rate: 20,000,000 documents ≈ 370 CPU-hours and ≈ 200 GB,
  before accounting for OCR-heavy variants.

## Defects found on 2026-12-03 and closed the same day

5. **Archive truths predated archive expansion.** The intake opens zip/tar/gz
   dumps and stores each member under its own flat name; the truth still
   expected the archive's own name, so 32 graded Tally backups and the junk
   archive cases failed as "the engine stored no file with this name". The
   truth now names the stored member (unique inner names per backup), and the
   grader looks members up through `stored_name` and accepts the deliberate
   `dropped_archive` outcome. The three affected shards were regenerated with
   the corrected truth (same index, category, count and seed) and re-graded:
   the aggregate went from 99.18% (32 fails) to **3,900/3,900 pass**.
6. **Grading paid for OCR availability it did not use.** Asking
   `ocr_available()` built the whole RapidOCR engine (~14 s) every fresh
   process; a module lookup answers in ~2 ms and a broken engine now fails
   loudly at OCR time instead of downgrading a batch to "not asserted".

## Field accuracy with annotated ground truth

The corpus runner writes `corpus_field_accuracy.json` in addition to the
existing file-level pass/fail report. Factory grading keeps a per-shard JSON
copy, and `factory_report.py` rolls fresh and archived measurement CSVs into
one table by document family and truth origin.

Each field is shown as correct values divided by all annotated expected values
on measured documents. Missing or ambiguous rows stay in the denominator;
extra and inferred rows are shown separately. Exact rows align once each, and
a non-exact row aligns only if two trusted fields identify a unique counterpart
on both sides. An unavailable OCR engine excludes that document explicitly.
Synthetic bank scans with amounts-only annotations do not claim narration
accuracy. Unsupported or older manifests without row facts report no measurement.

For the synthetic single-invoice digital GST PDFs (CGST/SGST and IGST), the
manifest now records the invoice number, printed date and supplier GSTIN from
the generator inputs. The grader compares the only extracted summary within
that file (line items are not headers). If no header exists or multiple
candidate headers exist, no fields get credit, and the expected fields stay in
the denominator. Older manifests, unannotated variants and OCR invoice
documents report no invoice field measurement. Version 2 of the report still
aggregates archived version 1 transaction measurements.

The generated file count, document grade count and number of documents with
field scores are separate. These are synthetic regression scores for annotated
bank/vendor statements and invoice headers, not production accuracy or
independent anonymized validation.

A separate two-document validation set lives in
`apps/engine/tests/fixtures/independent_validation/` and is built by
`tools/independent_validation.py`, not by the factory. It contains one noisy,
slightly rotated scan and one mixed text-page/scanned-page PDF, with fictional
names, account numbers and amounts. Its manifest labels both documents
`truth_origin: independent_anonymized`; `test_independent_validation_set.py`
grades the scan on date and movement (amounts-only, as OCR narrations are not
fully trustworthy) and the mixed-page PDF on date, narration and movement.
They are reported as a separate family/origin row, never folded into the
synthetic factory score. No real client document was used.

## Defects found by the first batch1. **Vendor statements were reported as "unclassified".** `outcomes._PARSERS`
   had no `vendor_statement` entry, so a successfully parsed statement carried
   the unclassified outcome. Fixed; regression test in `test_outcomes.py`.
2. **Vendor statement rows were dropped before the pack.** They were parsed but
   never added to a register, so preflight blocked the whole period with
   "no usable rows" and no extracted rows were persisted. Fixed in
   `pipeline.py`; regression test in `test_vendor_statement.py`.
3. **SAP PDFs were byte-identical within a shard.** The PDF layout omitted the
   reference column, so files with the same row count had the same bytes and the
   intake correctly skipped them as duplicates. Fixed in `build_corpus.py`;
   regression test in `test_docfactory.py`.
4. **A GST registration certificate was reported as an unreadable bill.** The
   classifier treated any short PDF carrying a GSTIN as an invoice, so a
   certificate with no line items came back as "nothing could be read" and the
   CA was sent looking for a fault. Certificates, TDS forms, agreements, policy
   schedules, PAN cards and general bank letters are now recognised by their
   printed title and left out on purpose. Regression test in
   `test_stage2_classifier.py`; the new supporting-document generator graded
   60/60 through the real pipeline.

## Limitations

* Generation is single-process by default; `--workers` parallelises whole shards
  but the master index is still written by one parent process.
* The free-space guard uses a conservative per-document estimate and refuses to
  start a shard when the reserve would be eaten.
* `verify` re-hashes only when asked; the default check compares sizes, which is
  what makes verifying 20 million files practical.
* Office documents (`.docx`, `.xls`, `.pptx`) are not generated here yet.
