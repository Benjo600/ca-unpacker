# Final independent security audit — CA Unpacker

Date: 15 December 2026. Branch: `darshan-branch`. Starting checkpoint:
`151140b0b8b229c50c4fdb7975b95a7bbd4db86c`. Final audited code commit:
`fc92a9be972bf773fcaa96dd8389b8fe9ad078fc`. Release disposition: **Hold —
not approved for release**.

This is an independent internal review of the cybersecurity work already
committed on `darshan-branch`. It is not a third-party certification and does
not replace the external signing, clean-VM, second-Windows-account, visual or
hosted-staging gates. No real customer library, profile or production service
was touched. `main` was not modified.

## 1. Scope and starting state

- Fetched remote `darshan-branch` and confirmed local/remote match at `151140b`
  before starting; unrelated colleague files in the working tree were left
  untouched.
- Reviewed every recorded cybersecurity finding S-01..S-09 and E-01..E-10 plus
  the follow-up hardening recorded in
  `docs/SECURITY-PROGRAMME-COMPLETION-2026-12-15.md`,
  `docs/ENCRYPTION-DATA-PROTECTION-AUDIT.md`,
  `docs/INTEGRITY-PROTECTION-DESIGN.md`,
  `docs/INTEGRITY-VERIFICATION-EVIDENCE.md`, `docs/PARSER-ISOLATION-REVIEW.md`
  and `docs/AUTH-THREAT-MODEL.md`.
- Rechecked source and tests for encryption, SQLCipher catalogue migration,
  recovery-key restore, key rotation, encrypted backup/restore, integrity
  verification, parser worker isolation, Windows DPAPI login-secret storage,
  export notice behaviour, logging/privacy and temporary-file handling.
- Re-ran dependency audits and secret-shape checks in this audit pass:
  `pip-audit -r requirements.txt --strict` and
  `pip-audit -r requirements-build.txt --strict` both reported no known
  vulnerabilities; the committed tree contained no service-role key, private
  key or provider secret shape; the shipped Supabase JWT claim is `anon`.

## 2. Recorded finding disposition

All S and E findings remain disposed as recorded in
`docs/SECURITY-PROGRAMME-COMPLETION-2026-12-15.md` §4. Summary:

| Finding group | State after this audit |
|---|---|
| S-01 application integrity | Implemented with startup check, processing refusal, runtime session re-check and forced pre-update re-check. External signing key/independent chain validation still pending. |
| S-02 signed release path | **Blocked on Ben**: Authenticode publisher trust list and Ed25519 manifest trust anchor are empty; artifact is `NotSigned` (`unprovisioned`). |
| S-03 supply-chain scanning | Implemented in CI; local audits clean; native bundled binaries remain outside advisory scanning scope. |
| S-04 browser sign-in handoff | **Blocked on hosted change**: state-bound authorization-code + PKCE on hosted auth page remains open. |
| S-05 parser isolation | Implemented for resilience (child process, caps, private staging, whitelisted environment, packaged worker); same-Windows-user boundary is documented. |
| S-06 shared Windows profile | Documented residual risk; not a filesystem tenant boundary. |
| S-07 hosted controls | **Blocked on staging**: source/RLS contracts tested locally; deployed cross-tenant isolation, admin MFA/settings and reset flow still need staging. |
| S-08 retention/deletion | Preview/crop age pruning, encrypted snapshot retention and wipe exist; complete per-class retention policy and exported-copy lifecycle remain product follow-up. |
| S-09 stale fixture | Closed. |
| E-01 encryption at rest | Opt-in readiness implemented and tested on disposable libraries; real-library migration/rollout still requires explicit approval. |
| E-02/E-03 temporary plaintext | Fixed: parser request and OCR intermediates use app-private staging with cleanup; passphrase/password leakage tests pass. |
| E-04 non-Windows secret fallback | Fixed: persistence refuses without Windows DPAPI; legacy ciphertext remains readable. |
| E-05 secure erase | Fixed as best effort; expanded in this audit (see §3). SSD/COW/snapshot limits documented. |
| E-06 encrypted backup/restore | Fixed module; restore validation hardened in this audit (see §3). |
| E-07 plaintext exports | One-time notice implemented; exports remain plaintext by design; visual confirmation pending. |
| E-08 in-memory file passwords | Fixed: logout clears held passwords; redaction tests pass. |
| E-09 preview/crop cache age | Fixed: startup pruning follows retention setting. |
| E-10 auth salt rotation | Documented residual process control; Windows DPAPI is token key. |
| Recovery missing-keyring edge | Fixed; snapshot-only detection extended in this audit (see §3). |

## 3. New findings found and fixed in this audit pass

Every new finding below was fixed in source, covered by a regression test, and
covered by the full-suite run recorded in §4.

