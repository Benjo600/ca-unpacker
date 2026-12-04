# Corpus-run performance notes — 2026-12-03

**Where the grading pipeline actually spends its time.** All numbers below were measured
on a **loaded machine** (a full document-generation run was active on all cores) and the
profiled run carries ~40% cProfile overhead. Treat every figure as a **conservative upper
bound**; percentages are of total profiled time and are *nested* (not additive).

## Method

- Shard: `shard-000019` (profile `shard:registers`), one scenario folder `docs/books`,
  **14 files**: 6 tally (2 zip backups + 6 xml daybooks → only 6 stored entries),
  8 zoho (5 csv/xlsx invoices/bills). Category: books (non-bank, per brief).
- Flow read from `corpus_run.py`: per scenario folder → sandboxed spawn worker →
  `run_scenario`: activate license → create client/period/job → `ingest_paths`
  (intake: hash/dedupe/classify/store, then in-job parse) → `get_period_preview` /
  `get_period_pack` → grade against `manifest.json`.
- Timing runs: plain wall clock twice; then one run under `cProfile` with `--no-isolate`
  (spawned children are invisible to the profiler, so isolation was disabled to capture
  the engine in-process).

## Wall times and throughput

| run | wall s | engine (worker) s | files/s (wall) |
|---|---|---|---|
| 1 (isolated) | 59.9 | 56.2 | 0.23 |
| 2 (isolated) | 51.1 | 45.9 | 0.27 |
| 3 (profiled, no-isolate) | 84.9 (84.94 total_tt) | 84.5 | 0.17 |

Run-to-run variance ≈ 15% on a busy machine. Profiled run inflates absolute times.

## Hotspots (pstats, cumulative; % of 84.94 s profiled total)

| function | cum s | % | calls |
|---|---|---|---|
| `pipeline.parse_period` (apps/engine/pipeline.py:331) | 54.13 | 63.7% | 1 |
| `pack.table_xlsx.write_table` (:104) | 36.97 | 43.5% | 3 |
| `pack.table_xlsx._fill_sheet` (:205) | 32.34 | 38.1% | 3 |
| `pack.style.style_body` (:180) | 24.61 | 29.0% | 5 |
| `openpyxl.styles.styleable.StyleArrayDescriptor.__set__` | 22.69 | 26.7% | 168,438 |
| `openpyxl.utils.indexed_list.IndexedList.add` | 21.67 | 25.5% | 249,368 |
| `openpyxl.descriptors.serialisable.Serialisable.__hash__` | 20.03 (13.23 self) | 23.6% | 680,824 |
| `ocr.ocr_available` (apps/engine/ocr.py:71) | 14.06 | 16.6% | 1 |
| `pipeline._write_gstr_upload_files` (:1017) | 7.57 | 8.9% | 1 |
| `gstr_xlsx.write_cannot_include` (gstr_xlsx.py:194) | 7.44 | 8.8% | inside above |
| `pipeline._dispatch_stored` (:1136) → `_dispatch` | 7.05 | 8.3% | 14 files |
| ├─ `zoho.parse_zoho_file` | 5.11 | 6.0% | 5 files |
| └─ `tally.parse_tally_file` | 1.78 | 2.1% | 6 files |
| intake proper (`dump.ingest_paths` minus parse: hash/dedupe/classify/store) | ~2.8 | ~3.3% | 1 |
| import machinery overall (`_find_and_load`) | 27.88 | 32.9% (nested) | 1,532 |

Non-engine parts are noise: `get_period_preview` 0.63 s, `get_period_pack` 0.07 s,
`write_reports` 0.01 s, grading ≈ 0.01 s.

### Follow-up measurement (same day): the cheap fix is a dead end

A micro-benchmark (16,000 cells, same shared Font/Border/Alignment objects)
measured "skip assignments when the cell already holds that style" at
**0.61× the speed of always assigning** — reading the current style through
openpyxl's descriptors costs more than the interning assignment does. So the
hypothesis "guard each assignment" is rejected; a real win needs to bypass the
per-cell style API (for example a `StyleArray` fast path or write-only
sheets), which touches the pack's design system and should be done as its own
reviewed change, not as a drive-by. The GSTR "cannot include" workbook is
likewise by design: it tells the CA why nothing could be filed, even in a
pack with no GST documents; its cost is the same per-cell styling, not
pointless work.

