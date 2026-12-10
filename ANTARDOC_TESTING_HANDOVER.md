# ANTARDOC testing programme — handover

**Last update:** 2026-12-08 11:55 IST — low-resolution defect fix verified and pushed.
**Branch:** `darshan-branch` (never main). Latest verified commit: `4d8d924`.
**Machine checkpoint:** `ANTARDOC_TESTING_CHECKPOINT.json` in the repository root is
the authoritative number set. The live factory root is
`%LOCALAPPDATA%\CAUnpackerTestFactory`; `12_CHECKPOINTS\RESUME-STATE.md` there is
the running note.

## 2026-12-08 — low-resolution defect: fixed and verified

* **Root cause:** the parser attached the *next* row's amount to a printed row, so
  the row contradicted its own printed balance and a bridging transaction of
  exactly the difference was invented. The page OCR had the correct amount all
  along (shard 000740 read `1157.25` at 0.94).
* **Fix:** `ocr.reread_row_amounts` re-reads one row's full-width strip at 4× with
  a ±1.2-row band; `parser._chain_checked_amount` accepts a candidate only when
  OCR produced it *and* it makes the printed balance tie exactly, records the
  original and corrected readings with page and bbox on the row, and leaves two
  near-tie readings alone. Genuine missing transactions keep their bridge; no
  amount is ever derived from arithmetic alone.
* **Verified:** all five fixtures re-graded through the real pipeline — 18/18 rows
  and exact truth totals, no bridge; 16 new tests; full suite **1,330 passed,
  5 skipped, 201 subtests**; 300 documents across three earlier shards re-graded
  with **zero** changes against their archives.
* **Pushed:** `4d8d924`, confirmed against GitHub.
* **The five affected shards were re-graded and folded** (`shard-000721`, `000740`,
  `000756`, `000798`, `000813`): 500 documents, 0 failures. The stale failure rows were replaced by results
  from the fixed code, not edited. See the generated snapshot for recorded totals.

## Recorded grading snapshot

Run `python sync_testing_handover.py --check` to check this table against the
tracked checkpoint, or `python sync_testing_handover.py --write` to refresh it.
This is a repository snapshot, not a live worker or schedule check. The backlog
uses aggregate truth; a pass is not independent verification of each extracted
field. Pilot grades are included in the grade totals, not in shard coverage.

<!-- checkpoint-snapshot:start -->
| Measure | Recorded value |
|---|---:|
| Grade baseline recorded at | 2026-12-08T06:54:47+00:00 |
| Complete corpus shards | 12,134 |
| Documents generated | 1,213,400 |
| Documents graded (includes pilot) | 90,427 |
| Passed / failed | 90,427 / 0 |
| Accuracy under the recorded grading checks | 100.00% |
| Corpus shards graded | 883 |
| Pending corpus shards | 11,251 |
| Pending corpus documents | 1,125,100 |
| Corpus shard coverage | 7.28% |
| Next corpus shard | `shard-000883` |
| Documents independently field-verified | Not recorded in this checkpoint |
<!-- checkpoint-snapshot:end -->

## Historical failures (fixed; signatures preserved)


| Document | Shard | Signature |
|---|---|---|
| `Kotak_lowres_image_094_Jul2026.png` | shard-000721 | 19 rows vs 18; bridge ₹2,106.25 |
| `Kotak_lowres_image_094_Jul2026.png` | shard-000740 | 19 vs 18; debit/credit both ₹1,135.25 high |
| `Hdfc_lowres_image_095_Jul2026.png` | shard-000756 | 19 vs 18; both totals ₹6,833.25 high |
| `Kotak_lowres_image_094_Jul2026.png` | shard-000798 | 19 vs 18; both totals ₹1,693.25 high |
| `Hdfc_lowres_image_095_Jul2026.png` | shard-000813 | 19 vs 18 |

Evidence: the shard result CSVs above in `08_REGRESSION`, the documents
themselves in `02_GENERATED_DOCUMENTS\shard-*\docs\banks\`, and the register
entry in `docs/IMPROVEMENTS.md` (2026-12-07, original report). Ground truth and manifests
are untouched.

**Diagnosis, established:** one printed amount is read too high by X; the row no
longer ties, so the engine invents a bridging row of X. The row count becomes 19
against a truth of 18 and both totals are X high. In shard-000740 the arithmetic
pins it exactly: the balance needs a debit of ₹1,157.25 and the row read
₹2,292.50, a difference of ₹1,135.25 — the same figure as the bridge. The token
came back confident, which is why the existing below-0.95 re-read missed it.

## Reporting schedule

Check the live scheduler before creating or replacing report jobs; this tracked
snapshot does not establish which jobs are active now. Use the recorded slots
in the checkpoint when applicable. PowerShell needs its call operator (`&`)
before a quoted Python executable path.

## Resuming safely

```powershell
# 1. verify nothing is running
Get-Process python -ErrorAction SilentlyContinue

# 2. grade the next 12 pending shards with two workers
.venv\Scripts\python.exe grade_parallel.py --limit 12 --workers 2

# 3. after a batch, fold and refresh the counts
.venv\Scripts\python.exe factory_report.py
```

`grade_parallel.py` skips any shard whose CSV already exists in `07_RESULTS` or
`08_REGRESSION`, so a restart never re-grades finished work. Two workers are the
proven stable setting on this machine (6 cores / 12 threads, 7.3 GB RAM); raise
to three only if free memory stays above ~1 GB.

## Standing rules carried forward

- Existing documents only: no generation, no new features.
- Never edit engine sources while a grading batch runs.
- Never delete corpus, results, manifests, reports or evidence.
- Never report generated as graded; state the ground-truth level (the backlog
  shards carry aggregate truth only — no per-row facts).
- Commit verified changes only, with tests, to `darshan-branch`; never main,
  never force-push.
- Preserve the second developer's untracked files (`ca/`, `cprof_scale.py`,
  `debug_rotated.py`, `measure_scale.py`, `profile_scale.py`, `screenshots/`,
  `verify_desktop_flow.py`) and the modified `start-log.txt`.
