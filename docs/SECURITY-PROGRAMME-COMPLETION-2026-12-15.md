# ANTARDOC cybersecurity programme — completion record

Date: 15 December 2026. Branch: `darshan-branch`. Scope: the cybersecurity
programme only; the separate 42-task roadmap workstream was not edited. Remote
roadmap commits `b41a6c1` were merged into the branch, not overwritten or
discarded.

This record is a verification summary, not a certification or a claim that the
product is "secure". Automated tests prove specified behaviour on disposable
data. Genuine Windows, installer-signing and hosted-staging gates are listed
separately and are not marked complete.

## 1. Programme areas and evidence

| # | Area | Status | Evidence |
|---|---|---|---|
| 1 | File integrity and tamper detection | Implemented; signing key not provisioned | `apps/engine/integrity.py`, `apps/desktop/integrity_gate.py`, `scripts/build_manifest.py`; 52 engine + 10 gate + wiring tests; `docs/INTEGRITY-VERIFICATION-EVIDENCE.md`. Installed candidate manifest checked 8,943 files (`manifest_ok_unsigned`); independent signing validation and release key remain outstanding. |
| 2 | Authentication and session security | Implemented with stated open items | `apps/engine/auth.py`, `security_log.py`, `workspace_access.py`; DPAPI token storage, 30-day session cap, 24-hour expiry plausibility, persisted sign-in throttling, redacted hash-chained log; `docs/AUTH-THREAT-MODEL.md`. Hosted PKCE/state binding, admin MFA/staging settings and cross-tenant observation remain open human/staging gates. |
| 3 | Parser process isolation | Implemented for resilience, not a tenant boundary | `parse_worker.py`, `parse_sandbox.py`, `frozen_entry.py`; per-document child, time/memory/result caps, private staging, whitelisted environment, packaged re-exec `--parse-worker`. Verified inside the installed candidate; `docs/PARSER-ISOLATION-REVIEW.md`. Child still runs as the same Windows user. |
| 4 | API and database security | Implemented in source; hosted execution unverified | Capped 64 KB request bodies, fixed admin error text, local identifier validation, RLS/authz contracts; `docs/API-DATA-SECURITY.md`; 7 local adversarial + 15 contract/authorization tests. Hosted Supabase staging with two disposable accounts is still required. |
| 5 | Encryption and data protection | Implemented as opt-in readiness; real library not migrated | Encrypted documents, previews, snapshots, backups, key rotation and recovery-key flow; E-02/E-03/E-06/E-08/E-09 fixed; `docs/ENCRYPTION-DATA-PROTECTION-AUDIT.md`. New: SQLCipher catalogue runtime/migration (`catalogue.py`, `db.py`, `migrations.py`, `vault_migrate.py`) and import-classification fix; `test_catalogue_encryption.py` (4), `test_vault_migration.py` (10), `test_fresh_profile_recovery.py` (2). No real customer library migrated. |
| 6 | Recovery-key and fresh Windows profile recovery | Implemented; automated disposable copy passes; real second account/visual check outstanding | `recovery_key.py`, Settings screen (`recovery.js`), 10 engine + 9 bridge + 1 UI tests; automated fresh-profile copy proves unreadable DPAPI key refused/replaced by recovery file, rotated keys restored, document/snapshot/backup opened. Ben's visual review and a real second Windows account remain human gates. |
| 7 | Packaged Windows installer and parser-worker verification | Unsigned candidate verified end to end; signed release gates open | `scripts/verify_packaged_app.py`, `packaged_smoke.py`, `docs/PACKAGED-VERIFICATION-EVIDENCE.md`. Installed unsigned 0.11.0 candidate into a disposable folder: 8,943 manifest files, packaged worker parse, encrypted import+catalogue, pack, reconciliation, preview, encrypted snapshot, backup/restore and recovery passed; uninstall exit 0. Authored candidate predates merge `b761c01`; rebuild/sign on final commit required. |
| 8 | Export warnings and catalogue encryption readiness | Implemented; exports stay plaintext; visual notice check outstanding | `export_notice.py`, bridge methods, `apps/ui/export-notice.js`; one-time pending acknowledgement per profile on first external pack/report, no client data stored; 6 engine + 3 bridge + 1 UI script tests. Catalogue readiness above. Export password protection is not promised. |
| 9 | Final security verification | Automated verification recorded; human gates explicit | This file, `docs/VERIFICATION-LOG.md`, `docs/TASK-QUEUE.json`; full suite and packaged candidate results recorded there. Outstanding gates are deliberately not marked done. |

## 2. Verification performed

- Full Python suite on the merged security tree (`b761c01`): **2088 passed, 0
  failed, 10 skipped, 259 subtests passed** (15m22s); previous security-tree
  run before the concurrent roadmap merge was **2077 passed, 0 failed, 10
  skipped, 259 subtests**.
- All 31 desktop UI Node test files passed, including the new export-notice
  test.
- `pip-audit -r requirements.txt --strict`: no known vulnerabilities found.
  `pip check` notes pre-existing pillow/docling version conflicts in the dev
  environment (no security advisory reported).
- Unsigned packaged installer candidate installed, verified and uninstalled
  with exit 0; exact hashes and limits in `docs/PACKAGED-VERIFICATION-EVIDENCE.md`.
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

## 4. Rollback notes

- Integrity gate: no environment bypass; unsigned/unprovisioned builds still
  run and report unconfigured.
- Export notice: acknowledgement lives in `settings.json`; deleting it shows
  the notice again. No export contents changed.
- Catalogue encryption: plaintext libraries keep opening with no flag; opt-in
  `CA_UNPACKER_ENCRYPT_CATALOGUE=1` applies to new libraries; migration keeps
  `.premaintenance` until cleanup is explicitly approved. A build without
  SQLCipher refuses an encrypted catalogue rather than corrupting it.
