# Release acceptance checklist — CA Unpacker

Use one copy of this checklist per release candidate. A release candidate is
**not approved** until every required row is `Pass` on the exact signed bytes
and the signed-off evidence is attached. Default decision: **Hold**.

The internal security audit is tracked in
`docs/FINAL-SECURITY-AUDIT-2026-12-15.md`. Internal automated checks and an
unsigned candidate cannot substitute for any external row below.

## Candidate identity

| Field | Record |
|---|---|
| App version and full Git commit | |
| Build environment (Python, PyInstaller, Inno Setup) and reproducibility inputs | |
| Signed installer size (bytes) and SHA-256 | |
| Expected Authenticode publisher certificate SHA-256 thumbprint | |
| Observed Authenticode status and signer thumbprint (installer, desktop exe, updater) | |
| Integrity manifest key id and pinned Ed25519 public key | |
| Clean Windows build, architecture, VM snapshot, tester and UTC time | |
| Previously installed signed release version and staging project | |

Artifact rule: a source change, rebuild or re-sign invalidates all rows and
requires a new copy of this checklist.

## 1. Internal preconditions (developer evidence; not a release gate by itself)

| Check | Expected evidence | Status |
|---|---|---|
| Security source audit | Final audit report lists every finding and disposition; no open internally actionable defect | `Pass` — 15 Dec 2026 |
| Full Python test suite | `0` failed on the exact source commit; result recorded | `Pass` — 2103 passed, 10 skipped, 259 subtests on `fc92a9b`; see audit report |
| Desktop UI tests | All 31 Node test files pass | `Pass` |
| Dependency scans | `pip-audit` clean for runtime and build requirements; web audit clean | `Pass` — record date and output |
| Secret scan | No service-role key, private key, certificate or token secret in committed tree | `Pass` — JWT claim is `anon` |
| Installer manifest and build receipt | Mandatory-file check passes; receipt recipe hashes match repository | `Pass` for unsigned candidate only |
| Unsigned packaged smoke test | Disposable install/launch/parser-worker/encryption/backup/recovery/restore/uninstall pass | `Pass` for unsigned candidate only |

## 2. Signing and trust setup (Ben / release owner)

| Check | Expected evidence | Status |
|---|---|---|
| Publisher certificate provisioned | Legal entity chosen; certificate issued; private key held on approved token/HSM/signing service | `Pending Ben` |
| Publisher thumbprint pinned | SHA-256 DER fingerprint and exact subject pinned in reviewed source; fixture test added | `Pending Ben` |
| Ed25519 manifest key provisioned | Offline seed generated and held with recovery holder; key id and 64-hex public key sent to developer | `Pending Ben` |
| Manifest trust anchor pinned | Key id/public key pinned in reviewed source with fixture test; private seed never enters repo/bundle/logs | `Pending Ben` |
| Signed release built | Installer, desktop executable and updater helper timestamp-signed from final reviewed commit | `Pending Ben` |
| Independent verification | Authenticode status `Valid`; thumbprint matches pinned value; manifest signature validates on a second machine | `Pending Ben` |

## 3. Clean Windows VM acceptance (Ben / tester)

| Check | Expected evidence | Status |
|---|---|---|
| Clean install and first launch | Silent and interactive install exit `0`; app opens without crash; version and signer match record | `Pending Ben` |
| Sign-in and profile setup | Staging account sign-in works; session persists only with Windows DPAPI; sign-out clears held data | `Pending Ben` |
| Synthetic import and export | Synthetic bank/GST documents import; encrypted import and encrypted catalogue enable only through approved rollout; packs reconcile and match known answers | `Pending Ben` |
| Plaintext export notice | One-time warning appears on first pack/report written outside library; acknowledgement suppresses it for that profile | `Pending Ben` |
| Normal launch and app integrity | Installed executable launches; manifest verifies; no crash diagnostics written | `Pending Ben` |
| Tamper refusal | Modified/missing mandatory program file is refused before document work; forced check refuses update install | `Pending Ben` |
| Wrong-publisher / unsigned update refusal | Tampered, unsigned or wrong-publisher installer is rejected by update path; existing data remains usable | `Pending Ben` |
| Upgrade over previous signed release | Existing fixtures, retained originals and exports open; app stops offering same version; sign-in survives as designed | `Pending Ben` |
| Withdrawal and rollback | Staging offer is withdrawn; installed copy is not downgraded; signed higher-version recovery path works from separate snapshot | `Pending Ben` |
| OCR/bundled binary check | PDF/image parse and OCR run in packaged worker; no unexpected network connection from document processing | `Pending Ben` |

## 4. Recovery and Windows account boundary (Ben)

| Check | Expected evidence | Status |
|---|---|---|
| Recovery key screen visual review | Settings → Recovery key renders correctly; passphrases masked/cleared; export, check and restore warnings visible | `Pending Ben` |
| Real second Windows account recovery | On a genuinely separate Windows account: copied key file cannot open library; wrong passphrase changes nothing; recovery file restores encrypted document, snapshot and backup | `Pending Ben` |
| Shared-profile limitation acknowledged | Operator guidance states two Windows accounts sharing one Windows profile are not a filesystem tenant boundary; no real client data used that way | `Pending Ben` |
| Real-library migration approval | Written approval before enabling encryption flags or migrating any real customer library; disposable migration proof attached | `Pending Ben` |

## 5. Hosted staging and cloud controls (Ben / staging environment)

| Check | Expected evidence | Status |
|---|---|---|
| Staging project isolated | Updates/migrations/functions deployed only to isolated staging project; production untouched | `Pending Ben` |
| Secrets in secret store | `SUPPORT_*` / `RESEND_*` / service-role values configured in approved store, never in repo or chat | `Pending Ben` |
| Two-account cross-tenant isolation | Two disposable accounts/firms cannot read each other's records or tickets via API or RLS | `Pending Ben` |
| Password reset and email verification | Reset flow, verification redirects and token lifetimes work on staging | `Pending Ben` |
| Admin MFA and allowlist | Admin MFA, verified-email and allowlist settings confirmed in hosted dashboard | `Pending Ben` |
| Browser handoff PKCE/state | Hosted sign-in page uses state-bound authorization-code + PKCE change before claiming that control as complete | `Pending Ben` |

## 6. Final decision

| Field | Value |
|---|---|
| Reviewer and date (UTC) | |
| Release candidate SHA-256 | |
| Required rows failed or missing | |
| Attached evidence package location | |
| Decision | **Hold** / Approve this exact signed artifact |

A completed checklist without the exact signed artifact, independent signer
verification, clean-VM results, second-account recovery, hosted staging results
and Ben's visual confirmation is not release approval.
