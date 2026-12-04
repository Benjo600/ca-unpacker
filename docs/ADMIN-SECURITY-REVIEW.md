# Admin console security review

Date: 2026-11-21
Scope: `apps/web` admin SPA, `supabase/functions/*`, `supabase/migrations/*`,
`supabase/config.toml`, and the desktop side of the sign-in handoff.
Method: code and schema review only. Nothing was run against the live project,
so anything that depends on cloud settings is marked **verify in dashboard**.

---

## What is already done well

Worth stating first, because it changes what needs fixing:

- Every admin edge function calls `requireAdmin` before touching data, and uses
  the service-role client only server-side. No service-role key is in the SPA,
  in `apps/web`, or in the landing page.
- Release tables and the audit log have RLS on **and** `revoke all` from `anon`
  and `authenticated`; the mutating RPCs are granted to `service_role` only.
  This is better hygiene than the rest of the schema.
- Release actions are recorded with an actor (`admin_audit()` → actor_email,
  action, entity, detail).
- RLS is enabled on every table, and `admin_users` / `license_keys` have no
  policies at all, so they are closed to client roles.
- Request bodies are parsed strictly: unknown keys rejected, types checked,
  ids regex-checked, installer URLs allow-listed, checksums normalised.
- The desktop app encrypts the stored refresh token instead of writing it in
  clear text.
- Error responses do not leak internal detail (generic 500s, `console.error`
  server-side).

---

## Critical

### 1. Quota and paywall are self-reported by the client

`record-usage` accepts `files_processed` from the desktop app and increments the
monthly counter by that number. `check-quota` is advisory: the desktop decides
whether to stop.

Impact: a Starter firm can process unlimited files by sending a smaller number,
or by never calling the endpoints. The 100-file limit is not enforceable as
built. Anything billed on volume is currently honour-system.

Fix direction: the server must derive usage from something it can verify
(server-issued job tokens, one record per job, signed counters), or gate the
expensive work behind a server call.

### 2. Admin rights are attached to an unverified email address

`requireAdmin` treats "email is in `ADMIN_ALLOWED_EMAILS` or in `admin_users`"
as proof of being an operator. At the same time the auth config has
`enable_confirmations = false` and `enable_signup = true`.

Impact: an operator identity is claimable without controlling the mailbox. The
realistic path is pre-registration — anyone who signs up with an email address
that is later added to the allowlist (or that an operator intends to use) holds
an admin account without ever reading that inbox. Combined with open signup,
there is no invite gate at all.

Fix direction: turn on email confirmation, add role claims in the JWT rather
than an email string, and require an invite to exist before a signup can
succeed.

### 3. No second factor, no step-up, no session controls on operator accounts

MFA is disabled (`auth.mfa.totp.enroll_enabled = false`,
`verify_enabled = false`), there is no `[auth.sessions]` timebox or inactivity
timeout, no IP allowlist on the functions, and no re-authentication before
high-impact actions.

Impact: one phished session token gives full operator control, including
publishing a release — which is arbitrary code distribution to every paying
customer's PC. That is the highest-value action in the product and it sits
behind a single bearer token.

Fix direction: TOTP for operators, short session lifetime with re-auth before
publish/withdraw/plan changes, and an allowlist or device binding for the
console.

### 4. Sign-in tokens are handed to the desktop in a URL

`redirectToDesktop()` sends `access_token` and `refresh_token` in the fragment
of a `caunpacker://auth/callback` URL.

Impact: any other program on the machine can register the same URI scheme and
receive the tokens (fragment included), and URLs leak into browser history,
clipboard, and crash reports. The refresh token is the long-lived one — that is
a full account takeover on the victim's own PC.

Fix direction: hand over a short-lived, single-use code and exchange it in the
desktop app (PKCE-style), never the tokens themselves.

---

## High

### 5. `ilike` wildcard in the admin check

`requireAdmin` uses `.ilike("email", email)`. `_` and `%` are wildcard
characters in that operator, and `_` is legal in an email local part.

Impact: narrow (it needs the target pattern to line up), but an authorisation
decision should never pass through a pattern match on user-controlled data.

Fix: store a normalised email and use `.eq()`, or compare after `lower()`.

### 6. Plan changes are not audited at all

Only release actions write to an audit log. `admin-update-plan` updates
`organizations.plan` and records nothing — no actor, no old value, no time, no
reason.

Impact: a free Pro upgrade leaves no trace. There is no way to answer "who gave
this firm unlimited files" after the fact.

Fix: reuse `admin_audit()` for plan changes with before/after values.

