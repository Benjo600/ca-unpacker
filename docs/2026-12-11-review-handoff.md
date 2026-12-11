# December 11 CA Unpacker review handoff

Morning checkpoint: Tandem **55 of 111 done, 56 open** (Roadmap 45/94; UI redesign 10/17). The one new closure was the field-grading leaf. These are review branches only; this handoff does not merge changes or approve a release. Baseline: `0a38e65052f61937251726ae5d217b76c4a56cfb`.

| Review branch | What was verified |
| --- | --- |
| [Windows pack-folder assertions](https://github.com/Benjo600/ca-unpacker/tree/fix/windows-pack-folder-path-tests) `458aade` | Test-only: compares actual folders when Windows uses a short path alias. 20 settings tests and 5 subtests passed locally; a synthetic alias reproduced all four failures before the fix. |
| [Installer build inputs](https://github.com/Benjo600/ca-unpacker/tree/fix/installer-pinned-build-inputs) `87a7b1b` | Pins PyInstaller and hooks for both build entry points; 3 tests passed and Windows x64/Python 3.13 wheel availability checked. Does not prove reproducible installer bytes. |
| [Invoice field grading](https://github.com/Benjo600/ca-unpacker/tree/fix/field-grading-invoice-ground-truth) `40f5432` | 90 focused tests passed. Invoice date, number and GSTIN graded against separate generated truth, not independently supplied real documents. |
| [Preflight evidence](https://github.com/Benjo600/ca-unpacker/tree/fix/preflight-unreadable-source-evidence) `ad8136a` | 78 tests passed; unreadable retained files link to the actual local catalog records. |
| [Needs Review evidence](https://github.com/Benjo600/ca-unpacker/tree/fix/needs-review-source-evidence) `e2e2d98` | 77 tests passed; missing originals stay unresolved. |
| [Treatment Review evidence](https://github.com/Benjo600/ca-unpacker/tree/fix/treatment-review-source-evidence) `62f1cd5` | 110 tests and 7 subtests passed; links show sampled evidence, not a full audit of amounts. |
| [Expense Heads source evidence](https://github.com/Benjo600/ca-unpacker/tree/fix/treatment-expense-head-source-evidence) `187da4c` | Links mapped and unmapped amounts to every known contributor, not just display samples; no JSON or totals change. Stacked on Treatment Review `62f1cd5`. 126 tests and 7 subtests passed. |
| [Exact duplicate-import count](https://github.com/Benjo600/ca-unpacker/tree/fix/duplicate-intake-exact-count) `db56dcf` | Exactly 55 duplicates after reopening the job, capped at 50 displayed names, no new files or usage. 73 Python tests, 11 subtests, 21 UI suites passed. Includes the [wording fix](https://github.com/Benjo600/ca-unpacker/tree/fix/duplicate-intake-count-wording) `3856cdb`; review the stacked branch or take its commits in order. |
| [400-file engine intake test](https://github.com/Benjo600/ca-unpacker/tree/test/bounded-intake-400-fixture) `89fd2be` | Opt-in synthetic Linux test: 400 retained PDFs matched their digests, all 1,200 rows parsed, and local usage was exactly 400. All 11 tests passed, including the separate virtual over-cap case. Engine intake took about two minutes in this checkout; not a packaged Windows benchmark. |

The four evidence fixes were composed locally: 152 tests and 7 subtests passed. No combined branch was pushed. Remaining aggregate evidence and native source navigation are still open.

## Windows verification is still open

The [Windows push run on the audited main](https://github.com/Benjo600/ca-unpacker/actions/runs/48590941655) passed checkout and failed four Python assertions comparing short and expanded path spellings. It did not run UI tests or build an installer. The fix branch is verified locally; no Windows run has been triggered for it.

Next, an authorized repository user can select the **Windows pack-folder test fix branch** under Actions → build-installer → Run workflow. Check the branch, exact commit and result. The installer job is restricted to main, so a review-branch pass is only proof of Windows tests. Separate release evidence still needed: signed installer digest, clean launch and upgrade with synthetic documents, and hosted staging usage/release checks.

## 11:45 IST checkpoint: full-batch duplicate re-drop

- [`test/full-batch-duplicate-retry`](https://github.com/Benjo600/ca-unpacker/tree/test/full-batch-duplicate-retry) (`95a0261`, stacked on `fix/duplicate-intake-exact-count`): combines the bounded test and exact count. Linux source checkout, Python 3.12.16: intake 400 distinct tiny PDFs (~123 seconds), then re-drop the same 400 (~62 seconds). The reopened job reports all 400 duplicates, stores 50 sample names, accepts zero new files, preserves record IDs/digests/row counts, and leaves local usage at 400. Eleven Python tests passed, ten import/UI checks passed, and the default opt-in skip was verified. No production changes in this test commit. The second drop still runs period parsing, so this is count/copy correctness evidence, not a speed, crash-resume, signed Windows, or hosted billing result.
- Tandem rechecked live: **55 of 111 done, 56 open** (Roadmap 45/94; UI 10/17). No broader gate closed. Main remains `0a38e65`, with no newer exact Windows result seen at this checkpoint.

## 12:15 IST checkpoint: one branch for Windows verification

- [`review/windows-verification-dec11`](https://github.com/Benjo600/ca-unpacker/tree/review/windows-verification-dec11) at `2607f6c` combines the pinned installer inputs with the folder identity assertions. GitHub's tree matches the tested checkout; it has no stray gitlink. Main remains `0a38e65`. No CI run, installer, merge, or release was started.
- Linux source check using pinned direct runtime/dev requirements: **21 focused Python tests, 5 subtests, and all 21 CI-pattern desktop JS suites passed.** Full Python: **1,748 passed, 252 subtests passed, 12 skipped, 6 failed**, versus **1,747 passed, 252 subtests passed, 12 skipped, the same six failures** on exact main in the same environment. The failing cases are Windows-path casing, the Windows-only `taskkill` helper, and three library-lock tests. No new failing test was observed; this is not a green full suite or a Windows result.
- Next Windows check: [open build-installer Actions](https://github.com/Benjo600/ca-unpacker/actions/workflows/build-installer.yml), choose **Run workflow** → **review/windows-verification-dec11**, and confirm the run uses `2607f6c`. On that branch, Windows Python and UI tests can run; the installer job is intentionally main-only. Record the run link and outcome before closing any Windows test task. A signed clean install and upgrade remain separate.
- Tandem still **55 done / 56 open**. No checkbox changed.

## 12:45 IST checkpoint: GSTR-2B duplicate review

- [`fix/file-review-document-families`](https://github.com/Benjo600/ca-unpacker/tree/fix/file-review-document-families) at `5f7453f`. File Review previously treated a bill, portal note, and identified debit note with the same supplier/reference as three repeated bills. It now checks their numbering separately, still flags real repeats in each group, and uses neutral review wording instead of telling the reviewer to delete a record. The regression parses a synthetic GSTR-2B JSON and verifies its exact linked rows (including a skipped ordinal between two matching notes). No input rows, totals, reconciliation logic, portal bytes, or filing behavior changed.
- Targeted Linux verification: **90 Python tests, 7 subtests, and 2 desktop evidence UI tests passed**. The regression failed on unchanged main first. Published tree verified. Main unchanged; no broader Tandem gate closed. Last live Tandem: **55 done / 56 open**.

## 13:15 IST checkpoint: physical over-limit folder and manual split

- [`test/oversized-folder-manual-split`](https://github.com/Benjo600/ca-unpacker/tree/test/oversized-folder-manual-split) at `2dc3cd0`, stacked on the full-batch duplicate retry test. With a valid 400-file pack, a nested folder containing 401 real synthetic PDFs was rejected with the size message. Retained records, local usage and the pack generation and manifest bytes stayed unchanged. Re-dropping the original 400 again added no usage. Selecting the extra file separately added exactly one retained record, three parsed rows, and one local usage unit. **11 opt-in Python and 6 desktop import checks passed**; normal tests keep the expensive fixture skipped.
- This verifies the current cap and manual recovery on Linux, not automatic resume, a 500,000-file import, Windows performance, or hosted billing. No production files changed on this test branch. Main remained `0a38e65`; live Tandem **55 done / 56 open**, no checkbox changed.

## 13:45 IST checkpoint: pack evidence compatibility

- In a disposable local checkout of `0a38e65`, applied Preflight, Needs Review, Treatment sample and expense contributor, and GSTR-2B duplicate review changes together. They applied cleanly. **107 focused Python tests and 7 subtests passed**; no combined remote branch was created.
- Rebuilt the same four-file synthetic pack (bank PDF, invoice PDF, unreadable image, Tally sales XML) on untouched main and the local composition. The two GSTR upload files were byte-identical; the catalog results, 10 reported pack rows, and 14 existing business worksheets' cell values were unchanged. Nine workbooks retained distinct export IDs from one pack ID. Preflight, Needs Review, and Treatment exposed new evidence rows with internal-only links. Administrative IDs and cover/evidence presentation are excluded from the business-cell comparison. The fixture does not replace Windows, portal acceptance, or real-client validation.
- No change to main, no broader tracker closure, and no publication.

## Evening extension: review mockup and Tandem evidence

- [Document-review prototype refinement](https://github.com/Benjo600/ca-unpacker/tree/review/document-review-studio-refinement) at `145c159` is a prototype-only branch. The filter reports visible vs. total documents; the preview distinguishes the original fictional PDF from sample pages. All six Node/Chromium checks passed, including keyboard operation, source PDF rendering, forced colors, reduced motion and no horizontal overflow from 320 to 1440 CSS pixels. No runtime or workflow change.
- Tandem verified after refresh: **56 of 111 done / 55 open** (Roadmap 45/94; UI 11/17). Checked off the exact dummy-data mockup only. Founder review, Windows installer and broader redesign remain open. Saved progress directly on the open evidence-links, Windows folder benchmark, and exact Windows CI/signed-checksum entries.
