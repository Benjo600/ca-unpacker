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
and export warnings/protection (E-07).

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

### Fresh-profile recovery run checkpoint (automated, disposable copy)

- 2 new engine tests (`apps/engine/tests/test_fresh_profile_recovery.py`): a
  disposable encrypted library is copied into a fresh profile folder with an
  unreadable copied DPAPI key file (simulating the old Windows profile). A
  wrong passphrase is refused and changes neither the key file nor the
  library, and no staging folder is left behind. The correct recovery file
  restores both rotated keys (k1 and k2); the encrypted document decrypts and
  parses through the normal pipeline, the encrypted snapshot restores
  byte-identical, the encrypted backup verifies and restores, and a second
  launch reloads the sealed keyring. No real profile or customer library was
  used.
- Targeted recovery suites: **40 passed** (fresh-profile, recovery key, crypto
  backup, vault integration, snapshot encryption, bridge recovery API).
- Full suite on the final tree: **2057 passed, 0 failed, 10 skipped, 259
  subtests passed** (10m11s). All 30 UI node test files pass.
- Still outstanding: a real second Windows account recovery run and Ben's
  visual confirmation of the Recovery key screen.
