# Verification log — ANTARDOC security programme

Actual results, recorded when they were produced. A number here is only ever a
test run that happened on the tree named beside it. Reports quote this file; no
report invents a count.

## Phase 1 — integrity, dependency scanning, stale fixture

- Branch `darshan-branch`, commit `8619b4e`.
- Full suite: **1882 passed, 0 failed, 10 skipped, 252 subtests** (10m28s).
- Integrity: 52 engine tests, 10 gate tests, 10 wiring contracts.
- Clean bundle: 8,923 files / 1.17 GB verified in 27.3s; one appended byte and
  one deleted module both refused and recovered; version mismatch refused in
  0.09s.
- pip-audit: no known vulnerabilities. npm audit: 0 vulnerabilities.

## Phase 2 — authentication, sessions, security events

- Commit `b54c816`.
- Full suite: **1920 passed, 0 failed, 10 skipped, 252 subtests**.
- Phase 2 tests: 28 session/throttle/logging; 10 authorisation contracts.
- Verified: restart does not clear the wait; log detects edit, deletion and
  forged append; redaction removes addresses, tokens and passwords; 30-day
  migration keeps a valid session.

## Phase 3 — parser isolation

- Commit `61cfade`.
- Full suite: **1936 passed, 0 failed, 10 skipped, 252 subtests**.
- 16 sandbox tests; bank (23) and pack (5) suites pass with isolation forced on.
- Rebuilt bundle: `CAUnpacker.exe --parse-worker` parsed a real invoice, exit 0,
  5.2s, one row, no Python installed.

## Phase 4 — API and customer data

- Commit `3c668a4`.
- Full suite: **1957 passed, 0 failed, 10 skipped, 255 subtests**.
- 7 local injection/IDOR/path tests; 15 API/database contracts.
- TypeScript syntax-checked with the TypeScript compiler (no Deno runtime).

## Phase 5 — encryption and data protection

- Targeted: 10 crypto/backup tests, 17 sandbox tests (including "no plaintext
  password in the worker request"), auth/preview suites.
- Real-document check (throwaway library, actual invoice PDF and GSTR JSON):
  encrypt/decrypt ok; rotation to k2 keeps pre-rotation archives readable;
  wrong-key decryption refused; passphrase recovery restored access; encrypted
  archive contained no `%PDF` or `GSTR` text; 4 files restored byte-identical.
- Temporary folders: no `caunpacker-parse-*` or `caunpacker_row_reread_*`
  directories left in `%TEMP%` after the suites.
- Full suite on the final tree: **1973 passed, 0 failed, 10 skipped,
  255 subtests** (11m04s). Nine reporting tests and the deterministic
  plaintext-password test are included and passed.

**Outstanding, not complete:** live document and catalogue encryption (E-01),
and optional encrypted export protection (E-07). The minimum one-time warning
for pack writes outside the library was added 15 December 2026.

### Phase 5 integration checkpoint

- Encrypted parsing (`vault_access`), optional import-time encryption, and the
  migration engine proof.
- Full suite on the integration tree: **1985 passed, 0 failed, 10 skipped,
  255 subtests**.
- Not covered by tests and not implemented: encrypted previews, encrypted pack
  snapshots, recovery-key UI, 400-document timing, fresh-profile recovery,
  packaged end-to-end workflow, and import-level failure/interruption tests.

### Import-level encryption checkpoint

- Three import tests pass: encrypted stored copy parses, failed encryption
  stores nothing and keeps the source, and no plaintext is left in the library.
- Full suite: **1988 passed, 0 failed, 10 skipped, 255 subtests**.

### Encrypted preview checkpoint

- Nine preview tests pass: encrypted PDF, image, spreadsheet and JSON, plaintext
  compatibility, wrong key, corrupted ciphertext, staging cleanup and an
  interrupted render.
- Full suite: **1997 passed, 0 failed, 10 skipped, 255 subtests**.

### Encrypted snapshot checkpoint

- Seven snapshot tests pass: content and manifest encrypted, round trip,
  rotation, wrong key, corrupted snapshot, legacy warning, staging cleanup.
- The updated pipeline recovery test proves the earlier pack by restoring it.
- Full suite: **2004 passed, 0 failed, 10 skipped, 255 subtests**.

### Recovery-key screen checkpoint

- 20 new tests: 10 engine (`test_recovery_key.py`), 9 desktop bridge
  (`test_recovery_api.py`) and 1 UI script (`recovery.test.js`). They cover
  export, verification, restore, rotation merge, different-library refusal,
  wrong passphrase, damaged and oversized files, cancellation, provenance and
  key identifiers only.
- Full suite: **2023 passed, 0 failed, 10 skipped, 255 subtests**, run as the
  desktop suite plus three engine chunks on the final tree; all 23 UI node
  test files pass.
- The screen was previewed in Edge at desktop size in dark and light themes.
  Ben still needs to click through it on a Windows PC; a real second Windows
  profile recovery run is also outstanding.

## 15 December 2026 — release and encryption sprint

- CI `build-installer` run `49596970800` on `a58390d`: full Python and UI
  suites passed, the unsigned installer built, and the clean Windows runner
  smoke passed silent install, integrity manifest check, packaged parser
  worker execution and silent uninstall.
- E-07 minimum export notice: the first pack write outside the library now
  stops before writing, explains that Excel packs are unencrypted and carry
  client identity, and asks once per profile with sharing guidance. Covered by
  `test_export_warning.py`, `test_export_warning_api.py` and
  `export-warning.test.js`; the desktop suite passed 222 tests and 5 subtests.
  Existing workbook contents and formats are unchanged.
- Encrypted library end to end: `test_encrypted_end_to_end.py` imports a
  synthetic invoice and matching GSTR-2B with encryption on, builds the pack,
  runs reconciliation to the expected matched result with source references
  and a real image crop, and confirms stored ciphertext is unchanged with no
  temporary plaintext left. The proof exposed and fixed encrypted files being
  classified and image-reviewed as ciphertext, plus reconciliation source
  crops opening ciphertext directly. Targeted encryption/preview/snapshot/pack
  checks (25) and vault migration/reconciliation decision checks (12) passed.
- Pre-flight evidence links: every linked finding sample, including row-level
  warnings and bank findings, now carries the catalog file ID, recorded intake
  digest and exact parser row, with two-way links to the workbook's Evidence
  Sources tab. `test_preflight.py` passed 28 tests; related register, Needs
  Review, pack ID and GST evidence suites passed 16 tests.
- Document review prototype: independent review recorded at
  `docs/prototypes/document-review-studio/REVIEW.md` recommends holding for
  Ben's visual check before expanding; the production workflow and backend
  were not changed.
