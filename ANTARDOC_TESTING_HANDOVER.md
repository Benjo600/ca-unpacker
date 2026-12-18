# ANTARDOC testing programme — handover

## 2026-12-12 — customer assistant improvement programme

The document programme is paused. The active engineering work is the customer
assistant, run as repeatable evaluation cycles:

| What | Where |
|---|---|
| Evaluator | `support_eval.py` (scores strictly; exits non-zero on any wrong answer) |
| Dataset | `docs/support-eval/dataset.jsonl` — schema and rules in the README beside it |
| Results per cycle | `%LOCALAPPDATA%\CAUnpackerTestFactory\13_SUPPORT_EVAL\cycleN-*.json` |
| Resumable checkpoint | `13_SUPPORT_EVAL\CHECKPOINT.json` (cycle, counts, SHAs, next plan) |

Current state: cycle 6 complete, **771 questions, 771 correct, 0 unsupported
claims**, full suite **1372 passed, 6 skipped**, remote at `198ad34`.
The cycle loop is: evaluate → find defects → fix → regression test → commit →
push → verify remote SHA → next cycle. The dataset test fails the suite if any
question regresses or a citation names a missing file.

<!-- LIVE-STATE:BEGIN -->
**Live state — published 2026-12-18 13:06 IST**

| Measure | Value |
|---|---:|
| Documents graded through the app | **213,027** |
| Passed | 211,723 |
| Failed | **1304** |
| Shards graded | 2,109 |
| Last completed shard | `shard-002108` |
| Next shard | `shard-002109` |
| Pending | 10,025 shards / 1,002,500 documents |
| Coverage | 17.38% of shards |
| Unfolded result files | 0 |
<!-- LIVE-STATE:END -->

**Last update:** 2026-12-09 11:35 IST — pair-shift defect fixed (`4a9cc6e`);
queue resumed at shard 001291.
**Branch:** `darshan-branch` (never main). Latest pushed commit: `4a9cc6e`.
**Checkpoint:** `ANTARDOC_TESTING_CHECKPOINT.json` in the repository root is the
authoritative number set; `python sync_testing_handover.py --check` compares the
recorded table below with it.
**Factory root:** `%LOCALAPPDATA%\CAUnpackerTestFactory`
(`12_CHECKPOINTS\RESUME-STATE.md` there is the running note).

## Continuous grading runner and grading reports (18 December 2026)

- Resumed the queue after the 15 Dec stop. Investigated the 12 unfolded
  results (`shard-002073..002084`): six were normal (4 fails each); six
  (`002079..002084`, 600 documents) reported "the engine stored no file with
  this name" with zero stored files. `shard-002079` re-ran cleanly; all six
  were re-graded through `grade_parallel.py` and produced 4 fails each, the
  normal rate. Original CSVs are preserved unchanged under
  `11_REPORTS\evidence-unfolded-batch-20261215`.
- Folded and published: 210,627 graded, 209,419 pass, 1,208 fail (99.426%),
  2,085 shards, next `shard-002085`, coverage 17.18% of shards. Commit
  `f4991c2`, remote verified, 0 unfolded result files.
- `grade_queue.py`: single-instance locked runner. Each round grades the
  next ungraded shards in batches of 12 with two workers, validates every
  result CSV (100 rows, result column), quarantines invalid files as
  evidence, folds and verifies the published checkpoint after every batch,
  writes a 15-second heartbeat to `12_CHECKPOINTS\GRADING-RUNNER.json`, and
  appends one durable record per batch to `GRADING-BATCHES.jsonl`.
  `grade_queue.py --ensure` restarts a dead runner; the OpenCode automation
  "Grading queue runner (ensure alive)" runs it every 15 minutes and survives
  session/application restarts via catch-up.
- `grading_report.py` is called by `scheduled_report.py` for every slot, so
  the five active report automations (10:45, 12:00, 14:15, 15:45, 01:00 IST)
  each also deliver a grading progress report with all mandated measures.
- Memory note: other desktop applications currently hold most physical RAM
  (roughly 100-500 MB available). The runner's start floor is 50 MB free and
  it pauses below it, recording memory and disk on every batch.

## Low-resolution amount defect (fixed 2026-12-08, `4d8d924`)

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

## State at shutdown, 2026-12-09 11:35 IST (verified)

| Measure | Value |
|---|---:|
| Shards complete on disk | 12,134 (`shard-000000`..`shard-012133`) |
| Documents generated | 1,213,400 |
| Documents graded through the app | **131,227** |
| Passed | 131,226 |
| Failed | **0** |
| Accuracy on what was graded | 100.00% |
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

