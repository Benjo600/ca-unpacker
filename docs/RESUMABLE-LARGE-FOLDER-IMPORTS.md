# Resumable large-folder imports: design proposal

Status: design only. No limits, usage rules, or release behavior are changed by
this document. Baseline: [`main` at `4e2141ae72e518a939add1bb2c145a93d9fc8701`](https://github.com/Benjo600/ca-unpacker/commit/4e2141ae72e518a939add1bb2c145a93d9fc8701).

## Current behavior and constraints

- [Import admission and storage](../apps/engine/dump.py): the intake preflight
  rejects a selection beyond 400 unique paths before copying. Archive expansion
  also receives a 400-file/1 GiB bound. There is a separate folder preview helper
  that can return the first 400 plus a truncation flag; truncation is not a
  resumable import. The walk has a 12,000-entry and 64-level ceiling. A period
  rejects admission above 2,000 stored documents or 2 GiB; per-file copy is
  limited to 100 MiB. Keep all existing limits as launch guardrails.
- One admitted job copies into the selected period using a temporary file,
  publishes the verified copy, commits its row, and later parses the period.
  Cancellation is cooperative. Already retained copies are kept; the current
  process records their usage in a finalizer. On restart, orphaned active jobs
  are marked failed, not resumed. A forced stop can occur after rename or row
  commit and before the finalizer runs.
- [Usage sync](../apps/engine/auth.py) already persists an account-scoped queue
  and replays same-month usage with original receipt IDs. It does not replace a
  durable mapping from an import item to its billable event.
  [Parser bounds](parser-budgets.md) are cooperative and cannot interrupt a
  stalled native call.

## Repeat the current 400-file boundary check

From a source checkout with `requirements-dev.txt` installed:

```powershell
$env:CA_UNPACKER_RUN_BOUNDED_INTAKE = '1'
python -m pytest -q -s apps/engine/tests/test_bulk_resilience.py
Remove-Item Env:CA_UNPACKER_RUN_BOUNDED_INTAKE
```

On Linux or macOS:

```sh
CA_UNPACKER_RUN_BOUNDED_INTAKE=1 python -m pytest -q -s apps/engine/tests/test_bulk_resilience.py
```

The opt-in test creates 400 tiny unique synthetic bank statements in nested
folders and runs the ordinary intake and parser. It checks the reopened job,
retained bytes, exact file and parser-row counts, and local fixture-only usage,
then drops the same folder again. The reopened retry must report 400 duplicates,
keep only 50 sample names, retain exactly the same records, and leave local usage
at 400. Between those drops, a physical 401st file proves that rejecting the
oversized selection doesn't replace the existing pack or add usage. The test then
imports that one file separately and verifies 401 retained records and 401 local
usage. This is a manual split, not an automatic queue or resume. Timings are
reported without a performance threshold.
It runs in an isolated test workspace without a live sign-in or client files.

The same suite separately checks over-limit admission with a virtual
half-million-entry iterator: it stops at entry 401 and does not materialize a
large folder. These checks are source-checkout evidence, not signed Windows
performance, hosted allowance validation, or proof of crash-resume support.

## Proposed flow

1. **Before copying:** show the target organization/client/period, file and byte
   limits, current available period capacity and any skipped paths. Stream a
   preflight walk into a bounded temporary plan. Complete admission before
   publishing files; if the scan ceiling or period capacity is exceeded, decline
   the plan with an actionable split-work message, not “file not found,” a
   truncated success, or an implied half-million-file import. Do not traverse
   links or weaken archive caps. First version: the folder must fit in one
   period; operators can split larger jobs explicitly.
2. **Durable queue:** promote the admitted plan into the account's local library
   database. Key by authenticated user and organization, client, period, plan ID
   and item ID. Verify scope and local-library ownership when starting, resuming,
   opening a path or publishing a pack; do not resume under a different sign-in or
   after deletion of the target period. Keep original path/size/timestamp and
   content hash when known locally only, never in telemetry. Journal a
   deterministic staged/destination key and per-item outcome. Allow one writer
   per period and one active large-folder queue per library initially. Start
   with 100 items per chunk, one parser worker and load at most one chunk into
   memory; lower chunk size if benchmarked disk/byte limits require it. Recheck
   period and quota before each chunk; acknowledge already-committed copies only
   once. Do not build the entire period pack after every chunk: make progress
   visible and publish a single consistent results pack once the plan settles.
3. **Copy and checkpoint:** claim a chunk durably. Use the existing verified
   temporary-copy pattern on the same volume and record the planned destination
   before rename. After verification and atomic rename, commit the retained
   copy's index row, item outcome and billing outbox intent in the same local DB
   transaction. A duplicate verified against the same client's period is
   recorded as skipped, not charged twice; do not share duplicate lookup with
   another account or client. Use a stable receipt key assigned in that
   transaction; if billing groups events, persist the member set and amount
   before the first send so retries cannot change the amount under the same
   receipt. Use existing service idempotency; on rollover, hold old-month
   receipts for explicit reconciliation, never silently move them to a new month.
4. **Restart and source changes:** release dead claims only after acquiring the
   library's single-writer lock. Reconcile known staging/destination keys before
   retrying. For a verified renamed copy with no row, finish the intended DB
   commit only after the bytes still match the journal; delete or quarantine
   only files owned by this exact plan. For a retained copy with no parse
   result, parse the retained copy without recopying or charging. Complete any
   unacknowledged billing with the same receipt ID. Mark a vanished original
   that has no retained copy as “Source moved or unavailable,” continue the
   remaining items, and offer a scoped retry. A changed original needs explicit
   review/reselection; never silently substitute it. Avoid deleting a previous
   valid output pack while rebuilding after interruption.
5. **User controls:** Pause after the current safe checkpoint; on launch show
   Resume/Discard remaining work, with counts for pending, retained, parsed,
   skipped and needing review. Discard doesn't delete committed client files or
   waive already-earned usage. Don't present 100% completion if parsing, review
   or usage synchronization is pending; show the status of each independently.

## Acceptance matrix (still to run)

Use synthetic or anonymized cases on two clean Windows configurations (standard
user; lower-memory and normal RAM). Record exact commit, build hash/signature,
Windows/OCR versions, file and byte distribution, disk/RAM, elapsed time, peak
working set, maximum outstanding items and UI responsiveness. Repeat each run
three times from a clean library; compare against the existing branch behavior.
Illustrative initial performance targets: one active chunk (100 or fewer items),
under 500 ms from Pause click to visible acknowledgement while work is active
(not necessarily to cancellation), no hung UI or process exit. Report any
breach rather than changing caps to pass.

| Case | Pass condition |
|---|---|
| 399 / 400 / 401 ordinary entries and nested folders | Legacy single-intake boundaries still hold; the new explicit queued path handles 401 in bounded chunks only within approved limits. |
| 1,999 / 2,000 / 2,001 period total; per-file/archive/period byte boundaries | Capacity and existing parser/scan bounds never silently expand; out-of-capacity plans make no new retained copies or charges. |
| 12,000 scan boundary and 500,000-entry oversized-folder rejection | Walk stops at cap; user sees split/reselect instructions, no partial-success label, no import or charge. This is a rejection test, not a throughput claim. |
| Stop before rename, after rename before DB commit, after commit before parse, after billing send before acknowledgement | Resume produces the same retained hashes and results as uninterrupted work; no orphan plan copies, duplicate rows or duplicate receipts. |
| Source moved/modified, unreadable scan, app closed, disk full and network drop/reconnect | Expected item outcomes, valid partial results preserved, no unrelated corruption, and accurate billing/pending labels across UTC rollover. |
| Client or account switch, identical file in another client, deleted period | No cross-client resume or deduplication, no cross-account billing, no stale plan resurrection. |

Ownership proposal: Darshan implements and runs the Windows stability matrix;
Benny validates the usage/receipt scenarios with synthetic firms in staging.
These are next steps, not completed implementation or test tasks.