**Reading:** ~68% of the parse stage, and ~44% of the whole run, is *Excel pack
writing*, not parsing. Actual document parsing is only 8%. The OCR availability probe
costs 17% for a shard that needs no OCR. Import taxes are spread everywhere
(rapidocr import 10.4 s inside the OCR probe; openpyxl's first import is spread over
many module-inits, e.g. openpyxl/__init__ 3.8 s, cell/__init__ 1.0 s, styles/__init__
0.8 s, drawing 0.8 s — partial list, not a total).

## Optimisation hypotheses (ranked by expected gain; all testable)

1. **Per-cell style application in pack writing — candidate: reuse one `StyleArray` /
   set `cell._style` directly, or style header+columns only, in `pack/style.py:style_body`
   and `pack/table_xlsx.py:_fill_sheet`.** Evidence: `Serialisable.__hash__` 680k calls
   (openpyxl re-hashes the full style chain on every styled-cell write), `IndexedStyle.add`
   249k, `StyleArrayDescriptor.__set__` 168k, all inside `_fill_sheet`. If styled-cell
   writes drop an order of magnitude, up to ~20–30 s of the profiled run (≈25–40% of
   parse stage) disappears. Test: profile a books shard again; assert `__hash__` call
   count falls >10× and `write_table` cum falls proportionally; diff a produced pack for
   visual/format equality.
2. **OCR availability probe constructs the full RapidOCR engine even when no document
   needs OCR — candidate: make `ocr_available()` existential (check onnxruntime import +
   model files) and defer engine construction until a PDF/image actually asks for OCR,
   or memoize it.** Evidence: 14.06 s cum for a books-only shard; 10.4 s of it is the
   rapidocr import, ~3.6 s ONNX engine/model init. Test: books shard with probe deferred
   should finish ~10–14 s (profiled) sooner and still report `ocr_available = True`.
3. **GSTR upload files are written even for a shard with zero GST documents — candidate:
   skip `_write_gstr_upload_files` / `gstr_xlsx.write_cannot_include` when the period has
   no gstr-kind rows (or write lazily during pack generation).** Evidence: 7.57 s cum,
   of which 7.44 s is `write_cannot_include`, for a shard with no GST files. Test:
   a books-only shard should produce no/blank cannot-include sheets and `_write_gstr_upload_files`
   cum < 0.5 s.
4. **Every scenario folder spawns a fresh worker that re-pays all import + OCR costs —
   candidate: reuse one persistent worker process across consecutive folders, or
   pre-warm heavy imports in the worker before the first folder.** Evidence: isolated
   runs repeat the OCR probe (14 s profiled) and openpyxl/rapidocr imports per folder;
   import machinery totals 27.9 s profiled per run. Test: run 10 single-folder shards
   separately vs 10 folders in one process; wall time should fall by roughly the per-worker
   fixed cost × 9.
5. **Zoho parsing is disproportionately slow — candidate: profile `parsers/zoho.py:parse_zoho_file`
   (5.11 s for 5 files, ~1 s each, vs tally 1.78 s for 6).** Suspect openpyxl reading of
   the generated .xlsx inputs. Test: time parse_zoho_file on the same .csv and .xlsx
   inputs; if .xlsx dominates, cache the parsed rows or read with `read_only=True` streams.

## Grading observations (not performance)

- 2 of 14 files fail identically in every run: `Tally_Backup_007/008.zip` — "the engine
  stored no file with this name". Consistent with intake expanding archives so the
  original zip name never appears as a stored file; likely a manifest/generator
  expectation mismatch rather than a crash. Not investigated further (read-only brief).

## Honesty notes

- Single small shard (14 files, tally+zoho only); results may not transfer to banks or
  large PDFs, where OCR/parse costs will dominate and hypothesis 2 changes meaning
  (OCR then becomes real work, not overhead).
- Machine was under full load from a concurrent generation run; both throughput figures
  (0.23–0.27 files/s wall) are lower bounds on an idle machine and the variance (15%)
  is real, not measurement noise.
- cProfile percentages nest; the openpyxl style figures overlap `style_body`/`_fill_sheet`
  by construction and are shown to identify the *call pattern*, not to be summed.

## Bank-shard measurement — 2026-12-04

Method: `corpus_run.py --out <copy of shard-008669> --limit 20 --no-isolate`, twice, on the same
20 generated bank documents (18 text PDFs + 2 scanned images), machine also generating documents.