### 7. Device limits do not exist, and devices are client-managed

`devices` has an `active` flag that nothing reads, there is no per-plan limit,
and the RLS policy is `for all using (user_id = auth.uid())`.

Impact: a user can insert, update and delete their own device rows — fabricate
fingerprints, reactivate revoked devices, or flood the table, which then shows
up as an inflated device count in the console. Any future "one PC per seat"
rule is bypassable from the client.

Fix: make devices write-once through a function, let only service_role flip
`active`, and enforce the limit inside `heartbeat`.

### 8. CORS is `*` on every function, including operator endpoints

`_shared/cors.ts` returns `Access-Control-Allow-Origin: *` unconditionally.

Impact: any web origin can call the admin API with a user-supplied bearer
token. Bearer tokens are not auto-sent, so this is not classic CSRF, but it
removes a layer that costs nothing to keep and makes token replay from a
malicious page frictionless.

Fix: allow-list the console origin and Netlify preview domains.

### 9. Open signup creates a billing entity per attempt

Every signup runs `handle_new_user`, which creates a new organisation on the
`starter` plan immediately.

Impact: unlimited free Starter organisations, no email proof, no captcha, and
each one appears in the operator console as a "registered firm". The console's
headline numbers (registered firms, files this month) are therefore not
trustworthy.

Fix: create the org on first verified sign-in instead of on signup, add
captcha, and treat unverified rows as pending.

---

## Medium

10. **No pagination or search in the console.** `admin-list-orgs` selects every
    organisation and the Users page has no search, filter or sort. Past the
    server's row cap the list is silently truncated — an operator cannot tell
    "no more firms" from "first 1000". No CSV export either.
11. **No operator-facing audit view.** Even release audit rows are never shown
    in the SPA. There is no page for "what happened last week".
12. **No user or firm management beyond the plan dropdown.** No create, no
    delete, no suspend-user, no ownership transfer, no session revoke, no
    "force sign-out", no data export or deletion for a firm (a DPDP/GDPR
    request currently needs manual SQL).
13. **`admin_users` has no UI.** Adding an operator is a database edit. There is
    no list of who currently holds operator rights, no invite, no removal.
14. **No rate limiting on the functions.** Only GoTrue's own auth endpoints have
    limits (`sign_in_sign_ups = 30 / 5 min / IP`). Admin functions, `heartbeat`,
    `record-usage` and `latest-release` are unlimited.
15. **Weak password policy.** Minimum length 6, no complexity requirement, no
    breached-password check, no captcha on signup or login.
16. **Schema drift.** The releases migration refers to an existing
    `admin_audit_log` table that is not in `supabase/migrations`. Production
    schema is therefore not reproducible from the repo, and an unauditable
    table is exactly where a mistake hides.
17. **`license_keys` is dead weight.** The table exists (hashed keys, plan,
    redemption, revocation) but no function or UI touches it. There is no way
    to issue a key, and `organizations.license_key` still exists in clear text
    and is readable by every member of that firm through `orgs_select_own`.
18. **No monitoring surface.** Failed sign-ins, 401/403 spikes, function errors
    and quota refusals are invisible. Nothing alerts anyone.

---

## Low / hygiene

19. `config.toml` still carries local-dev values (`site_url` and redirect URLs
    on `127.0.0.1`). **Verify in dashboard** that the hosted project has the
    real console origin, otherwise the redirect allow-list is either wrong or
    over-broad.
20. `profiles.email` duplicates `auth.users.email` and will drift after an email
    change; the console lists the profile copy.
21. No two-person rule for publishing a release — one compromised operator can
    ship a build.
22. Release withdrawal is global; there is no "yank from versions below X" and
    no automatic rollback, so a bad publish depends on someone being awake.
23. No security headers are configured for the SPA in the repo (CSP,
    `Referrer-Policy`, `X-Frame-Options`). Netlify may add some — **verify**.
24. Usage history is one month only. There is no trend, no month-over-month, and
    no way to reconstruct a past invoice.

---

## Suggested order

1. Server-side usage accounting (1) — it is the only item that costs money today.
2. Email confirmation + invite-gated signup + JWT role claim (2, 7-related).
3. Operator MFA and re-auth before publish/plan change (3).
4. Code exchange instead of tokens-in-URL (4).
5. Audit every admin mutation and give it a page (6, 11).
6. Pagination, search, export, and real user/firm management (10, 12, 13).
7. CORS allow-list, rate limits, password policy, device enforcement (8, 14,
   15, 7).
8. Reconcile migrations with production and retire `license_keys` or finish it
    (16, 17).