| ID | Finding | Fix | Regression evidence |
|---|---|---|---|
| A-01 | Stale cleanup matched abandoned `archive`, `raster` and `workbook` private staging folders but omitted `parse`, so an abandoned parser request folder could survive a crash past the stale window (even though the password inside is DPAPI-sealed). | Added `parse` to the managed staging directory pattern in `apps/engine/private_staging.py`; only old folders whose owning PID is dead are removed and links are not followed. | `apps/engine/tests/test_privacy_staging.py` covers expired/active `parse` folders. |
| A-02 | Encrypted backup restore validated and wrote entries in one pass, so a corrupt/tampered or unsafe later manifest entry could leave earlier files written before refusal. | `restore_backup` now validates every path, size, hash and destination-conflict check before writing any file; missing archive members raise a clear `BackupError`. | `apps/engine/tests/test_crypto_backup.py` proves a bad second entry leaves the destination untouched. |
| A-03 | Recovery status detected an encrypted library with a missing key file using encrypted catalogue/documents, but a library containing only encrypted snapshots could still create a fresh unrelated keyring. | `_library_has_encrypted_data` now also inspects snapshot `format.json` markers for `vault-v1`; status refuses to create a new keyring and routes to recovery-file restore. | `apps/engine/tests/test_recovery_key.py` covers snapshot-only encrypted library with missing key file. |
| A-04 | Client/period deletion, individual file removal, stale pack-output pruning and empty pack cleanup used plain `unlink`/`rmtree` without the zero-overwrite step applied to the full library wipe. | Added best-effort `secure_unlink`/`secure_delete_tree` helpers in `apps/engine/library.py` (skip symlinks/reparse points, zero-write regular files + fsync, tolerate failures) and used them in `clients.py`, `periods.py` and `removal.py`. SSD/COW limits remain documented. | `apps/engine/tests/test_wipe.py` proves regular files are zero-overwritten before tree deletion; removal/client/period tests pass in the full suite. |
| A-05 | Failed period rebuild after a file-removal failure logged the exception message, which could contain customer file paths or values. | Warning now logs only the exception type name. | Existing removal tests plus privacy/logging tests pass in the full suite. |

No other internally actionable vulnerability was found in the reviewed scope.
Remaining risks are the explicit external/product gates in §5, not missing
internal code controls.

## 4. Verification evidence on the final audited code

- **Full Python suite on `fc92a9b`:** **2103 passed, 0 failed, 10 skipped,
  259 subtests passed** (704.22 s / 11m44s).
- **Targeted changed-area tests on `fc92a9b`:** **92 passed, 1 skipped**
  (79.28 s) across privacy staging, crypto backup, recovery key, wipe, file
  removal, stage 9/10 gate, pack integrity, parse sandbox, vault migration,
  catalogue encryption and fresh-profile recovery.
- **Desktop UI:** all 31 Node test files passed.
- **Dependency/secret scans:** runtime and build requirement audits clean;
  secret-shape scan none; anon JWT role confirmed.
- **Unsigned packaged candidate from `fc92a9b`:**
  - Build: Python `3.13.17`, PyInstaller `6.22.3`, Inno Setup `6.7.4`,
    `PYTHONHASHSEED=0`, commit `SOURCE_DATE_EPOCH=1797321105`.
  - Installer: `192,722,772` bytes, SHA-256
    `81e45dd9f458048839765f31fbf18f59f686b2cf5486471d0fa20d8742123a1c`;
    bundled `CAUnpacker.exe` `20,073,111` bytes, SHA-256
    `bab188f5bb15ae17234b165f8be0e48cdc715b5309e199e4fa356fde504044c6`.
  - Manifest: 2,830 mandatory files, unsigned/unprovisioned
    (`manifest_ok_unsigned`, key id `unprovisioned`); build receipt recipe
    hashes match repository; Inno compiler fingerprint `f02fa0e5…` matches.
  - Packaged verification harness: exit `0` in 124.7 s; install exit `0`
    (46.06 s); manifest 2,830 files checked; packaged frozen parser worker
    parsed 13 rows; encrypted import and SQLCipher catalogue; pack outputs;
    reconciliation; preview; encrypted snapshot; 37-file backup/restore;
    rotated-key recovery and re-parse; no staging leftovers; uninstall exit `0`
    and test copy removed.
  - Authenticode: `NotSigned` for installer, desktop executable and updater;
    `TRUSTED_PUBLISHER_CERTIFICATES` and `TRUSTED_MANIFEST_KEYS` empty.
  - Normal installed launch: install exit `0`; process stayed alive with visible
    window titled `CA Unpacker`; no diagnostics or native-crash log was written
    in the disposable profile; uninstall exit `0` and installed copy removed.
  - This candidate is **unsigned** and must not be distributed.

## 5. External release gates (not bypassed)

These remain genuine blockers to release approval and are the responsibility of
Ben/external environments:

1. **Publisher certificate and Ed25519 integrity signing key** — not
   provisioned; trust lists empty; signed artifact, wrong-publisher refusal and
   independent signing-chain validation not possible yet.
2. **Signed clean-Windows-VM acceptance** — install, launch, synthetic
   import/export, upgrade over a previous signed release, withdrawal and
   rollback on the exact signed bytes.
3. **Ben's visual approval** — Recovery key screen and one-time plaintext export
   notice in the Windows app.
4. **Genuine second Windows account recovery** — copied library plus recovery
   file on a separate account (automated disposable profile-copy test already
   passes).
5. **Hosted Supabase staging** — deploy functions/migrations, two-account
   cross-tenant isolation, admin MFA, password-reset and state-bound
   authorization-code + PKCE browser handoff.
6. **Production rollout decision** — enabling encrypted imports/catalogue for
   existing libraries and migrating any real customer library require explicit
   approval.

## 6. Release classification and acceptance

- Code complete for cybersecurity scope: **Yes**.
- Internally verified on the final audited commit: **Yes**.
- Externally validated: **No**.
- Approved for release: **No — Hold**.

Exact inputs Ben must provide are in
`docs/BEN-RELEASE-GATES-ACTION-LIST.md`. The per-candidate acceptance record is
`docs/RELEASE-ACCEPTANCE-CHECKLIST.md`; the existing Windows VM row detail is in
`docs/WINDOWS-CANDIDATE-ACCEPTANCE.md`.
