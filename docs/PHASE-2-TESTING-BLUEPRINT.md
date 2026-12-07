# Phase 2 blueprint — real-world quality and adversarial testing

Planning document only. Nothing in here has been implemented yet; statuses
are marked **IMPLEMENTED / VERIFIED / PLANNED / NOT VERIFIED** and refer to
the state as of 5 Dec 2026, when every factory and grading process is
paused. This file is deliberately not committed.

---

## 1. What we already have

**IMPLEMENTED and VERIFIED** (evidence in the repo / factory root):

* Document factory producing ground-truthed shards for 8 of 10 categories —
  `tools/docfactory`; the two missing generators are receipts/expense
  documents and a dedicated malformed-document generator.
* Real-application grading harness with per-file ground truth
  (`corpus_run.py`, `grade_parallel.py`, per-shard `manifest.json` +
  `07_RESULTS/*.csv`, cumulative baseline `08_REGRESSION/baseline.json`).
  Cumulative verified baseline at pause: **12,220 documents graded, 100%
  pass** (banks 9,514 · books 948 · invoices 534 · gst 414 · vendors 333 ·
  notes 244 · support 233).
* A full parser test suite (1,275 tests) covering text/scanned/encrypted/
  rotated PDFs, archives, Excel/XML/JSON readers, reconciliation, packs.
* Security review with 8 of 9 findings fixed (`docs/SECURITY-REVIEW-2026-12-03.md`).
* Improvement register with before/after evidence (`docs/IMPROVEMENTS.md`).
* Operational safeguards: disk reserve, generation pause policy, sandbox
  lifecycle rules, checkpoint discipline.

**The honest caveat that motivates Phase 2:** the 100% pass rate proves the
engine is consistent with the contracts the *factory* generates against.
The factory's broken variants (~15% of shards) are good, but every document
still fits a layout the engine already knows. Real-world documents will not
be so polite. That gap is what this blueprint closes.

## 2. Real-world public sample sources (researched, none downloaded)

Rule for every source: verify the licence at fetch time, record the URL and
licence in `docs/SAMPLE-SOURCES.md` when Phase B starts, and never feed a
document containing real personal data into any automated run.

| Family | Source | What it gives | Status |
|---|---|---|---|
| GST returns (authoritative) | GST portal offline tools: help page `https://www.gst.gov.in/help/offlineutility` (verified live 5 Dec); tool manuals at `https://tutorial.gst.gov.in/downloads/gstr3bofflineutility.pdf` and `invoiceuploadofflineutility.pdf` | The official CSV/Excel templates and sample JSON the government itself publishes for GSTR-1/2A/2B/3B; the portal's own schema documents | Entry points verified; exact sample-file URLs to capture in Phase B |
| GST returns (schema truth) | GSTN's published JSON schema packages (linked from the offline-tool pages) | Sample JSON payloads that must parse — the strictest legal ground truth | To verify in Phase B |
| Bank statements (PDF) | Test fixtures inside MIT-licensed open-source parsers, e.g. `github.com/marlanperumal/pdf_statement_reader` (MIT, 71★, PDF statement samples), `github.com/electrovir/statement-parser` (MIT, Chase/Citi/USAA samples) | Real PDF statements contributed as test fixtures, redacted by their authors | Repos verified live 5 Dec; per-file licence/personal-data audit needed before use |
| Bank statements (MT940/CSV) | `github.com/railslove/cmxl` (MIT, MT940/MT942 samples), `github.com/sandermarechal/jejik-mt940` (MIT) | Real SWIFT statement formats — useful for the CSV/Excel bank exports the engine already reads | Repos verified live 5 Dec |
| Invoices | GST portal's own invoice-upload CSV/Excel templates (see offline tools above); Microsoft/Google Docs invoice templates (their standard template licences permit use of the templates, not redistribution of the template file itself — check per template) | Layout-diverse real invoice templates | To verify per template in Phase B |
| Tally exports | Tally's bundled sample company ("TallySample" data ships with the product) — extracted only on a machine with a licensed copy, used internally, never redistributed | Authentic Tally XML export structure | Planned; licence is internal-use |
| SAP exports | SAP Help/community documentation sample files (template XLSX/XLSX exports referenced in SAP Help) | Authentic column layouts for GL, AP/AR aging, trial balance | To verify in Phase B |
| Zoho exports | Zoho Books' built-in sample organisation (ships with a trial account), used internally | Authentic Zoho export shapes | Planned; internal use |
| Registers, statements, notes | Derived from the GST portal templates + the open-source fixtures above (a credit note is a document type inside the same templates) | Same licensing position as their parent sources | Derived |
| Supporting documents | GST registration certificate samples published in GSTN user manuals (PDF pages inside the tool manuals above) | Authentic certificate layout | To verify in Phase B |

