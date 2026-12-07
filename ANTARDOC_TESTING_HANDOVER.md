# ANTARDOC testing programme — handover

**Written:** 2026-12-07 11:20 IST, at the start of the continuation session.
**Branch:** `darshan-branch` @ `00d2283` (equals `origin/darshan-branch`, pushed
and confirmed with `git ls-remote` at 11:49 IST; never main). The code fix
before it was `45c4012`.
**Machine record:** `ANTARDOC_TESTING_CHECKPOINT.json` next to this file is the
authoritative number set. Read it first; this page explains it.

## What was recovered

The previous session left no `ANTARDOC_TESTING_HANDOVER.md` or
`ANTARDOC_TESTING_CHECKPOINT.json`; its records lived in
`%LOCALAPPDATA%\CAUnpackerTestFactory` as
`12_CHECKPOINTS\RESUME-STATE.md`, `12_CHECKPOINTS\state.json`,
`SUPERVISOR.json`, `08_REGRESSION\baseline.json` and the report files in
`11_REPORTS`. This page and the JSON checkpoint now sit in the repository as
the named records the programme is supposed to keep; they are derived from
those machine files, not from the old prose.

## Verified state (measured, not assumed)

| Measure | Value | Where it comes from |
|---|---:|---|
| Shards complete on disk | 12,134 (`shard-000000`..`shard-012133`) | directory count in `02_GENERATED_DOCUMENTS` |
| Documents generated | 1,213,400 | 12,134 shards × 100 |
| Generation checkpoint | 12,126 shards / 1,212,200 docs / 18.17 GB | `state.json` (written 2026-12-04T18:49Z, before the last 8 shards) |
| Failed generation shards | 0 | `state.json` |
| Documents graded through the app | 88,427 | `baseline.json` @ 2026-12-07 19:34Z |
| Passed / failed | 88,422 / 5 | same |
| Shards graded | 863 (`shard-000000`..`shard-000862`) | 863 shard CSVs in `08_REGRESSION` |
| Pilot / adversarial CSVs graded | 29 files, 2,127 documents | `08_REGRESSION` non-shard CSVs |
| Pending shards | 11,271 | 12,134 − 863 |
| Pending documents | 1,127,100 | 11,271 × 100 |
| Grading coverage | 7.11% of shards graded | 863 ÷ 12,134 |
| Last batch folded | `shard-000623`..`shard-000634`, 1,200 documents, all exit 0 (17:15–17:36 IST) | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 17:38 | batch log, folded 16:03 | batch log, folded 12:49 |
| Last re-grade | `shard-000448` (2026-12-07 11:09 IST), now 100/100 | `regrade-shard448.log`, baseline |
| Disk free | 199.4 GB | volume query |
| Corpus on disk | ≈17.4 GB measured by sampling, 18.17 GB in the checkpoint | shard size sampling |

Arithmetic checks that agree exactly: 484 result CSVs × header rows = 47,627
graded documents, matching `baseline.json`; 12,134 shards − 455 graded = 11,679
missing shard CSVs, matching the enumerated gap list.

## Where the handover and the disk disagreed

1. `state.json` says 12,126 shards; the disk holds 12,134. The checkpoint is
   eight shards stale — it was last written at 18:49Z on 4 December, and
   generation continued to `shard-012133`. The disk wins.
2. `RESUME-STATE.md` says "45,227 graded, backlog 1,166,973". It predates the
   last folds; at recovery the verified figure was 47,627 graded and 1,167,900
   pending shard documents (now 48,827 / 1,166,700 after the 11:15 batch).
3. `RESUME-STATE.md` says the working tree is clean. It is clean of tracked
   edits except `start-log.txt`, and it carries the second developer's
   untracked files (`ca/`, `cprof_scale.py`, `debug_rotated.py`,
   `measure_scale.py`, `profile_scale.py`, `screenshots/`,
   `verify_desktop_flow.py`). Those are preserved, not touched.
4. Twelve hidden `.shard-XXXXXX.staging-<pid>` folders are abandoned
   generator staging areas (interrupted runs). They are not counted as
   shards and are not deleted; the real shards for those numbers are complete.
5. No worker process was alive at recovery (no Python process at all), and no
   Windows scheduled task exists for this programme. The reporting crons live
   in the assistant's automation list, not in Task Scheduler.

