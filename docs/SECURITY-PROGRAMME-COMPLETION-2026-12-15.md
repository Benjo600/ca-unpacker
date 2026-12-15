# ANTARDOC cybersecurity programme — completion record

Date: 15 December 2026. Branch: `darshan-branch`. Scope: the cybersecurity
programme only; the separate 42-task roadmap workstream was not edited. Remote
roadmap commits `b41a6c1` were merged into the branch, not overwritten or
discarded.

This record is a verification summary, not a certification or a claim that the
product is "secure". Automated tests prove specified behaviour on disposable
data. Genuine Windows, installer-signing and hosted-staging gates are listed
separately and are not marked complete.

## Release classification (15 December 2026)

| Dimension | Status |
|---|---|
| Code complete for cybersecurity scope | **Yes** — all internally actionable findings are implemented with tests |
| Internally verified | **Yes** — final independent audit pass on `fc92a9b`: full suite 2103 passed, 0 failed, 10 skipped, 259 subtests; targeted changed-area 92 passed, 1 skipped; 31 UI test files; pip-audit clean; unsigned package install/reinstall/launch/encrypted workflow/uninstall verified on this Windows machine |
| Externally validated | **No** — no signed installer run on a clean VM, no genuine second Windows account run, no hosted staging verification |
| Approved for release | **No (Hold)** — signing identities and Ben's required approvals/gates remain outstanding; current artifact is unsigned and unprovisioned |

## 1. Programme areas and evidence

| # | Area | Status | Evidence |
|---|---|---|---|
| 1 | File integrity and tamper detection | Implemented; signing key not provisioned | `apps/engine/integrity.py`, `apps/desktop/integrity_gate.py`, `scripts/build_manifest.py`; 52 engine + 10 gate + wiring tests; `docs/INTEGRITY-VERIFICATION-EVIDENCE.md`. Current candidate manifest checked 2,830 files (`manifest_ok_unsigned`; earlier development-env candidate 8,943); independent signing validation and release key remain outstanding. |
| 2 | Authentication and session security | Implemented with stated open items | `apps/engine/auth.py`, `security_log.py`, `workspace_access.py`; DPAPI token storage, 30-day session cap, 24-hour expiry plausibility, persisted sign-in throttling, redacted hash-chained log; `docs/AUTH-THREAT-MODEL.md`. Hosted PKCE/state binding, admin MFA/staging settings and cross-tenant observation remain open human/staging gates. |
| 3 | Parser process isolation | Implemented for resilience, not a tenant boundary | `parse_worker.py`, `parse_sandbox.py`, `frozen_entry.py`; per-document child, time/memory/result caps, private staging, whitelisted environment, packaged re-exec `--parse-worker`. Verified inside the installed candidate; `docs/PARSER-ISOLATION-REVIEW.md`. Child still runs as the same Windows user. |
| 4 | API and database security | Implemented in source; hosted execution unverified | Capped 64 KB request bodies, fixed admin error text, local identifier validation, RLS/authz contracts; `docs/API-DATA-SECURITY.md`; 7 local adversarial + 15 contract/authorization tests. Hosted Supabase staging with two disposable accounts is still required. |
| 5 | Encryption and data protection | Implemented as opt-in readiness; real library not migrated | Encrypted documents, previews, snapshots, backups, key rotation and recovery-key flow; E-02/E-03/E-06/E-08/E-09 fixed; `docs/ENCRYPTION-DATA-PROTECTION-AUDIT.md`. New: SQLCipher catalogue runtime/migration (`catalogue.py`, `db.py`, `migrations.py`, `vault_migrate.py`) and import-classification fix; `test_catalogue_encryption.py` (4), `test_vault_migration.py` (10), `test_fresh_profile_recovery.py` (2). No real customer library migrated. |
| 6 | Recovery-key and fresh Windows profile recovery | Implemented; automated disposable copy passes; real second account/visual check outstanding | `recovery_key.py`, Settings screen (`recovery.js`), 10 engine + 9 bridge + 1 UI tests; automated fresh-profile copy proves unreadable DPAPI key refused/replaced by recovery file, rotated keys restored, document/snapshot/backup opened. Missing-keyring detection also covers encrypted-snapshot-only libraries. Ben's visual review and a real second Windows account remain human gates. |
| 7 | Packaged Windows installer and parser-worker verification | Unsigned candidate from final audited commit verified end to end; signed release gates open | `scripts/verify_packaged_app.py`, `packaged_smoke.py`, `docs/PACKAGED-VERIFICATION-EVIDENCE.md`. Current unsigned 0.11.0 candidate built from `fc92a9b` with Python 3.13.17/PyInstaller 6.22.3/Inno 6.7.4: 2,830 manifest files, install/reinstall, packaged worker parse, encrypted import+catalogue, pack, reconciliation, preview, encrypted snapshot, backup/restore, recovery, normal launch and uninstall passed. Authenticode/signing, wrong-publisher refusal, signed upgrade/rollback and clean-VM acceptance remain outstanding. |
| 8 | Export warnings and catalogue encryption readiness | Implemented; exports stay plaintext; visual notice check outstanding | `export_notice.py`, bridge methods, `apps/ui/export-notice.js`; one-time pending acknowledgement per profile on first external pack/report, no client data stored; 6 engine + 3 bridge + 1 UI script tests. Catalogue readiness above. Export password protection is not promised. |
| 9 | Final security verification | Automated verification recorded; human gates explicit | This file, `docs/FINAL-SECURITY-AUDIT-2026-12-15.md`, `docs/RELEASE-ACCEPTANCE-CHECKLIST.md`, `docs/VERIFICATION-LOG.md`, `docs/TASK-QUEUE.json`; full suite and packaged candidate results recorded there. Outstanding gates are deliberately not marked done. |