**Personal/confidential-data risk:** bank statements in the wild contain
real account numbers and names. Rule for Phase B: only fixtures published
*as test fixtures by their authors* are used, every file is recorded with
its origin, and anything ambiguous is excluded. The app itself never
uploads client data — that invariant is already enforced and tested.

## 3. Adversarial synthetic testing (designed, not yet built — PLANNED)

Every case keeps the ground truth computable by construction: we know what
the correct answer is because we wrote the defect into the document.

**Layout adversaries (PDF/Excel):**
1. Columns reordered or renamed within legal meaning ("Particulars" for
   narration, "Dr" as a column header).
2. Header row repeated mid-table; a totals row in the middle.
3. Table split across pages with repeated headers and a page-level footer
   that looks like a data row.
4. Money columns with mixed alignment; amounts hugging the wrong edge.
5. Two tables stacked on one page (statement + charges summary).
6. Narration wrapping to three lines with the amount on the first line only.
7. A scan where the stamp overlaps the amount column (partial occlusion).
8. Rotated pages (90°/180°) and skewed scans (the engine claims deskew —
   test at 2°, 5°, 8°).
9. Low-resolution scans (72/100 dpi) and high-DPI phone photographs.
10. Very large documents: 200-page statements, 5,000-row Excel, 20 MB PDFs.

**Number and date adversaries:**
11. Indian grouping (`1,23,456.00`) vs western (`123,456.00`) vs plain
    (`123456.00`) vs trailing-minus (`1,234.00-`) vs parentheses.
12. Negative amounts, credit balances in debit columns, zero-value rows.
13. Foreign currency lines (USD/EUR/AED) inside an INR statement, with and
    without a currency column; `Rs`/`₹`/`INR` variants.
14. Date formats: `01/07/2026` vs `07-01-2026` vs `01 Jul 2026` vs `2026-07-01`
    vs `01.07.26` — in the same document (ambiguity must be flagged, not guessed).
15. Amounts with a thousand-separator dot and comma decimal (`1.234,56`) —
    the engine does not handle this today (coverage matrix row 26 admits it).

**GST adversaries:**
16. Missing GSTIN; GSTIN with a broken checksum; lowercase GSTIN; GSTIN with
    spaces.
17. Wrong tax amounts (CGST+SGST ≠ stated total; IGST at a non-standard rate);
    tax stated but rate unstated; exempt line inside a taxed invoice.
18. Duplicate invoice numbers with different amounts; two suppliers sharing
    one invoice number.
19. Credit note referencing an invoice outside the period.
20. Reverse-charge wording ("RCM payable by recipient") with zero tax.

**Structural adversaries (formats):**
21. Malformed CSV: unbalanced quotes, embedded newlines, BOM, semicolon
    delimiters, trailing commas, encoding flips mid-file.
22. Malformed XML/JSON: truncated files, duplicate keys, NaN, deeply nested,
    wrong schema version, arrays where objects are expected.
23. Malformed Excel: formula cells masquerading as values (`=SUM(A1:A9)` as a
    balance), dates stored as text, numbers stored as text, merged header cells.
24. Password-protected PDFs (open with the provided password, wrong password,
    empty-password owner-only).
25. Damaged files: truncated PDFs, corrupt ZIP central directory, a ZIP that
    is really a renamed EXE (must be refused, never executed), an archive
    with 10,000 members (must hit the cap cleanly).
26. Mixed-content ZIP: bank PDFs + invoices + a .heic + a .pages + a 100 MB
    member (the caps must produce one clear refusal per file, not abort).
27. Unicode adversaries: Hindi/Tamil narrations, zero-width characters,
    full-width digits, RTL text, `﷼`-style currency glyphs, emoji in
    narrations, a filename in Unicode with trailing spaces.
28. Misleading content: a narration that says "CHQ 123456" but the cheque
    column is empty; a "Closing Balance" line that is not the last row; a
    forged header claiming HDFC on an SBI-format statement.

**Execution safety:** adversaries challenge parsing only — no macros, no
embedded executables, no exploits against the PDF/Excel reader libraries
beyond malformed-but-safe structures; everything runs inside the existing
sandbox with the archive caps already enforced by `archives.py`.

