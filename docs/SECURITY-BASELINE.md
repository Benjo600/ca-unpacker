# ANTARDOC security baseline — 14 December 2026

Repository `Benjo600/ca-unpacker`, branch `darshan-branch`, HEAD
`34aedc1` (identical to `origin/main`). This document records what was
*inspected and verified in source* on this tree. It is a defensive source
review with targeted checks — not a penetration test, not a claim of complete
security, and not an audit of hosted resources (which cannot be assessed from
the repository).

Scope boundary: this baseline covers ANTARDOC only. Tandem
(`tandem-private-tracker.netlify.app`) is a separate private progress tracker
and is deliberately excluded from every security item here.

**Update, same day — first remediation phase:** S-01 is now implemented in code
(`apps/engine/integrity.py`, background gate, build step, installer ordering) and
awaits only a provisioned signing key; S-03 is implemented as CI scanning with a
local audit result; S-09 turned out to be a stale generated sample folder, not
stale tests, and is closed. See "Remediation record" at the end.

## 1. Existing security controls (verified present)

| # | Control | Evidence |
|---|---|---|
| 1 | File types are sniffed by magic bytes, not trusted extension | `apps/engine/classifier.py:34`, `apps/desktop/app.py:2539-2551` |
| 2 | Archive expansion is bounded and name-sanitised; each run gets a fresh temp folder | `apps/engine/archives.py:36-43`, `:148`, `:174-191` |
| 3 | XML entity expansion rejected (Tally/GSTR paths), bounded reads | `defusedxml==0.7.1` pinned; `docs/WINDOWS-SECURITY-HARDENING.md` |
| 4 | Spreadsheet formula injection escaped on export | `apps/engine/pack/style.py:95-142` |
| 5 | Sessions and refresh tokens encrypted at rest, DPAPI current-user scope on Windows | `apps/engine/auth.py:128-166` |
| 6 | Update install requires matching size + SHA-256 **and** a pinned Authenticode publisher; fails closed while trust list is empty | `apps/desktop/updater.py:36`, `:74-126` |
| 7 | Edge functions require an authenticated user; admin routes require a verified email, an `admin_account_grants` row and `aal2` MFA | `supabase/functions/_shared/auth.ts:21-45` |
| 8 | Row-level security enabled on all account/service tables | 8 migrations incl. `20260903100000_auth_schema.sql`, `20261207130000_support_tickets.sql` |
| 9 | Per-user rate limits and message-size caps on support endpoints | `support-bot/index.ts:150`, `_shared/tickets.ts:34,104-105` |
| 10 | Log redaction of known PDF passwords and new diagnostics | `apps/engine/dump.py:477-487`, `apps/engine/outcomes.py:226` |
| 11 | Single-writer library lock; account-scoped local vaults | `settings.py` lock; `fix/account-vault-isolation` |
| 12 | Python dependencies pinned to exact versions; `pip check` clean | `requirements.txt` (16 pins), `pip check` = no broken requirements |
| 13 | Generated packs carry traceable IDs and evidence links | `docs/PACK-INTEGRITY.md`, branches `fix/pack-integrity` |

## 2. Findings, severity and remediation

Severity uses impact × likelihood for the shipped Windows desktop app handling
CA-firm client documents. No production resource was touched to reach these
conclusions.