## Defects: none open

## Recorded grading snapshot

Run `python sync_testing_handover.py --check` to check this table against the
tracked checkpoint, or `python sync_testing_handover.py --write` to refresh it.
This is a repository snapshot, not a live worker or schedule check. The backlog
uses aggregate truth; a pass is not independent verification of each extracted
field. Pilot grades are included in the grade totals, not in shard coverage.

<!-- checkpoint-snapshot:start -->
| Measure | Recorded value |
|---|---:|
| Grade baseline recorded at | 2026-12-08T20:10:49+00:00 |
| Complete corpus shards | 12,134 |
| Documents generated | 1,213,400 |
| Documents graded (includes pilot) | 173,227 |
| Passed / failed | 173,227 / 0 |
| Accuracy under the recorded grading checks | 100.00% |
| Corpus shards graded | 1,711 |
| Pending corpus shards | 10,423 |
| Pending corpus documents | 1,042,300 |
| Corpus shard coverage | 14.10% |
| Next corpus shard | `shard-001711` |
| Documents independently field-verified | Not recorded in this checkpoint |
<!-- checkpoint-snapshot:end -->

## Historical failures (fixed; signatures preserved)

**Pair-shift on a low-resolution scan (shard 001124)** — **FIXED 2026-12-09,
`4a9cc6e`**. The 19/07 row kept its correct amount but took the previous line's
balance, so no amount could tie it and two bridges were invented. The
chain-checked re-read now evaluates *(amount, balance)* pairs: the amount must be
printed left of its balance, the pair must tie the running balance exactly, and
exactly one pair may fit. The document re-graded through the queue's own command
to 18 rows with debit ₹12,415 and credit ₹35,106 — the manifest truth — with one
recorded correction and no bridge.

Evidence: the shard result CSVs above in `08_REGRESSION`, the documents
themselves in `02_GENERATED_DOCUMENTS\shard-*\docs\banks\`, and the register
entry in `docs/IMPROVEMENTS.md` (2026-12-07, original report). Ground truth and manifests
are untouched.

## Automatic checkpoint publishing (enforced, not remembered)

One command advances the queue: `python run_batch.py --limit 12 --workers 2`. It
grades, folds, and publishes. Folding is the trigger: `factory_report.py` calls
`publish_checkpoint.py` after every successful fold against the real factory
root, so a completed batch cannot stop before its checkpoint reaches GitHub.

What the publisher does, in order:

1. **Reconcile** — reads every result CSV plus the folded baseline and refuses to
   continue if the two disagree, or if any result is still unfolded.
2. **Write atomically** — the checkpoint JSON and the handover's live-state block
   are written to temp files and moved into place, so a crash can never leave a
   half checkpoint.
3. **Validate** — re-reads both files and checks them against the measurement.
4. **Stage only two paths** — `ANTARDOC_TESTING_CHECKPOINT.json` and
   `ANTARDOC_TESTING_HANDOVER.md`. Never `git add -A`; `start-log.txt`, the
   colleague's files and generated documents are never staged.
5. **Commit, push, verify** — pushes `HEAD` to `refs/heads/darshan-branch`, then
   confirms the remote SHA with `git ls-remote`. A local commit is not success and
   a push command exiting zero is not success; only a matching remote SHA is.
6. **Record the four states separately** in
   `%LOCALAPPDATA%\CAUnpackerTestFactory\12_CHECKPOINTS\BACKUP-STATUS.json`:
   `saved_locally`, `committed`, `pushed`, `remote_verified` — plus the local and
   remote SHAs, the last error, the attempt count and the number of batches
   awaiting backup.

Failure behaviour: a failed push keeps the local commit and checkpoint, retries
with a short backoff without creating a second commit, records the exact error,
and alerts on stderr. It never force-pushes and refuses to publish from any
branch other than `darshan-branch`. Grading is never stopped because GitHub is
unavailable — the checkpoint stays durable locally and the status file says how
many batches are waiting.

Tested in `apps/engine/tests/test_publish_checkpoint.py` (13 tests): normal
publish and verified SHA; only the two paths staged while a colleague's modified
and untracked files stay untouched; a duplicate completion producing no second
commit; a failed push keeping the commit; a retry reusing that commit once
connectivity returns; a diverged remote left untouched; refusal from `main`;
count reconciliation; a stale baseline; unfolded results; a stale handover;
atomic writes; and the four-state status record.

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

Check the live scheduler before creating or replacing report jobs; this tracked
snapshot does not establish which jobs are active now. Use the recorded slots
in the checkpoint when applicable. PowerShell needs its call operator (`&`)
before a quoted Python executable path.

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