## Reporting (session-free)

Six daily reports at 10:45, 12:30, 14:15, 15:45, 21:00 and 01:00 IST. They are
plain shell automations: each runs
`.venv\Scripts\python.exe scheduled_report.py --slot <slot>`, which needs no
chat session, no model and no network. Each writes
`11_REPORTS/scheduled-<slot>-<YYYYMMDD-HHMM>.md` and refreshes
`11_REPORTS/.scheduled-report-state.json` so the next report can say what moved
since the last one.

What each report states, with its data source: documents generated (shard
directories carrying a completion marker on disk), shards generated and graded,
documents graded through the real application (folded baseline plus result rows
still awaiting a fold), passed, failed, backlog (pending shards × 100), coverage
(graded shards ÷ complete shards), current and last completed batch, measured
speed from the batch log, live worker detail, accuracy by family, latest
register entries, the recorded regression-test result, git branch, HEAD, push
status verified with `git ls-remote`, disk and memory, and blockers.

The report is read-only with respect to grading: it never pauses a batch,
starts one, or edits engine code. It is not independent of the machine: if
OpenCode is not running (or the laptop is off) at the scheduled minute, the
report does not run; the run is recorded as missed/late and the next one picks
up from the same checkpoint, so no number is invented in the gap.

Regression test for the reporting arithmetic:
`apps/engine/tests/test_scheduled_report.py` (4 tests, passing 2026-12-07).

## Honest limits (do not overstate)

- Only the newest ≈1,400 graded documents carry per-row date / narration /
  money facts. The earlier ≈47,000 were graded on counts, totals, balances and
  flags only. Old shards cannot be upgraded, because regeneration is not
  bit-identical. field-level coverage is therefore a small slice, not 88,427.
- "100% accuracy" means: every graded document matched its manifest. It is
  not a claim about the 1,127,100 documents that have not been graded.
- Scanned-document grading depends on the local OCR engine (rapidocr, in
  process). Tesseract is not installed on this machine; that is expected and
  already reflected in the corpus.

## Defect status as of 11:42 IST

| Item | State |
|---|---|
| skewed-scan row/balance association (batch 321) | **CLOSED with fresh evidence** — re-read alone through current code (`45c4012`): 18 rows, credit ₹29,474.00, debit ₹8,409.00, balance `match`, no flags, pass. Before: 19 rows, ₹1,170,001 / ₹1,148,936, `inferred_from_balance`, fail. |
| bridge row count for a genuinely unreadable row | **open design question**, product-owner decision, nothing changed |
| any failing graded document | none — 0 fail across all 496 archived result files |

Evidence files in the factory root: `11_REPORTS/evidence-shard321-before.csv`
and `evidence-shard321-after.csv`. Register entry: `docs/IMPROVEMENTS.md`,
2026-12-07.


## How to continue (exact commands)

```powershell
# grade the next 12 pending shards with two isolated workers
.venv\Scripts\python.exe grade_parallel.py --limit 12 --workers 2

# after a batch: fold the fresh CSVs into the cumulative baseline
.venv\Scripts\python.exe factory_report.py

# sanity: what is left
Get-ChildItem "$env:LOCALAPPDATA\CAUnpackerTestFactory\07_RESULTS" -Filter *.csv
```

`grade_parallel.py` recomputes the pending list from the plan and skips any
shard whose CSV already exists in `07_RESULTS` or `08_REGRESSION`, so a
restart never re-grades finished work. `factory_report.py` deduplicates by
(shard, path, notes) and keeps the newest grade when a shard was graded twice.

## Standing rules for the next session

- Existing documents only. No generation, no new modules, no feature work.
- Never edit engine sources while a grading batch runs.
- Never delete corpus, results, manifests or evidence.
- Commit only verified fixes, with tests, to `darshan-branch`; never main,
  never force-push.
- Report generated and graded as separate numbers, always.
- Machine headroom: 6 physical cores, 7.3 GB RAM, ~1.3 GB free at recovery.
  Two workers are the proven stable setting; raise to three only if free
  memory stays above ~1 GB.

## Next action for the following session

Run the two commands above, in that order, every batch; update
`ANTARDOC_TESTING_CHECKPOINT.json` and this page after each fold. The queue
resumes at `shard-000863`.