| ID | Finding | Severity | Evidence | Business impact | Remediation | Required tests | Residual risk |
|---|---|---|---|---|---|---|---|
| S-01 | **No application file-integrity verification.** Nothing hashed or attested the installed program files at build, install or startup. A replaced or missing bundled module was not detected. | High | Originally: `app.py:2562-2563`, `protocol.py:33`, `auth_config.py:26-27` — no manifest, signature or inventory anywhere | A tampered install (patched parser, swapped DLL, planted module) processes client documents in a trusted-looking app | **Implemented** (see section 5): signed manifest, background verification, build step, installer ordering, recovery | Missing/modified/replaced file, bad signature, tampered manifest, version change, upgrade, rollback, timeout | Local administrator can patch the verifier; tamper-evident, not tamper-proof |
| S-02 | **No signed release path is provisioned.** Publisher trust list is empty and release metadata is unsigned, so automatic installation is refused by design. | High (release-blocking) | `apps/desktop/updater.py:36`; `docs/WINDOWS-SECURITY-HARDENING.md:53-62` | Firms cannot receive verified updates; the gate cannot be exercised | Provision publisher certificate, pin its SHA-256 fingerprint, sign and timestamp binaries and metadata | Signed install/upgrade on Windows 10/11; unsigned installer refused | Trust anchors are code constants — rotation needs a new release |
| S-03 | **No dependency or supply-chain scanning in CI.** Only `build-installer.yml` existed; no Dependabot config, CodeQL, `pip-audit` or `npm audit`. | Medium | `.github/workflows/` (1 file), no `.github/dependabot.yml`, `pip_audit` absent | A known-vulnerable dependency can ship unnoticed | **Implemented**: `.github/workflows/security.yml`, `.github/dependabot.yml`, wiring tests | CI fails on a known-vulnerable dependency or committed secret shape | Scan covers Python/npm only, not bundled native OCR/PDF binaries |
| S-04 | **Browser handoff still carries a token in a deep link.** Route validation and DPAPI protect it, but the callback is not bound to a desktop-initiated request. | Medium | `docs/WINDOWS-SECURITY-HARDENING.md:68-72`; `app.py:1340-1366` | A crafted deep link could deliver an attacker-controlled session | Move to state-bound authorization-code + PKCE (`docs/BROWSER-AUTH-REVIEW.md`) | Replayed/forged state rejected; legitimate sign-in succeeds | Requires hosted auth changes; needs Ben for staging |
| S-05 | **Parsers run in-process.** Deadline and memory isolation for hostile documents is still pending. | Medium | `docs/audit-remediation-status.md:50-52`; `docs/PARSER-ISOLATION-REVIEW.md` | A malicious document can stall or exhaust the desktop app | Bounded worker process with hard deadline and memory cap | Malformed/oversized PDF, CSV, XLSX, XML under budget; app stays responsive | Kernel-level resource limits are best-effort on Windows |
| S-06 | **Shared Windows profile isolation incomplete.** Two Windows accounts on one profile both reach the same local vault. | Medium | `docs/audit-remediation-status.md:36-39` | One colleague could read another's retained client documents on a shared machine | Auth-scoped vault migration, non-destructive and validated | Cross-account read attempt blocked after migration | Legacy unencrypted copies remain until migrated |
| S-07 | **Hosted controls unverified.** Tenant isolation, RLS enforcement, deployed function set and mail secrets cannot be confirmed from the repo; support-ticket migration and three functions are still undeployed. | Medium | `docs/SUPPORT-TICKETS.md`; `FINAL_SESSION_HANDOVER_2026-12-13.md:103-109` | A policy gap could exist in production while source looks correct | Staging deploy and disposable-account cross-tenant test — **requires Ben** | Cross-customer access attempt fails with two accounts | Production settings are outside this repository's control |
| S-08 | **Retention and deletion undefined for caches, snapshots and diagnostics.** | Low–Medium | `docs/audit-remediation-status.md:44-45` | Client data can outlive its purpose on disk | Define and test retention per data class | Deletion leaves no recoverable copy; exports unaffected | Filesystem/journal remnants possible |
| S-09 | **Ten suites failed on a stale generated sample folder** (`29AABCR9603R1ZM` client vs `29ABCDE1234F1Z5` on-disk GSTR-2B). The generator already wrote the client GSTIN; the folder on disk was built in October by an older generator. | Low (correctness) | `build_test_dump.py:42` vs `test-dump/04-gst-json/GSTR-2B_July.json` (dated 20 Oct) | A red suite hides new regressions | **Closed:** regenerated `test-dump`; affected modules 27 passed; no test or validator edited | Full suite green | None known |

## 3. What this review did **not** determine

- Whether hosted Supabase policies match the migrations (requires staging).
- Whether signed installers behave correctly on a clean Windows machine
  (a clean *bundle* check was performed; a signed Inno installer run was not).
- Whether bundled native binaries (Tesseract/OCR, PDF engines) are unmodified
  beyond their presence in the manifest.
- Accuracy of any claim that the product is "secure" — it is not established
  and must not be stated to customers.

## 4. Proposed order of work