## 2. Verification performed

- Full Python suite on the merged security tree (`b761c01`): **2088 passed, 0
  failed, 10 skipped, 259 subtests passed** (15m22s); previous security-tree
  run before the concurrent roadmap merge was **2077 passed, 0 failed, 10
  skipped, 259 subtests**.
- Final hardening and acceptance pass on code commit `6fdf42a`: full Python
  suite **2100 passed, 0 failed, 10 skipped, 259 subtests passed** (13m52s);
  targeted changed-area tests **158 passed**; all 31 desktop UI Node test files
  passed; `pip-audit -r requirements.txt --strict` found no known
  vulnerabilities; secret-shape scan matched none; the committed tree contained
  no service-role or private-key secret shapes.
- Unsigned packaged installer candidate from `6fdf42a` (Python 3.13.17,
  PyInstaller 6.22.3, Inno Setup 6.7.4, deterministic inputs): installer
  `192,688,812` bytes, SHA-256
  `9b78e2140ebaeb8bb9fb556640445457a809674c8e3542ed537e21639adca19d`;
  build-receipt recipe hashes match; install and reinstall exit 0; 2,830
  manifest files checked; packaged parser-worker, encrypted import/catalogue,
  pack, reconciliation, preview, encrypted snapshot, 37-file backup/restore,
  recovery, normal launched window and uninstall all passed. Exact hashes and
  limits in `docs/PACKAGED-VERIFICATION-EVIDENCE.md`.
- Current release-gate state verified directly: Authenticode status is
  `NotSigned` for the installer, desktop executable and updater helper;
  `TRUSTED_PUBLISHER_CERTIFICATES` and `TRUSTED_MANIFEST_KEYS` are empty; the
  manifest key id is `unprovisioned`. See
  `docs/BEN-RELEASE-GATES-ACTION-LIST.md`.
- Error-handling, logging, permissions, temporary-file and customer-data review:
  customer intermediates stay in app-private staging or memory (`private_staging`
  purposes, private parser working directories with whitelisted environment);
  resume/startup failure logs now record exception type only, not exception
  text or customer paths; passphrase leakage tests pass; destructive library
  wipe attempts zero-overwrite of regular files before removal; no new
  network/exfiltration path was added and all packaged test profiles were
  disposable.
- **Final independent audit pass on code commit `fc92a9b` (15 December 2026):**
  full Python suite **2103 passed, 0 failed, 10 skipped, 259 subtests passed**
  (11m44s); targeted changed-area tests **92 passed, 1 skipped** (79.28s); all
  31 desktop UI Node test files passed; `pip-audit -r requirements.txt
  --strict` and `pip-audit -r requirements-build.txt --strict` both found no
  known vulnerabilities; secret-shape scan matched none (JWT role `anon`).
  New audit fixes: stale cleanup now covers abandoned `parse` staging folders;
  encrypted backup restore validates every entry before writing anything;
  recovery status detects missing keyring from encrypted-snapshot-only
  libraries; client/period/file/output deletions use best-effort zero-overwrite
  helpers; failed-removal logging records only exception type. Regression tests
  added/updated for these behaviours. Unsigned candidate rebuilt from `fc92a9b`:
  installer `192,722,772` bytes, SHA-256
  `81e45dd9f458048839765f31fbf18f59f686b2cf5486471d0fa20d8742123a1c`;
  build-receipt recipe hashes match; install, packaged smoke, normal launched
  window (visible `CA Unpacker`, no diagnostics log) and uninstall all passed.
- No real customer library, profile or production service was touched.

## 3. Outstanding genuine gates (not hidden)

1. **Signing identities** — release Ed25519 manifest key and Authenticode
   publisher certificate are not provisioned (Ben). A signed installer,
   wrong-publisher refusal test and independent signing-chain validation remain
   open; rebuild the candidate from the final merged commit.
2. **Clean Windows VM** — signed install, upgrade over a previous signed
   release, withdrawal/rollback and OCR/bundled-binary checks on the exact
   release artifact.
3. **Human UI checks** — Ben's visual confirmation of the Recovery key screen
   and the one-time export notice in the Windows app.
4. **Real second Windows account** — run recovery with a copied library and
   recovery file on a genuine second Windows account (the automated test uses a
   disposable copied profile with an unreadable key file).
5. **Hosted Supabase/staging** — deploy and test edge functions, RLS cross-tenant
   isolation with two disposable accounts, admin MFA/settings and the
   state-bound auth-code + PKCE browser handoff.
