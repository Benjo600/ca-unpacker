# ANTARDOC testing programme — handover

**Session ended:** 2026-12-08 01:21 IST, stopped by owner instruction.
**Branch:** `darshan-branch` (never main). Latest commit: see the push record below.
**Machine checkpoint:** `ANTARDOC_TESTING_CHECKPOINT.json` in the repository root is
the authoritative number set. The live factory root is
`%LOCALAPPDATA%\CAUnpackerTestFactory`; `12_CHECKPOINTS\RESUME-STATE.md` there is
the running note.

## Where the programme stands (verified 01:25 IST)

| Measure | Value | Source |
|---|---:|---|
| Shards complete on disk | 12,134 (`shard-000000`..`shard-012133`) | completion markers |
| Documents generated | 1,213,400 | 12,134 × 100 |
| Documents graded through the app | 89,227 | `08_REGRESSION/baseline.json` |
| Passed / failed | 89,222 / **5** | same |
| Accuracy on what was graded | 99.994% | same |
| Shards graded | 871 (`shard-000000`..`shard-000870`) | archived result CSVs |
| Pending shards | 11,263 | 12,134 − 871 |
| Pending documents | 1,126,300 | 11,263 × 100 |
| Coverage | 7.18% of shards | 871 ÷ 12,134 |
| **Next batch to resume** | **`shard-000871`** | first shard with no result |
| Workers alive at shutdown | 0 | process check |
| Schedules active | 0 (six paused) | automation list |

**Partial batch, handled honestly:** the batch running at shutdown had finished
`shard-000863`..`shard-000870` (folded, counted above). `shard-000871` and
`shard-000872` were in flight and wrote **no** result file, so they are ungraded
and will be graded from scratch — no duplicated results.

## The five open failures (all one class, preserved)

| Document | Shard | Signature |
|---|---|---|
| `Kotak_lowres_image_094_Jul2026.png` | shard-000721 | 19 rows vs 18; bridge ₹2,106.25 |
| `Kotak_lowres_image_094_Jul2026.png` | shard-000740 | 19 vs 18; debit/credit both ₹1,135.25 high |
| `Hdfc_lowres_image_095_Jul2026.png` | shard-000756 | 19 vs 18; both totals ₹6,833.25 high |
| `Kotak_lowres_image_094_Jul2026.png` | shard-000798 | 19 vs 18; both totals ₹1,693.25 high |
| `Hdfc_lowres_image_095_Jul2026.png` | shard-000813 | 19 vs 18 |

Evidence: the shard result CSVs above in `08_REGRESSION`, the documents
themselves in `02_GENERATED_DOCUMENTS\shard-*\docs\banks\`, and the register
entry in `docs/IMPROVEMENTS.md` (2026-12-07, OPEN). Ground truth and manifests
are untouched.

**Diagnosis, established:** one printed amount is read too high by X; the row no
longer ties, so the engine invents a bridging row of X. The row count becomes 19
against a truth of 18 and both totals are X high. In shard-000740 the arithmetic
pins it exactly: the balance needs a debit of ₹1,157.25 and the row read
₹2,292.50, a difference of ₹1,135.25 — the same figure as the bridge. The token
came back confident, which is why the existing below-0.95 re-read missed it.

## First task tomorrow (do not start it before then)

Chain-checked 4× row-strip OCR re-read:

1. Reproduce all five fixtures; dump the OCR words around the suspect row.
2. When a printed row does not tie but its own printed balance is readable,
   re-read **that row's amount** from its row strip at the existing 4× upscale.
3. Accept a new reading **only** when it makes the printed balance arithmetic
   tie exactly; otherwise leave the row pending for human approval.
4. Never invent an amount. Keep genuine missing-transaction bridging.
5. Tests: the five fixtures plus synthetic cases (chain ties / does not tie /
   ambiguous), and the approve-reject-resubmit workflow.
6. Run the bank, OCR, balance and full suites (they were 1,314 passed, 5 skipped
   at commit `71bc0d2`).
7. Re-grade the five failures and a representative sample; compare row counts
   and totals against the archive.
8. Commit and push only after all of that is green.

## Reporting schedule for the next session

The six schedules were paused at shutdown and **no** schedule is active. The new
session must create and verify its own six, each running
`& "C:\Ca unpacker main\.venv\Scripts\python.exe" "C:\Ca unpacker main\scheduled_report.py" --slot <slot>`
as a shell action (it needs no chat session, no model and no network):

| Slot | Time (Asia/Kolkata) | Cron |
|---|---|---|
| morning | 10:45 | `45 10 * * *` |
| midday | 12:30 | `30 12 * * *` |
| afternoon | 14:15 | `15 14 * * *` |
| late | 15:45 | `45 15 * * *` |
| evening | 21:00 | `0 21 * * *` |
| final | 01:00 | `0 1 * * *` |

The command must start with `&`; without it PowerShell reads the quoted path as
text and the run fails with a parse error — that defect cost one report on
2026-12-07 and is why the form above is pinned.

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
