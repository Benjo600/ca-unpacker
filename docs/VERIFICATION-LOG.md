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

## Phase 5 completion — catalogue encryption and export notice

- Commit `30322db` (catalogue) and `8d7bf74` (export notice), integrated with
  concurrent roadmap commits in `b761c01`.
- Targeted: **90 passed** across export notice, catalogue encryption, import
  encryption, encrypted previews, fresh-profile recovery, recovery key/bridge,
  packaged verification, release security contracts, recon export/workflows and
  scheduled reporting. All 31 UI node test files passed.
- Export notice tests: 6 engine (one through the real pack pipeline), 3 bridge,
  1 UI script. Catalogue readiness tests: 4 engine (encrypted SQLCipher
  create/read/reconcile/export, backup/restore + recovery key, unreadable-key
  refusal, plaintext migration + rotation + encrypted schema backup + cleanup).
- Packaging exposed and this work fixed an import-encryption defect:
  classification had run on the already-encrypted library copy, so PDF/XML types
  became unknown when encryption was enabled. `dump.py` now classifies a
  short-lived decrypted copy in private staging; `test_import_encryption.py`
  asserts the detected kind/outcome and purchase output.
- Full suite on the security tree before the concurrent remote merge: **2077
  passed, 0 failed, 10 skipped, 259 subtests** (12m49s).
- `pip-audit -r requirements.txt --strict`: **no known vulnerabilities found**.
- Dependency note: `pip check` reports pre-existing pillow `13.0.0` version
  conflicts from docling packages in the dev environment; no security advisory
  was reported by pip-audit.

## Packaged Windows installer verification — 15 December 2026

- Unsigned candidate `0.11.0`: installer `372,917,753` bytes, SHA-256
  `d1bcf06d8daae3f3c324b5fc71d702be6f1c50d7e64d82f834f493b1c4d17bbd`;
  `CAUnpacker.exe` SHA-256
  `34558efaa6c908a6fdcca6ee045f8876888d2cbcc2759f698aa8351e1b02a291`.
- `scripts/verify_packaged_app.py --installer ...`: install exit 0; 8,943
  installed files checked as `manifest_ok_unsigned`; packaged `--parse-worker`
  parsed encrypted documents; encrypted catalogue, pack, reconciliation,
  preview, encrypted snapshot, backup/restore and recovery-key restore all
  passed; uninstall exit 0 and test copy removed.
- Not claimed: signed release approval, Authenticode/wrong-publisher checks,
  clean-VM upgrade/rollback, Python 3.13 candidate, or final-commit package
  (candidate predates merge `b761c01`). See
  `docs/PACKAGED-VERIFICATION-EVIDENCE.md`.

## Phase 6 final security verification checkpoint

- Final full Python suite on the merged security tree (`b761c01`): **2088
  passed, 0 failed, 10 skipped, 259 subtests passed** (15m22s). The earlier
  security-tree run before merging concurrent roadmap commits `b41a6c1` was
  **2077 passed, 0 failed, 10 skipped, 259 subtests**.
- All 31 desktop UI Node test files passed, including the new export-notice
  test; packaged installer candidate verification passed (install, manifest,
  8,943 files, packaged parser worker, encrypted import+catalogue, pack,
  reconciliation, preview, encrypted snapshot, backup, recovery-key restore,
  backup restore, uninstall). Targeted merged-tree tests: **52 passed**; final
  scheduled-report test rerun after a duplicate-label display fix: **11 passed**.
- `pip-audit -r requirements.txt --strict`: no known vulnerabilities found.
- Human, signing, clean-VM and hosted-staging gates remain outstanding exactly
  as listed in `docs/TASK-QUEUE.json` and
  `docs/SECURITY-PROGRAMME-COMPLETION-2026-12-15.md`.
- Reporting mechanism verified live: the 10:45 IST scheduled report generated
  and delivered with a SHA-256 record in `DELIVERY-LOG.jsonl`; remaining slots
  are active with verified next-run times.

## Resumed session — final public-HEAD verification (15 December 2026)