## 4. Cross-format consistency (PLANNED)

The strongest test in the set: one financial truth — say one month of one
firm — rendered as (a) text PDF, (b) scanned PDF, (c) CSV, (d) Tally XML,
(e) Excel, (f) GSTR-2B JSON. The engine must produce the same rows, totals,
balances and flags from every representation (format-legal differences
allowed and expected: a scanned PDF may lose OCR confidence and must *say*
so, not differ silently). Ground truth is the single ledger the generator
starts from — not any of the renderings, and never the engine's own output.
Success criterion: identical parse results across formats for ≥99% of rows,
with every difference explained by a recorded, legitimate format limit.

## 5. Quality measurement — the scorecard (PLANNED as automation)

Measured per family, per batch, recorded into the cumulative baseline so
trends are visible:

| Metric | How it is measured independently |
|---|---|
| Field-level extraction accuracy | Ground truth carries every expected field per document (account no, IFSC, dates, narration tokens, GSTIN, HSN); the grader compares field-by-field, not just row counts - **live for bank rows (date, narration, withdrawal/deposit, balance on text documents; date and movement on scans; invented bridge rows excluded); invoice-side fields still PLANNED** |
| Transaction-level accuracy | Row-by-row match on (date, narration, amount, direction) with an exact-match key, duplicates flagged |
| Debit/credit accuracy | Per-row direction from ground truth; mismatches listed with row numbers |
| Opening/closing balance | Printed values vs computed ledger; mismatch must be flagged exactly when the ground truth says it should |
| GST calculation accuracy | Tax split recomputed from rate × taxable by the grader; engine's split compared to it |
| Classification accuracy | Expected kind vs engine kind per file (already in the CSVs) |
| Duplicate detection | Duplicate pairs injected by the generator; engine must flag exactly those |
| Reconciliation accuracy | 2B-vs-books pairs injected with known matches/mismatches/rounding deltas |
| Excel output correctness | Pack cells compared cell-by-cell against expected content (the A/B comparer already built for the style change becomes the general tool) |
| OCR accuracy | Engine's OCR text diffed against the string the generator rendered, word-level |
| Processing time | Wall-clock per shard, recorded per batch; regressions >10% raise a flag |
| Peak memory | Measured per grading worker process (PLANNED — no systematic per-family memory measurement exists yet, NOT VERIFIED) |
| Security & error handling | Hostile inputs must be refused with a plain reason and no side effects; each refusal asserted by a test |

**Independent ground truth:** the generator writes the expected facts before
the engine ever sees the file; the grader is a separate program from the
parser; and Phase 2 adds real-world fixtures whose facts are transcribed by
hand into a manifest once, reviewed, then frozen. Where a real document's
truth cannot be fully transcribed (a 90-page statement), only the fields the
transcriber verified are asserted, and the manifest says so.

## 6. Coverage matrix (current state → Phase 2 targets)

| Family / format | Coverage today | Weak spot | Real-world samples | Adversarial need | Priority |
|---|---|---|---|---|---|
| Banks — text PDF | 9,514 graded, 100% | Layouts beyond the 6 bank profiles | Open-source fixtures (US banks — layouts differ from Indian) | Header-renaming, wrapped rows, mid-table totals | High |
| Banks — scanned/OCR | Tested, small volume | Skew, stamps, low dpi | Phone-photo samples | Adversaries 8, 9, 7 | High |
| Banks — CSV/Excel | Tested | Semicolon CSVs, Excel-typed traps | MT940/CSV fixtures | Adversaries 21, 23 | Medium |
| Invoices | 534 graded | Non-standard templates | GST portal templates | Adversaries 16–19 | High |
| GST returns | 414 graded | 2A provisional, GSTR-9 absent | Portal templates + schemas | Schema-edge cases | High |
| SAP/accounting books | 948 graded | Header synonyms, foreign formats | SAP Help templates | Adversaries 1–5, 28 | High |
| Registers | 215 graded | Column drift | Derived from books | Adversary 2 | Medium |
| Vendor/customer statements | 333 graded | Running-balance layouts | Derived | Adversary 13, 14 | Medium |
| Credit/debit notes | 244 graded | Cross-period references | Portal templates | Adversary 19 | Medium |
| Supporting documents | 233 graded | Certificate fields not extracted | Manual PDFs | Read-only acknowledgement tests | Low |
| Receipts/expenses | **No generator** | — | — | — | Medium (generator first) |
| Malformed documents | Partial (within shards) | Dedicated corpus absent | — | All of section 3 | **Highest** |

