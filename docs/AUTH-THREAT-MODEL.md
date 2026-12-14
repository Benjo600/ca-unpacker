# Authentication and authorisation — audit and threat model

Phase 2 review, 14 December 2026. Branch `darshan-branch`, base commit
`8619b4e`. This is a defensive source review plus targeted local tests. It is
not a penetration test and does not certify the hosted service.

## 1. What exists today (inspected, not assumed)

| Area | Implementation | Where |
|---|---|---|
| Password sign-in | Direct TLS call to Supabase Auth (`grant_type=password`); the password is never stored locally | `apps/engine/auth.py` `sign_in_with_password` |
| Password storage | Server-side only (Supabase Auth). No hash, salt or password file exists in the desktop app or the repo | Repository search |
| Tokens at rest | Access and refresh tokens encrypted with Windows DPAPI (current user), legacy Fernet upgraded on read | `auth.py` `_encrypt_*`, `_decrypt_*` |
| "Keep me signed in" off | Session held in memory only; nothing written to disk | `auth.py` `login_via_tokens` |
| Session refresh | Single-flight refresh; a late response cannot resurrect a replaced login; 401/403 distinct from network errors | `auth.py` `refresh_session` |
| Logout | Clears local session always; best-effort server revocation with `scope=local` | `auth.py` `logout` |
| Two-factor | TOTP enrol, confirm, challenge, disable; password grant stops at AAL1 when a verified factor exists; pending session kept in memory only | `auth.py` `sign_in_with_password`, `verify_mfa_code`, `mfa_*` |
| Admin authorisation | Verified email + `admin_account_grants` row + `aal2` claim, server-side | `supabase/functions/_shared/auth.ts` |
| Customer authorisation | `requireUser` validates the bearer token with the auth server on every call | same |
| Operator vs customer in support | `describeCaller` treats a missing/old MFA as a plain customer, never as an operator | same |
| Row-level security | 18 public tables, all with RLS enabled; policies use `auth.uid()` / org membership | `supabase/migrations/*.sql` |
| Browser handoff | `caunpacker://auth/callback` with exact scheme/host/path check; tokens in the link | `apps/desktop/app.py` `is_auth_callback_url`, `handle_auth_callback` |
| Recovery | Password reset by email through the hosted service; silent for unknown addresses | `auth.py` `send_password_reset` |
| Rate limiting | Hosted (429 mapped to a plain message); local backoff added in this phase | `auth.py` |
| Security logging | **None before this phase**; added now | `apps/engine/security_log.py` |

## 2. Threats, severity and response

