# ANTARDOC testing programme — handover

**Last update:** 2026-12-09 01:45 IST — stopped at a clean shard boundary for a
laptop shutdown; resume 10:45 IST.
**Branch:** `darshan-branch` (never main). Latest pushed commit: `e7668ef`.
**Checkpoint:** `ANTARDOC_TESTING_CHECKPOINT.json` in the repository root.
**Factory root:** `%LOCALAPPDATA%\CAUnpackerTestFactory`
(`12_CHECKPOINTS\RESUME-STATE.md` there is the running note).

## State at shutdown (verified)

| Measure | Value |
|---|---:|
| Shards complete on disk | 12,134 (`shard-000000`..`shard-012133`) |
| Documents generated | 1,213,400 |
| Documents graded through the app | **131,227** |
| Passed | 131,226 |
| Failed | **1** |
| Accuracy on what was graded | 99.999% |
| Shards graded | 1,291 (`shard-000000`..`shard-001290`) |
| Pending shards | 10,843 |
| Pending documents | **1,084,300** |
| Coverage | 10.64% of shards |
| **Last fully completed shard** | **shard-001290** |
| **Next shard to resume** | **shard-001291** |
| Partially completed shard | none — the runner finished its batch before stopping |
| Workers alive | 0 |
| Fresh results not folded | 0 |

Arithmetic checked: 1,291 shards × 100 = 129,100, plus 2,127 pilot documents =
131,227. The 12 newest result files each hold 100 rows.

## The one open defect (do not close without fresh evidence)

**Pair-shift on a low-resolution scan — shard 001124.** Status **OPEN**.

* `Kotak_lowres_image_094_Jul2026.png` graded 20 rows against 18; credit
  ₹35,106 → ₹38,520.50 and debit ₹12,415 → ₹15,829.50 — both high by ₹3,414.50,
  i.e. two bridges of ₹1,707.25.
* The printed 19/07 and 22/07 rows carry both the amount **and** the balance of a
  neighbouring line, so the 19/07 row ends on the balance it started from. This
  is a column shift, not a misread amount.
* The chain-checked re-read cannot repair it: it proposes amounts and accepts one
  only when it ties the row's printed balance, and here that balance is wrong
  too. Parsing with the re-read disabled gives identical rows and totals, so it
  is pre-existing and unrelated to commit `4d8d924`.
* Evidence preserved: `08_REGRESSION/shard-001124.csv`, the document and its
  manifest under `02_GENERATED_DOCUMENTS`, and the diagnosis in
  `docs/IMPROVEMENTS.md` (2026-12-08, OPEN).
* Proposed next step: re-read the amount **and** the balance as a pair, accepting
  only when the pair ties the previous running balance and the next printed
  balance; otherwise leave the row pending for a person.

## What was completed on 2026-12-08

* Fixed the low-resolution defect that blocked the queue: a row that breaks the
  printed balance chain is re-read from its own row strip at 4×, and a candidate
  is accepted only when OCR produced it and the balance arithmetic ties exactly
  (`4d8d924`). Five real failures re-graded to 18/18 rows and exact truth; 16 new
  tests; full suite 1,330 passed, 5 skipped; 300-document sample unchanged.
* Re-graded the five affected shards, clearing the stale failure rows: the
  baseline went from 5 failures to 0 at that point.
* Resumed the queue at shard 000871 and graded through to shard 001290.
* Found and recorded the new pair-shift failure rather than hiding it.

## Reporting schedule (configured, not running while the laptop is off)

Six daily IST reports: **10:45, 12:30, 14:15, 15:45, 21:00, 01:00**. Each is a
shell action running
`& "C:\Ca unpacker main\.venv\Scripts\python.exe" "C:\Ca unpacker main\scheduled_report.py" --slot <slot>`
— no chat session, no model, no network. The `&` is required; without it
PowerShell reads the quoted path as text and the run fails.

**They cannot run while the laptop is powered off or asleep.** A missed slot is
missed, not faked: the next report reads live state and says what changed.

## Morning resume (10:45 IST)

```powershell
# 1. nothing must be running
Get-Process python -ErrorAction SilentlyContinue

# 2. confirm the branch and that it matches origin
git status -sb; git log -1 --oneline; git ls-remote origin refs/heads/darshan-branch

# 3. reconcile: archived shard CSVs x 100 + 2,127 pilots should equal the baseline
#    (read 08_REGRESSION\baseline.json)

# 4. resume the queue from the first shard with no result, two workers
.venv\Scripts\python.exe grade_parallel.py --limit 12 --workers 2

# 5. after each batch, fold and re-check the counts
.venv\Scripts\python.exe factory_report.py
```

`grade_parallel.py` skips any shard whose CSV already exists in `07_RESULTS` or
`08_REGRESSION`, so a restart never re-grades finished work. Two workers are the
proven stable setting (6 cores / 12 threads, 7.3 GB RAM).

## Standing rules

- Existing documents only: no generation, no new features.
- Never edit engine sources while a grading batch runs.
- Never delete corpus, results, manifests, reports or evidence.
- Never report generated as graded; the backlog shards carry aggregate truth
  only — no per-row facts.
- Commit verified changes only, with tests, to `darshan-branch`; never main,
  never force-push.
- Preserve the second developer's untracked files and the modified `start-log.txt`.