1. **S-02** — provision the signing identity so the integrity chain can be
   exercised end to end (`docs/SIGNING-KEY-REQUIREMENTS.md`).
2. **S-04** — state-bound browser handoff (needs hosted auth).
3. **S-05, S-06** — parser isolation and vault migration.
4. **S-07, S-08** — staging verification and retention.

Each step carries its own tests, documented in the same commit as the change.

## 5. Remediation record — 14 December 2026, phase 1

**Status of S-01: implemented and internally verified, not production-ready.**
A release signing key is not provisioned and the signing chain has not been
independently validated. See `docs/INTEGRITY-VERIFICATION-EVIDENCE.md`.

| Item | Change | Evidence |
|---|---|---|
| S-01 | Signed manifest, background verification, processing gate, build step, installer ordering, recovery path | `apps/engine/integrity.py`, `apps/desktop/integrity_gate.py`, `scripts/build_manifest.py`, `build_installer.bat`, `installer/ca-unpacker.iss`; 52 integrity tests, 10 gate tests and 10 wiring contracts; clean-install run on an 8,923-file bundle |
| S-03 | Pull-request and weekly dependency audit, Dependabot for pip/npm/actions, secret-shape check | `.github/workflows/security.yml`, `.github/dependabot.yml` |
| S-09 | Regenerated the stale sample folder; **no validator or expectation weakened** | Five affected modules: 27 passed (was 10 failed) |

Verified audit results on this machine (14 December):

- `pip-audit -r requirements.txt` → **no known vulnerabilities**.
- `npm audit --omit=dev` in `apps/web` → **0 vulnerabilities** across 173
  dependencies (47 production).
- Committed tree contains no service-role key; the shipped key's JWT claim is
  `role: anon`, checked by test.

Still open and *not* claimed as fixed: S-02 (needs Ben's certificate), S-04
(needs hosted auth change; review written), S-05 (plan written), S-06, S-07,
S-08.

**Rollback of this phase:** the integrity gate has no environment bypass and can
only be neutralised by a new build. Development runs are unaffected, and an
unprovisioned signing key does not block anyone, so no customer can be locked
out by this change alone.

## 6. Remediation record — phase 2, authentication and authorisation

Audit and threat model: `docs/AUTH-THREAT-MODEL.md`.

| Change | Evidence |
|---|---|
| Redacted, hash-chained, rotating security event log (sign-in, failures, blocks, MFA changes, logout, expiry, reset requests) | `apps/engine/security_log.py`; 28 phase-2 tests, including chain-tamper proofs |
| Local per-account backoff after five definitive rejections, persisted across restarts | `auth.py`; a two-process test proves the wait survives a restart, and `login_throttle.json` is written beside the library |
| 24-hour plausibility cap on access-token expiry | `auth.py`; forged long-lived tokens force a refresh |
| 30-day absolute saved-session lifetime, with a no-lockout migration | `auth.py`; tests prove a valid legacy session survives with the same account and tokens |
| Authorisation wiring contracts for hosted functions and RLS | `apps/engine/tests/test_edge_authz_contracts.py` (10 checks) |

Not claimed fixed: A-05 (deep-link state binding, needs hosted change), A-11
(no MFA backup codes), A-12 (shared Windows profile vaults), A-13 (hosted
settings unverified). Tenant isolation remains argued from policies, not
observed against staging.

## 7. Remediation record — phase 4, API and customer data

Audit and evidence: `docs/API-DATA-SECURITY.md`.

| Change | Evidence |
|---|---|
| Request bodies capped at 64 KB while streaming, with a 413 response | `supabase/functions/_shared/validate.ts`; contract test refuses any function that reads a raw body |
| Admin release errors no longer echo database constraint text | `admin-save-release`; contract test refuses internal messages |
| Local period ids validated before reaching the database | `periods.get_period`; adversarial test |
| Local injection, IDOR and path-escape tests | `apps/engine/tests/test_api_data_security.py` (7 tests) |
| API and database authorisation contracts | `apps/engine/tests/test_api_contracts.py` (15 tests) |

Still unverified: hosted functions were not executed here (no Deno), cross-
tenant access has not been attempted against staging, quota endpoints rely on
platform rate limits, and CORS remains wildcard while authentication stays
bearer-token only.