| ID | Scenario | Severity | Status |
|---|---|---|---|
| A-01 | Repeated password guessing against one account | Medium | Server rate limit plus **local backoff persisted to disk** (5 rejections → 15 s, doubling to 15 min, per account). It survives a restart; a user who deletes the throttle file still meets the server's limit, which remains the real control. |
| A-02 | A stolen access token reused with an implausible expiry | Medium | **Fixed:** any token claiming more than 24 h of life is treated as expired, forcing a server refresh. No JWT signature trust is implied. |
| A-03 | A saved sign-in reused indefinitely on a shared machine | Medium | **Fixed:** saved sessions expire after 30 days absolute, even with refresh rotation. A session saved by an older build is retained and stamped with a start time at first read, so upgrading signs nobody out. |
| A-04 | Security-relevant actions leave no trace | Medium | **Fixed:** append-only, hash-chained security log records sign-in success/failure/block, MFA changes, logout, session expiry, password-reset requests. Values are redacted on the way in. Editing, deleting or inserting an entry breaks `verify_chain`. |
| A-05 | Forged deep link delivers an attacker's session | Medium | **Open.** Route check exists but is not state-bound. Requires hosted PKCE change — see `docs/BROWSER-AUTH-REVIEW.md`. |
| A-14 | The account owner rewrites their own audit trail | Low | **Partially mitigated.** The hash chain detects casual edits, deletions and insertions. It cannot stop the Windows account that owns the file from deleting it or rebuilding the whole chain; that needs shipping entries off the machine or OS-level ACLs. Stated, not hidden. |
| A-06 | Admin privilege via a stale or unverified factor | High | **Held by design:** verified email, grant row and `aal2` are all required server-side; the wiring test fails if that changes. |
| A-07 | One customer reads another's tickets or records | High | **Held by RLS:** every table has RLS; support routes scope by org and refuse `scope=desk` to non-operators. **Not proven in staging** (no hosted test was run). |
| A-08 | Service-role key exposed through a function | Critical if present | **Held statically:** no function uses the service client without an auth path; a test fails if one is added. Not a substitute for a deployment review. |
| A-09 | Password or token written to a log or crash report | High | **Held:** tokens are encrypted at rest; new security log is redacted; diagnostics redact known PDF passwords. |
| A-10 | Sign-out leaves other devices signed in | Low | By design (`scope=local`). A future "sign out everywhere" action would need a global revoke. |
| A-11 | Lost authenticator app locks the account out | Medium | Product decision: no backup codes. Documented in the app's own note; recovery is via another signed-in device or the operator dashboard. |
| A-12 | Two Windows accounts on one profile share a vault | Medium | Open from the prior baseline (S-06); authentication is not the boundary here. |
| A-13 | Hosted auth settings differ from the reviewed source | Medium | Open: email confirmation, password policy, token lifetime and MFA enforcement must be checked in the dashboard — requires Ben. |

## 3. Changes in this phase

1. `apps/engine/security_log.py` — redacted, hash-chained, rotating security
   event log beside the library. Values are redacted on write (addresses,
   JWT-shaped tokens, long hex, `password=...`-style fields). `verify_chain`
   detects edits, deletions and insertions. A failure to write never breaks
   sign-in.
2. `apps/engine/auth.py`:
   - local per-account backoff after definitive rejections, persisted so a
     restart does not clear the wait;
   - 24-hour plausibility cap on access-token expiry;
   - 30-day absolute session lifetime, with a migration path that preserves an
     existing valid session and stamps it with a start time;
   - events recorded on sign-in, failure, block, MFA verify/enrol/disable,
     logout, expiry and password-reset request.
3. Tests: `apps/engine/tests/test_auth_phase2.py` (28 tests, including a
   two-process restart proof and chain-tamper proofs) and
   `apps/engine/tests/test_edge_authz_contracts.py` (10 wiring checks).

## 4. What is *not* proven

- No hosted staging test with two real accounts; tenant isolation is argued
  from policies, not observed.
- Deno is not installed here, so edge functions were checked by source
  contract, not executed.
- Browser PKCE handoff is designed, not implemented.
- No independent penetration test or certification.

Do not describe this as production security certification.

## 5. Remaining limitations, in plain terms

1. **Browser handoff (A-05, open).** The link that returns from the browser to
   the app still carries the session tokens. The app checks the link's shape but
   cannot prove it asked for that sign-in. Fixing it means a state-bound code
   exchange on the hosted sign-in page, which needs Ben's deployment. Until
   then, a crafted link can start a session the app never requested.
2. **No two-factor backup codes (A-11, product decision).** If the phone is lost
   and no other device is signed in, the account cannot complete sign-in until
   an operator removes the factor in the dashboard. The app states this; it is
   not hidden, and it is a deliberate trade against storing recovery secrets.
3. **Shared Windows profile (A-12, open).** Two Windows accounts on one machine
   profile share the local vault. Sign-in is per account, but the document store
   is not. Do not use one Windows login for two people with client data.
4. **Cross-customer isolation (A-07/A-13, unverified).** Every table has
   row-level security and every function checks the caller, but this has not
   been exercised against the hosted project with two disposable accounts. That
   test requires staging access and belongs to Ben's deployment checklist.
