# Tandem sprint handoff: CA Unpacker

Evidence cutoff: **2026-12-10, 07:01 UTC**. Baseline: [`main` at `4e2141a`](https://github.com/Benjo600/ca-unpacker/commit/4e2141ae72e518a939add1bb2c145a93d9fc8701). The refs below are review branches, not statements that changes are merged, deployed, or ready for real client data. Test results are local unless noted.

## Branch evidence

| Review branch and pinned commit | What Benny can review | Verification |
| --- | --- | --- |
| [`docs/current-capability-evidence` · `cc78b3c`](https://github.com/Benjo600/ca-unpacker/commit/cc78b3c85ddbeeb3f0ae741a9370c3ecc61ddfc7) | README map of implemented, limited, and unverified capabilities | 12 source refs checked. Windows checkout failed before tests; not a Windows pass. |
| [`test/unreadable-scan-export` · `d0b4354`](https://github.com/Benjo600/ca-unpacker/commit/d0b435438d7c55072a67c440b7c6f310d2a9f1c3) | Unreadable scan flagged for review and kept out of workbook transactions | 14 existing OCR tests on main plus one new end-to-end regression. |
| [`fix/profession-review-freshness` · `e961c4f`](https://github.com/Benjo600/ca-unpacker/commit/e961c4fc161d4695c90c21e5dbf5e35939638f7e) | Old profession-based checks hidden until rebuild after the profession changes | 9 Python tests and the Node settings check passed. |
| [`fix/invoice-credit-note-matching` · `3737287`](https://github.com/Benjo600/ca-unpacker/commit/373728772ee41d0b5ffad8fb38616fdc8f464fe1) | Separate credit-note identities; ambiguous matches need review | 183 tests passed, 108 subtests passed, 1 skipped. |
| [`fix/scan-review-source-preview` · `6066837`](https://github.com/Benjo600/ca-unpacker/commit/60668370eaf4b55ba69778c51890f2008ea3d9dc) | Reviewers can still see available source evidence for a flagged scan | 23 tests passed. |

Related reminder evidence remains on two separate branches: [delivery-status UI · `a3d939f`](https://github.com/Benjo600/ca-unpacker/commit/a3d939f469c621f1c944904aff959aac8a2b1c41) (22 desktop JS tests passed) and [restart and cancellation regression · `14a8168`](https://github.com/Benjo600/ca-unpacker/commit/14a8168af72df34afe942b052a2fe2d3682dd562) (12 focused tests passed; dummy relay only). Neither is needed to reproduce the separate main-branch composition check below.

## Checks on main without a new patch

- **Import retries:** 8 focused Python tests and the relevant SQL migrations executed in PGlite.
- **Dashboard and local expiry:** 10 focused Python tests, local web fixtures, and PGlite. This did not verify a hosted account or database.
- **Tracker search and expansion:** exercised in the UI.
- **Missing-document reminders:** 8 engine tests and 1 desktop JS test, plus a dummy-relay flow through the desktop bridge. The relay received the approved draft exactly; reused approval and stale draft evidence were rejected. One follow-up contained only the outstanding item; completion or manual closure stopped further sends. No real email.
- **Startup animation:** 9 local JS checks. Not a native Windows startup check.
- **XLSX/CSV:** synthetic Zoho inputs passed normal import and workbook generation.

## Before pilot or release

- **Real Windows:** on a clean checkout or packaged install, resolve checkout blockers first. Verify package launch, sign-in, document import, scan review with source preview, and opening the generated workbook. Recheck on the exact candidate commit rather than carrying over Linux test results.
- **Isolated staging:** verify the candidate migrations and account/licensing behavior in a non-production environment. Use a dummy mail relay for reminder checks; relay acceptance does not confirm inbox delivery. Keep real client files out of these checks.
- **Still in progress at cutoff:** Tally/GST input review, PDF coverage, pilot runbook, and large-folder design. This handoff does not award those items a pass.

## Attaching evidence to the next patch

Record the task name, branch, immutable commit link, base SHA, test command, outcome (including skips/failures), and environment on the relevant branch or task. Link the exact regression, and link any sanitized output or run log instead of copying it across docs. For a no-change check, link the commit actually tested. Keep Windows, staging, or release acceptance explicitly open until verified on the candidate.