- Inspected the repository/tracker: local `darshan-branch` was fast-forwarded
  from `abaecb2` to `4eb982c` (remote reproducibility commit), preserving all
  unrelated/colleague files; no work was overwritten and `main` was untouched.
- Targeted security/packaging/integrity tests on `4eb982c`: **145 passed**;
  updater/release-readiness tests: **37 passed, 1 skipped**; all 31 desktop UI
  Node test files passed; `pip-audit -r requirements.txt --strict`: **no known
  vulnerabilities found**; secret-shape scan matched none and the shipped JWT
  claim is `anon`.
- Fresh unsigned candidate rebuilt from `4eb982c` with Python 3.13.17,
  PyInstaller 6.22.3, Inno Setup 6.7.4 and deterministic build inputs:
  installer `192,681,834` bytes, SHA-256
  `00e3f3f29b3d6a98af44c6e0939326af08acd21b1af215f693d1efc2fb9f2154`;
  build-receipt recipe hashes match the repository. Disposable install exit 0;
  2,830 manifest files checked as `manifest_ok_unsigned`; packaged
  parser-worker parsed 13 rows; encrypted import/catalogue, pack,
  reconciliation, preview, encrypted snapshot, 37-file backup/restore,
  rotated-key recovery and uninstall all passed (total 145.5 s).
- Release-gate state verified directly: `Get-AuthenticodeSignature` reports
  `NotSigned` for installer, desktop executable and updater helper;
  `TRUSTED_PUBLISHER_CERTIFICATES` and `TRUSTED_MANIFEST_KEYS` are empty;
  manifest `key_id=unprovisioned`. Exact Ben dependency list is in
  `docs/BEN-RELEASE-GATES-ACTION-LIST.md`.
- Full Python suite on final public HEAD `4eb982c`: **2091 passed, 0 failed,
  10 skipped, 259 subtests passed** (13m56s).
- Side-by-side disposition of all S-01..S-09 and E-01..E-10 findings is in
  `docs/SECURITY-PROGRAMME-COMPLETION-2026-12-15.md`; remaining gates are
  external (Ben identities/visual/second-account/clean-VM/staging), not missing
  automated code.

## Final hardening and acceptance pass — commit `6fdf42a` (15 December 2026)

- Fixed remaining internally actionable findings:
  - **S-01 integrity limitation:** runtime re-check once per session before the
    first integrity-gated document/pack action, and a forced re-check before
    every update install; tampering after clean startup blocks document work or
    update launch.
  - **E-04:** secret/session persistence off Windows now refuses instead of
    using the salt-beside-ciphertext fallback; legacy ciphertext can still be
    read.
  - **E-05:** library wipe overwrites ordinary regular files with zeroes and
    fsync before deletion; linked/unreadable paths are skipped; SSD/COW limits
    remain documented.
  - **Recovery edge:** opening Recovery status on a copied encrypted library
    with a missing key file no longer creates a fresh unrelated keyring; it
    reports the missing keyring and routes to recovery-file restore.
  - **Logging privacy:** resume/startup failure warnings now record exception
    type only, never exception messages or customer paths.
- New/updated tests for these behaviours; targeted run on the changed files:
  **158 passed**; all 31 desktop UI Node test files passed; `pip-audit -r
  requirements.txt --strict`: **no known vulnerabilities found**; secret-shape
  scan matched none (JWT role `anon`).
- Full Python suite on final code commit `6fdf42a`: **2100 passed, 0 failed,
  10 skipped, 259 subtests passed** (13m52s).
- Fresh unsigned installer rebuilt from `6fdf42a`: `192,688,812` bytes, SHA-256
  `9b78e2140ebaeb8bb9fb556640445457a809674c8e3542ed537e21639adca19d`;
  build receipt recipe hashes matched; install exit 0, reinstall exit 0,
  packaged worker/encrypted workflow/backup/recovery/uninstall passed, and a
  normal installed launch stayed alive with a visible `CA Unpacker` window and
  no crash diagnostics. Authenticode remains `NotSigned`; trust maps empty;
  key id `unprovisioned`.
- Release classification: code complete and internally verified; **not**
  externally validated (no signed clean-VM/second-account/staging run) and
  **not approved for release** (Hold). Exact Ben dependencies remain in
  `docs/BEN-RELEASE-GATES-ACTION-LIST.md`.