| stage | cum s (profiled) | share |
|---|---|---|
| `ingest_paths` | 154.9 | 93% |
| `classify_path` (reading the file to decide what it is) | 104.5 | 63% |
| `extract_pdf` (pdfplumber + PyMuPDF + inspector) | 82.5 | 49% |
| OCR of the two scanned images (classifier pass) | 55.6 | 33% |
| `parse_period` (parse + pack writing) | 44.9 | 27% |
| of which parsing rows (`_dispatch`) | 38.7 | 23% |
| of which Excel pack writing | ~6 | 4% |

**Reading:** for bank shards the cost is *reading the documents*, not writing the pack: the
same file is read once to classify it and again to parse it, and two of the twenty are scans
whose OCR is real work. This corrects the 3 Dec reading (that shard was books-only, where the
pack writer dominates). The OCR-availability hypothesis there is already fixed in the code:
`ocr_available()` is a module lookup and never builds the engine (`test_ocr_probe.py`).

**Fix shipped today:** the PDF extraction cache held 4 results, so in a 20-file batch file 1 was
evicted before the parse pass reached it — 36 extractions for 18 PDFs. It now holds a folder's
worth (256 results, 64 MB estimate) and still keys on path + size + mtime + password.
Measured on the same 20 files: 115.1 s → 104.9 s (9%). The gain is limited by the scans, whose
OCR cost dominates and is already cached per image.

**Still open, in value order:** (1) OCR cost per scanned page (2 images = 56 s; variants and a
higher-resolution retry are quality decisions, not waste), (2) a batch-of-100 costs the same
fixed OCR model load per shard, (3) the pack writer, for non-bank shards.

**Per-shard figures from grading CSVs** (`approx_ms`) count only the parse-after-store stage —
classification happens before a file is stored and is invisible there. Do not use that column to
estimate a shard's true cost.

## Books-family profile, corrected (2026-12-04 17:20 and 18:05)

Method: one 100-document SAP/books shard (shard-000003) through
`corpus_run.py --no-isolate`, once under cProfile, then two unprofiled runs
with the pack styling changed (A/B).

| stage | cum s (profiled) | share |
|---|---|---|
| `extract_pdf` (pdfplumber + PyMuPDF + inspector) | 428 | 60% |
| of which pdfplumber table extraction (`char_in_bbox`, 23.8M calls) | ~160 | 22% |
| OCR of scans (onnxruntime) | 46 | 6% |
| `parse_sap_file` header matching (`_segment_header_tokens`, `field_for_header`) | ~62 | 9% |
| pack writing (`_fill_sheet` + style assignment) | 160 profiled / ~35 real | 5% real |

**Correction:** under the profiler, pack styling looked like the dominant cost
(160 s); that is tracing distortion — every `cell.font =` assignment explodes
into dozens of traced calls.  Unprofiled A/B on the same shard under the same
load: **368.9 s (old style loop) vs 339.8 s (captured style-array templates)**,
about 8% faster, and a cell-by-cell pack comparison (values, number formats,
fonts, borders, alignment, fills, widths, heights) is identical apart from the
generated stamp.  The style-array change is kept (`41fa7f0`); the real books
bottleneck is pdfplumber's table finding and SAP header matching, which is
where a further perf change would have to aim.

**Held lesson:** cProfile inflates per-call-heavy Python loops enormously;
rank hotspots by wall clock on an A/B pair before believing a profile share.

## Grading throughput on this machine (2026-12-04)

10 shards (1,000 documents) with 2 workers: 2,272 s → **0.44 documents/s**. Generation with 8
workers: ~67 documents/s when the machine is otherwise idle, ~19/s while 2 grading workers and a
test suite share it. Grading is the bottleneck by roughly two orders of magnitude; the 20M target
cannot be graded in full here, so generated and generated are always reported separately.

**Memory collapse (measured, 12:30–16:40 IST):** with 8 generation workers, 2 grading workers and
a test suite on one 7.3 GB machine, free RAM fell to ~0.2 GB and the PC began swapping: a shard
that normally takes 15–30 s took **14,312 s** (all eight in-flight shards reported the same wall
time, and grading slowed from ~4 min/shard to ~90 min/shard). Killing the generation pool and
relaunching it with 4 workers fixed it immediately. Standing rule: **generation runs with 4
workers whenever anything else (grading, tests) is on the machine**; 8 workers only when it is
alone. The PDF extraction cache was also tightened from 256 entries / 64 MB to 32 entries / 32 MB
for the same reason — the estimate is per-object and undercounts real dataclass memory.