No unsupported format is claimed anywhere: GSTR-9/9C, e-way bills, payroll
and TDS documents are recorded as not implemented in the coverage matrix.

## 7. Storage and lifecycle (design)

* Test corpus stays outside the repo: the factory root in
  `%LOCALAPPDATA%\CAUnpackerTestFactory` plus a Phase-2 real-samples root
  beside it. Nothing test-related is ever committed (verified rule + today's
  git cleanup).
* **Controlled batches:** at most ~500 documents in flight for adversarial
  rounds; each batch has a manifest, a grade CSV, and a verdict before the
  next starts.
* **Preserved forever:** manifests (ground truth), grade CSVs, baseline
  snapshots, failure evidence (the failing file is copied to a
  `09_EVIDENCE/<bug-id>/` folder with the failing run's report).
* **Removed after verified grading:** the working documents themselves, once
  (a) the shard has a CSV, (b) the evidence for any failure is preserved,
  and (c) the shard is reproducible (deterministic seed) or the sample is
  re-downloadable from its recorded source. Ungraded and in-flight batches
  are never touched; sandboxes are only cleaned when no run is active (the
  rule learned on 5 Dec).
* **Size ceiling:** real samples + evidence are small (tens of MB). The
  synthetic corpus is capped by the generation pause policy; the laptop never
  holds more than ~25 GB of test material, and the daily report shows storage
  per document so drift is visible immediately.
* **Cumulative counters** live in `state.json` / `baseline.json` and are
  never reset; interruption recovery relies on per-shard completion markers
  (demonstrated across five restarts this week, zero duplicates).

## 8. Execution roadmap

| Phase | Work | Depends on | Risks | Done when |
|---|---|---|---|---|
| **A. Validate infrastructure** | Re-verify the grader's per-file ground truth actually checks fields (not just counts); dry-run one adversarial case end-to-end | Nothing | Ground truth weaker than believed | **Done 2026-12-06: the audit found that no manifest had ever carried facts, so field checks had never run. Writer fixed, comparator activated, a fresh 100-document bank shard graded 100/100 (scans included), and four defects fixed on the way.** |
| **B. Sample inventory** | Fetch and licence-audit the public samples; record `docs/SAMPLE-SOURCES.md` | Owner's approval to fetch | Licences unclear; personal data in fixtures | Every sample has a recorded source, licence and PII-audit verdict |
| **C. Adversarial cases** | Implement the section-3 case list as factory generator options (each case = generator flag + expected outcome) | A | Generator complexity grows | All 28 cases generate with computable ground truth |
| **D. Independent ground truth** | Field-level manifests; hand-transcribed facts for real samples; cross-format single-ledger truth | A, B | Transcription effort | One firm's month exists in 6 formats with one ledger truth |
| **E. Scorecards** | Grader emits the section-5 metrics per family into the baseline | D | Metric churn | Baseline JSON carries all 13 metrics with a human-readable report |
| **F. Pilot** | One adversarial batch per family (~60 docs each), graded, failures triaged | C, E | Real bugs arrive in bulk — good | Every failure has a root-cause entry or an open ticket |
| **G. Fix and verify** | Root-cause fixes, regression tests, fresh-document verification, register updated | F | Fix rate outruns review discipline | Pass rate on the pilot batch improves with evidence |
| **H. Expansion to 20M cumulative** | Resume controlled generation only when grading keeps pace; adversarial share of every batch ≥20% | Owner's go-ahead | Backlog vs capacity | Cumulative graded count grows honestly toward 20M; storage stays capped |

## 9. Recommended execution order and the first five actions on approval

1. Phase A probe batch (no new code): grade one deliberately adversarial
   shard through the existing grader and read exactly which fields its
   ground truth cannot yet assert.
2. Build the grader upgrade (field-level assertions) with tests.
3. Fetch and audit the GST portal templates and the two MIT bank-fixture
   repos — the only sources with verified entry points today.
4. Implement adversaries 11–20 (numbers, dates, GST) first: they are the
   cheapest to generate and the most likely to find real bugs.
5. Run the Phase F pilot on invoices and books (the families with real
   format diversity), then widen.

Everything above is a plan. No samples have been downloaded, no code has
been changed, nothing has been committed, and every factory and grading
process remains paused.
