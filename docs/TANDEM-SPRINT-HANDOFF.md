# Tandem sprint handoff: CA Unpacker

Evidence updated during the **December 10 sprint, extended to 6 p.m. IST**. Baseline: [`main` at `4e2141a`](https://github.com/Benjo600/ca-unpacker/commit/4e2141ae72e518a939add1bb2c145a93d9fc8701). The refs below are review branches, not statements that changes are merged, deployed, or ready for real client data. Test results are local unless noted.

## Branch evidence

| Review branch and pinned commit | What Benny can review | Verification |
| --- | --- | --- |
| [`docs/current-capability-evidence` · `cc78b3c`](https://github.com/Benjo600/ca-unpacker/commit/cc78b3c85ddbeeb3f0ae741a9370c3ecc61ddfc7) | README map of implemented, limited, and unverified capabilities | 12 source refs checked. Windows checkout failed before tests; not a Windows pass. |
| [`test/unreadable-scan-export` · `d0b4354`](https://github.com/Benjo600/ca-unpacker/commit/d0b435438d7c55072a67c440b7c6f310d2a9f1c3) | Unreadable scan flagged for review and kept out of workbook transactions | 14 existing OCR tests on main plus one new end-to-end regression. |
| [`fix/profession-review-freshness` · `85752f9`](https://github.com/Benjo600/ca-unpacker/commit/85752f95f355ba38d0bca326000e548d6ebd8032) | Keeps archived reviews retrievable while requiring current checks to rerun after a profession change. | 12 Python tests and Node settings/syntax checks passed; use this revision, not `e961c4f`. |
| [`fix/invoice-credit-note-matching` · `3737287`](https://github.com/Benjo600/ca-unpacker/commit/373728772ee41d0b5ffad8fb38616fdc8f464fe1) | Separate credit-note identities; ambiguous matches need review | 183 tests passed, 108 subtests passed, 1 skipped. |
| [`fix/scan-review-source-preview` · `6066837`](https://github.com/Benjo600/ca-unpacker/commit/60668370eaf4b55ba69778c51890f2008ea3d9dc) | Reviewers can still see available source evidence for a flagged scan | 23 tests passed. |

| [`fix/tally-voucher-amount-evidence` · `7b0e278`](https://github.com/Benjo600/ca-unpacker/commit/7b0e2788af5c74a7b5c1de953c1761834049bc0d) | Uses the verified voucher/party amount; flags ambiguity instead of guessing. | 110 focused tests plus 8 import/workbook checks passed, covering synthetic Tally and GST. |
| [`fix/updater-interrupted-retry` · `fb80d66`](https://github.com/Benjo600/ca-unpacker/commit/fb80d6613292acf3c37fbd88b44bc4850aad9b7d) | Canceled verification never marks an update Ready; failed promotion cleans partial staging. | 99 tests and 18 subtests passed, 1 skipped. Mock transport only; signed Windows update not verified. |
| [`review/document-review-studio-pilot` · `6b3b014`](https://github.com/Benjo600/ca-unpacker/commit/6b3b014ee08d51c74c2109597d52a39c34dc0de9) | Standalone review UI shows the rendered original beside the selected row, with contrast and keyboard checks. | Six Node/Chromium checks passed with fictional evidence, not native Windows or production integration. |
| [`feat/factory-field-accuracy` · `407d222`](https://github.com/Benjo600/ca-unpacker/commit/407d222d125e7ca5d7fd03b948f5afffb59e27fd) | Adds field-level grading for dates, narration and amounts, including missing and ambiguous values. | 63 tests. Small synthetic dataset; independent validation is open. |
| [`fix/factory-small-shard-quotas` · `f2d8ba5`](https://github.com/Benjo600/ca-unpacker/commit/f2d8ba535231522761e0d10e50010bf7cf9d119b) | Keeps generation within planned quotas on resume; refuses a changed target. | 49 tests, including resuming to exactly 10; no large benchmark. |
| [`docs/resumable-large-folder-design` · `e8d3f52`](https://github.com/Benjo600/ca-unpacker/commit/e8d3f529af1e0b05e7bb03b46bc41ed3ca934fdd) | Designs bounded import and recovery; current limits are unchanged. | Design only. |
| [`test/managed-intake-resume-proof` · `2612b75`](https://github.com/Benjo600/ca-unpacker/commit/2612b75fddb672f4c3d1e49ffe06e836c06cb6e0) | Proves retention after a forced exit after the managed-file commit, re-drop dedupe and simulated usage retry once. | 10 tests and 8 subtests; no production resume or live billing proof. |
| [`docs/tandem-bank-demo` · `012f531`](https://github.com/Benjo600/ca-unpacker/commit/012f531742bad8613df8fe7fdad58045b5da4090) | Synthetic SBI PDF-to-Excel demo with 25 rows; missing independent closing balance is left unverified. | Demo only, not pilot/customer evidence. |
| [`docs/first-ca-firm-pilot-profile` · `316b33c`](https://github.com/Benjo600/ca-unpacker/commit/316b33c49b66e4dbf7e4b67326a5d1c81533d93f) | Pilot profile and paid-pilot criteria. | No outreach or paid pilot. |
| [`docs/tandem-privacy-verification` · `7c5e41e`](https://github.com/Benjo600/ca-unpacker/commit/7c5e41e6ee7654e7d0a73d1d8efacf8b5938f5f4) | Technical privacy verification checklist; policies are unchanged. | Business approval and signed staging checks remain open. |

| [`review/desktop-boot-animation` · `0216449`](https://github.com/Benjo600/ca-unpacker/commit/0216449cbc87b71f0a4e8e158a88195d6804e2c8) | Adds a short, decorative startup animation that respects reduced motion and preserves readable status. | Local Chromium and focused Node behavior passed. Packaged Windows not verified. |
| [`fix/period-recon-export-evidence` · `4078631`](https://github.com/Benjo600/ca-unpacker/commit/4078631e5118b0953b407a6d017944d08444388d) | Exceptions Only and Reconciliation Summary retain source references, carry a unique ID and no longer overwrite previously exported files. | 45 tests passed, including reopen checks for both generated workbooks. Broader export-evidence task remains open. |

| [`review/desktop-logo-assets` · `28fbd81`](https://github.com/Benjo600/ca-unpacker/commit/28fbd81f9e146520c9ee4eae90a01cf2e7582b20) | Aligns desktop favicon and Windows installer icon with the existing ledger mark. No rebrand or website change. | Two Node checks passed; all eight icon sizes decoded. Windows installation not tested. |

| [`fix/gst-portal-export-evidence` · `0a28d7a`](https://github.com/Benjo600/ca-unpacker/commit/0a28d7a285499f410e8539e495dc9e35fab4cd30) | Adds a separate atomic evidence manifest with a unique ID and hash per portal export and references to their actual contributors. Upload JSON remains byte-identical; evidence metadata does not inflate data row totals. | 68 focused tests passed. Real synthetic intake, SQLite, both JSON files, a workbook and the pack manifest reopened. No portal submission or packaged Windows check. |

| [`fix/intake-verified-copy-candidates` · `91b2278`](https://github.com/Benjo600/ca-unpacker/commit/91b2278d90d2e2adb64ef920e11270dc1fb201c4) | Adds a durable record and read-only check for verified copies left before the file catalog commit. Recovery candidates are not attached or billed automatically. | 84 focused tests and 16 subtests, including real process exits around the rename, deleted original, tampered copy and retry. Production automatic resume, hosted billing and Windows remain open. |

| [`review/interrupted-import-copy-check` · `88dea31`](https://github.com/Benjo600/ca-unpacker/commit/88dea310ce232051b024f0494521c0457fdd23a2) | Adds a read-only check of the latest interrupted copy for the active owner/period. Stacked on `91b2278`. Not automatic resume. | 89 Python tests, 16 subtests and 24 Node checks passed; uses no live billing or native Windows. |
| [`fix/recon-file-ids-and-pdf-evidence` · `2b423af`](https://github.com/Benjo600/ca-unpacker/commit/2b423af2381992f2983c3ab97cfcc6f5dd2143cb) | Gives standalone reconciliation XLSX and PDF distinct IDs and retains the shared bundle ID. PDF lists safe source references. Stacked on `b5e99ac`. | 36 tests passed, reopening both files after an actual synthetic desktop/SQLite export. Windows not tested. |

| [`fix/period-workbook-source-evidence` · `1253515`](https://github.com/Benjo600/ca-unpacker/commit/12535157fbbabebbafafaa0500d324259d5ac882) | Adds an Evidence Sources tab to File Review and GST Cannot Include with exact source IDs/digests and internal row links; unknown relationships stay unresolved. Stacked on the GST evidence branch. | 88 tests + 7 subtests standalone; 95 + 7 with workbook IDs after resolving the local shared import. Other worksheet families and native source-preview links remain open. |

| [`review/intake-atomic-receipts` · `e273780`](https://github.com/Benjo600/ca-unpacker/commit/e273780a6bf29fc17c3cd50aaf16f6bad27461a3) | Stores the file registration and a stable billing receipt together in a single SQLite transaction. Stacked on `88dea31`; not wired to app or billing sender. | 33 tests passed, including real process exits before and after commit, duplicate replay, scope and migration. Production resume stays open. |

| [`fix/bank-and-grid-source-evidence` · `467bc36`](https://github.com/Benjo600/ca-unpacker/commit/467bc3697f91d2be0a0297751086566ce4a71eef) | Traces accepted/pending bank rows and actual Books/2B matching inputs, including splits and credit notes; marks inferred rows and unconfirmed bank hints. Stacked on period workbook evidence. | 117 focused tests + 7 subtests, including live local SQLite fixture intake and opening the generated workbooks. Broader lineage remains open. |

| [`docs/usage-staging-verification` · `f6f80f4`](https://github.com/Benjo600/ca-unpacker/commit/f6f80f4e599797b469f7f626d1b0934f2ed81130) | Gives exact staging steps for UTC rollover, two-device convergence and admin-adjusted expiry; repairs the rollback-only test for the current database function. | 18 mocked desktop checks and both SQL fixtures passed against exact migrations in memory. No hosted staging or Windows sign-off. |

| [`fix/file-review-comparison-evidence` · `f7ec695`](https://github.com/Benjo600/ca-unpacker/commit/f7ec695dacf005acc71269156f4ebd14cd7baf1a) | File Review calculations identify actually summed, selected, matched, or boundary source rows. Known file IDs and recorded digests only; unresolved rows stay explicit. Stacked on bank/grid evidence. | 120 tests + 7 subtests; includes synthetic purchase PDF and 2B intake through SQLite and workbook reopen. Existing calculation values and persisted summary JSON are unchanged. |

| [`fix/register-gst-source-evidence` · `b42aae3`](https://github.com/Benjo600/ca-unpacker/commit/b42aae31cc92df721a3bb45d0c524c71caac36db) | Adds portable Evidence Sources for Purchase, Sales, Books, SAP+vendor and formatted GSTR-1/2A/2B/3B, including actual filtered rows. Stacked on File Review comparison evidence. | 109 tests + 14 subtests; real synthetic intake and reopen for each output family. Existing data sheets and amounts unchanged. |

Related reminder evidence remains on two separate branches: [delivery-status UI · `a3d939f`](https://github.com/Benjo600/ca-unpacker/commit/a3d939f469c621f1c944904aff959aac8a2b1c41) (22 desktop JS tests passed) and [restart and cancellation regression · `14a8168`](https://github.com/Benjo600/ca-unpacker/commit/14a8168af72df34afe942b052a2fe2d3682dd562) (12 focused tests passed; dummy relay only). Neither is needed to reproduce the separate main-branch composition check below.

## Integrated local check

The current profession compatibility fix, invoice/credit-note fix, scan preview fix and Tally voucher fix applied together in a disposable checkout. Exact branch blobs matched; **46 focused Python tests, 2 subtests and 18 UI suites passed**. A path-case test failed identically on baseline Linux and the combined checkout; the broad Linux run was interrupted. No combined branch was published and no signed Windows or hosted check is implied.

## Checks on main without a new patch

- **Import retries:** 8 focused Python tests and the relevant SQL migrations executed in PGlite.
- **Dashboard and local expiry:** 10 focused Python tests, local web fixtures, and PGlite. This did not verify a hosted account or database.
- **Tracker search and expansion:** exercised in the UI.
- **Missing-document reminders:** 8 engine tests and 1 desktop JS test, plus a dummy-relay flow through the desktop bridge. The relay received the approved draft exactly; reused approval and stale draft evidence were rejected. One follow-up contained only the outstanding item; completion or manual closure stopped further sends. No real email.
- **Startup animation:** 9 local JS checks. Not a native Windows startup check.
- **XLSX/CSV:** synthetic Zoho inputs passed normal import and workbook generation.

## Before pilot or release

- **Real Windows:** on a clean checkout or packaged install, start with the [checkout-only review fix](https://github.com/Benjo600/ca-unpacker/tree/fix/windows-checkout-stray-gitlink). The [baseline Windows job](https://github.com/Benjo600/ca-unpacker/actions/runs/48077288754) stopped before tests or packaging. Verify package launch, sign-in, document import, scan review with source preview, and opening the generated workbook. Recheck on the exact candidate commit rather than carrying over Linux test results.
- **Isolated staging:** verify the candidate migrations and account/licensing behavior in a non-production environment. Use a dummy mail relay for reminder checks; relay acceptance does not confirm inbox delivery. Keep real client files out of these checks.
- **Still open:** production large-folder resume, actual Windows large-folder benchmarks, independent anonymized field-accuracy fixtures, website-to-desktop sign-in, and the real-account release checks. The tracker snapshot is **54 of 111 done (34 newly verified), 57 open**. Do not mark broader or acceptance tasks complete on the strength of focused tests.

The portal JSON provenance gap is addressed on its separate review branch without changing the portal payloads. The latest GST branch and the client pack IDs, reconciliation IDs and period reconciliation evidence patches passed 101 focused checks together locally. Both pipeline imports had to be kept when resolving one shared-line conflict; no combined branch was pushed. The broader item stays open: standalone reconciliation PDF source references and distinct XLSX/PDF IDs are now covered on an explicitly stacked patch, but period workbooks do not all have portable source lineage. The four newest export branches passed **117 Python tests, 7 subtests, and the reconciliation UI suite** in a disposable checkout. A synthetic Tally pack confirmed four distinct workbook IDs, internal evidence links, and matching checksums for both portal files. No combined branch was published. Needs Review, Treatment Review and Preflight evidence, originals without recorded digests and native original navigation are still outside verified scope.

## Latest local export integration

Exact inputs were baseline `4e2141a`, client-pack IDs `700b8d4`, standalone recon PDF/Excel `2b423af`, period recon workbooks `4078631`, and register/GST stack `b42aae3`. Both imports were retained for the only conflict, in `apps/engine/pipeline.py`. **153 Python tests, 7 subtests and the reconciliation UI suite passed.** Separate synthetic packs had 17 distinct workbook IDs, unchanged business cell values and pack row totals, and byte-identical GSTR-1/3B upload payloads against main. Bank Balance Check gained the expected evidence navigation row. This was a disposable checkout, not a combined remote branch, Windows build, hosted test or portal submission.

## What to review first

1. **Windows checkout:** select `fix/windows-checkout-stray-gitlink` and manually dispatch [Build Windows Installer](https://github.com/Benjo600/ca-unpacker/blob/fix/windows-checkout-stray-gitlink/.github/workflows/build-installer.yml). A branch push alone does not run it. This tests checkout, Python, and the UI on Windows; its package job only runs on `main`. To test an installer without merging, use a clean Windows build or an approved review-only packaging workflow. Signed installation and upgrade remain separate checks.
2. **Exports:** the top of the GST/workbook stack is `b42aae3`; do not apply its intermediate branches a second time. Review it with `700b8d4`, `2b423af` (which includes `b5e99ac`) and `4078631`. A shared import anchor in `pipeline.py` requires keeping both imports. The disposable integration was not pushed.
3. **Interrupted import:** `e273780` includes the verified-copy checkpoint and read-only desktop prompt. The latest receipt primitive is only a proof: it has no app caller or billing sender. Do not review it as production resume.
4. **Hosted usage:** use `f6f80f4` in an isolated non-production project after an explicit staging setup. The rollback-only tests do not verify the hosted account, two-device state or hosted plan dates.

## Attaching evidence to the next patch

Record the task name, branch, immutable commit link, base SHA, test command, outcome (including skips/failures), and environment on the relevant branch or task. Link the exact regression, and link any sanitized output or run log instead of copying it across docs. For a no-change check, link the commit actually tested. Keep Windows, staging, or release acceptance explicitly open until verified on the candidate.