6. **Production rollout decision** — enabling encrypted imports/catalogue for
   existing libraries and migrating any real customer library require explicit
   approval; the migration command is tested only on disposable libraries.

Exact inputs and actions Ben must supply for every gate are listed in
`docs/BEN-RELEASE-GATES-ACTION-LIST.md`.

## 4. Findings disposition

| Finding | Final state | Evidence / remaining gate |
|---|---|---|
| S-01 file integrity | Implemented, tamper-evident | Signed-manifest gate, startup background check, processing refusal, plus runtime re-check once per session before first document/pack action and forced before every update install; awaits Ed25519 key provisioning and independent signing-chain validation. |
| S-02 signed release path | **Blocked on Ben** | Publisher trust list and manifest trust anchor empty; certificate/key purchase or provisioning, pinning, signing and clean-VM acceptance required. |
| S-03 supply-chain scanning | Implemented in CI | `security.yml` pip-audit/npm audit/secret-shape checks; local `pip-audit` clean; native OCR/PDF binaries still outside scan scope. |
| S-04 browser handoff | **Blocked on hosted change** | Route validation + DPAPI storage present; state-bound authorization-code + PKCE on hosted auth page remains open (Ben/staging). |
| S-05 parser isolation | Implemented for resilience | Child process, time/memory/result caps, private staging, whitelisted env, packaged worker verified; same-user filesystem boundary remains documented limit. |
| S-06 shared Windows profile | Documented residual risk | No filesystem tenant boundary between two Windows accounts sharing one profile; do not use that setup with real client data. |
| S-07 hosted controls | **Blocked on staging access** | Source contracts and RLS policies tested statically; deploy migrations/functions and run two-account cross-tenant isolation on staging (Ben). |
| S-08 retention/deletion | Partially addressed, policy follow-up | Preview/crop age pruning, encrypted snapshot retention and wipe exist; exported copies and complete per-class retention policy need product decision/validation. |
| S-09 stale fixture | Closed | Regenerated fixture; full suite green. |
| E-01 encryption at rest | Implemented as opt-in readiness; real library not migrated | Documents, previews, snapshots, backups, SQLCipher catalogue, migration/rotation/recovery tested on disposable data; real-library migration and rollout require explicit approval. |
| E-02 parser password in temp | Fixed | Private staging + DPAPI-sealed request; tests prove no plaintext password/crash leftovers. |
| E-03 OCR temp | Fixed | Private staging cleanup and tests. |
| E-04 non-Windows token fallback | Fixed | Persisting secrets now requires Windows DPAPI and refuses elsewhere; legacy ciphertext remains readable. |
| E-05 secure erase | Fixed (best effort) | Library wipe plus client/period/file/output deletions overwrite regular files with zeroes + fsync before deletion and skip links; SSD/COW/snapshot limits documented, rely on BitLocker/device disposal. |
| E-06 backup/restore | Fixed (module) | Encrypted verified backup/restore tests; restore validates every path/size/hash/conflict before writing any file; no UI button; fresh-profile restoration proven. |
| E-07 export protection | Warning implemented; exports remain plaintext | One-time acknowledgement per profile; password-protected exports not promised (product decision). |
| E-08 in-memory passwords | Fixed | Logout clears held passwords; redaction tests. |
| E-09 preview cache age | Fixed | Old previews/crops pruned at startup using retention setting. |
| E-10 auth salt rotation | Documented residual | On Windows DPAPI is the token key; salt rotation signs users out and remains a documented process control. |
| Recovery missing-keyring edge | Fixed | Opening Recovery status on an encrypted library with no key file refuses instead of creating an unrelated keyring; detection covers encrypted catalogue, documents and snapshot-only libraries; recovery file restore replaces it. |
| A-01 parse staging stale cleanup | Fixed | `parse` purpose added to managed stale-directory pattern; expired dead-PID parse folders removed, active/foreign folders kept, links not followed; `test_privacy_staging.py`. |
| A-02 restore partial-write | Fixed | Backup restore validates all entries before writing; a bad later entry leaves destination untouched; `test_crypto_backup.py`. |
| A-03 snapshot-only recovery detection | Fixed | Encrypted snapshot marker now treated as encrypted library data when keyring is missing; `test_recovery_key.py`. |
| A-04 deletion overwrite coverage | Fixed (best effort) | `secure_unlink`/`secure_delete_tree` used for client/period/file/output deletion; regular files zero-overwritten before removal; `test_wipe.py`. |
| A-05 removal failure log privacy | Fixed | Failed period rebuild warning logs only exception type, not exception text/paths. |

## 5. Rollback notes

- Integrity gate: no environment bypass; unsigned/unprovisioned builds still
  run and report unconfigured.
- Export notice: acknowledgement lives in `settings.json`; deleting it shows
  the notice again. No export contents changed.
- Catalogue encryption: plaintext libraries keep opening with no flag; opt-in
  `CA_UNPACKER_ENCRYPT_CATALOGUE=1` applies to new libraries; migration keeps
  `.premaintenance` until cleanup is explicitly approved. A build without
  SQLCipher refuses an encrypted catalogue rather than corrupting it.