## Final independent security audit — commit `fc92a9b` (15 December 2026)

- Fetched remote `darshan-branch` and started from verified checkpoint `151140b`
  with colleague/untracked files preserved; `main` untouched.
- Reviewed all recorded S-01..S-09 and E-01..E-10 findings and rechecked
  encryption, SQLCipher migration, recovery-key restore, key rotation,
  encrypted backup/restore, integrity verification, parser isolation, DPAPI
  login-secret storage, export notices and temporary-file handling.
- New internally actionable findings fixed in `fc92a9b`:
  - **A-01:** stale private-staging cleanup pattern omitted `parse` folders;
    expired dead-PID `parse` folders are now removed while active/foreign
    folders stay and links are not followed (`test_privacy_staging.py`).
  - **A-02:** backup restore now validates every path, size, hash and
    destination conflict before writing any file; a bad later entry leaves the
    destination untouched (`test_crypto_backup.py`).
  - **A-03:** recovery missing-keyring detection now also recognises encrypted
    snapshot-only libraries from `format.json` markers (`test_recovery_key.py`).
  - **A-04:** client/period deletion, individual file removal, stale output
    pruning and empty-pack cleanup now use best-effort zero-overwrite
    `secure_unlink`/`secure_delete_tree` helpers with symlink/reparse skipping
    (`test_wipe.py` and existing removal/client/period tests).
  - **A-05:** failed period-rebuild warning logs only the exception type, not
    exception text or customer paths.
- Full Python suite on `fc92a9b`: **2103 passed, 0 failed, 10 skipped, 259
  subtests passed** (11m44s).
- Targeted changed-area tests on `fc92a9b`: **92 passed, 1 skipped** (79.28s)
  across privacy staging, crypto backup, recovery key, wipe, file removal,
  stage 9/10 gate, pack integrity, parse sandbox, vault migration, catalogue
  encryption and fresh-profile recovery. All 31 UI Node test files passed.
- `pip-audit -r requirements.txt --strict` and
  `pip-audit -r requirements-build.txt --strict`: **no known vulnerabilities
  found**. Secret-shape scan matched none; committed tree has no service-role
  or private-key shape; shipped JWT role is `anon`.
- Unsigned candidate rebuilt from `fc92a9b` with Python 3.13.17, PyInstaller
  6.22.3, Inno Setup 6.7.4, `PYTHONHASHSEED=0`, `SOURCE_DATE_EPOCH=1797321105`:
  installer `192,722,772` bytes, SHA-256
  `81e45dd9f458048839765f31fbf18f59f686b2cf5486471d0fa20d8742123a1c`;
  `CAUnpacker.exe` `20,073,111` bytes, SHA-256
  `bab188f5bb15ae17234b165f8be0e48cdc715b5309e199e4fa356fde504044c6`.
  Build receipt recipe hashes all matched; manifest 2,830 files, key id
  `unprovisioned`; Authenticode `NotSigned` for installer, desktop exe and
  updater; both trust maps empty.
- Disposable install/verify/uninstall: harness exit `0` in 124.7s; install exit
  `0` (46.06s); packaged smoke exit `0` (28.72s) with 13 rows through packaged
  parser worker, encrypted import + SQLCipher catalogue, pack, reconciliation,
  preview, encrypted snapshot, 37-file backup/restore, rotated-key recovery,
  no staging leftovers; uninstall exit `0` and test copy removed. Separate
  normal-launch check: process stayed alive with visible window `CA Unpacker`,
  no diagnostics or native-crash log written, uninstall exit `0`.
- Final audit report: `docs/FINAL-SECURITY-AUDIT-2026-12-15.md`. Per-candidate
  release acceptance checklist: `docs/RELEASE-ACCEPTANCE-CHECKLIST.md`.
  Release classification unchanged: **code complete and internally verified;
  not externally validated; not approved for release (Hold)**. External gates
  remain signing identities, signed clean-VM upgrade/rollback, Ben visual
  review, real second Windows account recovery and hosted staging/PKCE.
