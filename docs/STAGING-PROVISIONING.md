# Staging provisioning runbook

**Purpose:** provision an isolated hosted staging environment for Darshan's
sign-off (separate Supabase project + separate Netlify site for `apps/web`).
Nothing in this document has been executed against a hosted service. No
Supabase token/login or DB password exists on the development machine; only
the Netlify CLI is authenticated (account `bennynoel333@gmail.com`, token not
read or printed).

**Guardrails**

- Never reuse production Supabase keys, production customer accounts, or real
  client documents. Staging uses synthetic firms/files only.
- Never commit staging keys, `.env` files, DB passwords, or a staging
  `apps/config.json`. Placeholders only in git.
- Do not deploy staging from the currently linked `apps/web` state without
  retargeting it: `apps/web/.netlify/` is local, gitignored CLI link state for
  production `ca-unpacker-auth` (the file embeds the absolute path
  `D:\CA idea\apps\web`). See Step 6.

---

## (a) What exists today

### Verified from the repo

| Area | What the repo contains |
|---|---|
| Landing site | Root `netlify.toml`: publishes `designs/ca-unpacker-landing`, build command `echo ready`, Node 20. Separate from the SPA. |
| Web SPA | `apps/web/` (React 19 + Vite). `apps/web/netlify.toml`: `npm run build` -> `dist`, SPA redirect `/*` -> `/index.html` 200. Needs `VITE_SUPABASE_URL` and `VITE_SUPABASE_ANON_KEY` at **build** time (Vite inlines them). |
| Web local state | `apps/web/.env` exists locally (gitignored) with only those two `VITE_*` names. `apps/web/.netlify/` is gitignored local CLI state. Neither is tracked. |
| Desktop config | `apps/config.json` (tracked) holds the production Supabase URL, anon key and auth URL. Resolution order: env var (only when not frozen) > `config.json` > local defaults. A packaged build ignores env overrides. Values are not reproduced here. |
| Supabase repo | `supabase/config.toml` is local-dev config (`project_id = "CA_idea"`, DB major 17, port 54322, no `[functions.*]` entries). 12 migrations. 17 Edge Functions plus `_shared/`. SQL test fixtures in `supabase/tests/`. |
| Gaps in repo | No `seed.sql` despite `config.toml` pointing at it. No Supabase/Netlify deployment scripts (`scripts/` only has library/migration/manifest/signing helpers). No staging env file. |
| Docs | `docs/SUPPORT-TICKETS.md`, `docs/admin-plan-expiry-notices.md`, `docs/ADMIN-FIRM-OPERATIONS.md`, `docs/admin-auth-rollout.md`, `docs/transactional-usage-rollout.md`, `docs/PUBLISHED-RELEASE-CONNECTION.md` describe rollout order. Root `.env.example` lists required env names. |

### Stated by the requester, not verifiable from the repo

- Netlify site **ca-unpacker-auth** is production for `apps/web`; the
  **ca-unpacker** landing site auto-deploys `main`.
- No Supabase staging project exists yet. Production Supabase project state
  (applied migrations, deployed function versions, `verify_jwt` settings,
  hosted Auth settings) is unknown.

### Doc drift to ignore

- `.env.example` and `docs/RELEASING.md` still mention `ADMIN_ALLOWED_EMAILS`.
  Current `requireAdmin` (`supabase/functions/_shared/auth.ts`) does **not**
  read it; it requires a verified email, a row in `public.admin_account_grants`
  for the user's UUID, and an `aal2` (MFA) session claim.
- `public.admin_users` and migration
  `20260903100001_seed_admin_placeholder.sql` (comments only) are legacy. Do
  not use them to grant staging admin access.

---

## (b) Provisioning steps

### Step 1 - Create the staging Supabase project (Ben's credentials)

Ben creates the staging project in the Supabase dashboard (recommended first time), or runs the CLI from a trusted operator session. Do not send passwords or tokens in chat.

Dashboard path: **New project** -> name `ca-unpacker-staging`, choose the
organisation and the **same region as production**, set/store a strong DB
password, pick plan.

CLI equivalent (verify flags with `supabase projects create --help`; syntax
can change between CLI versions):

```powershell
$env:SUPABASE_ACCESS_TOKEN = "<ben-provided-token>"
supabase orgs list
supabase projects list          # confirm no staging project already exists
supabase projects create ca-unpacker-staging --org-id <ORG_ID> --db-password <STAGING_DB_PASSWORD> --region <REGION>
```

Record: project ref, project URL, anon/publishable key, service-role/secret
key (server-side only), DB password. Confirm the ref differs from production.

### Step 2 - Link and apply migrations in order

Use a fresh staging worktree from the reviewed commit, with the tracked
`apps/config.json` unchanged: the offline preflight reads its known production
URL to refuse that project. Take the approved staging reference and URL from the
Supabase dashboard. This check does not validate credentials, permissions, or
service state. Run from the repository root, stop on any error, and do not reuse
a worktree linked to production.

```powershell
$env:SUPABASE_DB_PASSWORD = "<STAGING_DB_PASSWORD>"
python scripts/check_staging_target.py --staging-ref <STAGING_PROJECT_REF> --staging-url <STAGING_PROJECT_URL>
if ($LASTEXITCODE -ne 0) { throw 'Staging target was not verified.' }
supabase link --project-ref <STAGING_PROJECT_REF>
if ($LASTEXITCODE -ne 0) { throw 'Could not link staging project.' }
python scripts/check_staging_target.py --staging-ref <STAGING_PROJECT_REF> --staging-url <STAGING_PROJECT_URL> --require-linked
if ($LASTEXITCODE -ne 0) { throw 'Local link did not match staging.' }
supabase migration list
supabase db push --dry-run
# Only after checking this dry run and getting approval:
supabase db push
```

If applying by hand in the dashboard SQL editor, run these exactly in filename
order:

1. `20260903100000_auth_schema.sql` - `organizations`, `profiles`, `devices`,
   `usage_monthly`, `admin_users`, `license_keys`, `handle_new_user` trigger
   (signup creates a Starter organisation + owner profile from `firm_name`).
2. `20260903100001_seed_admin_placeholder.sql` - no-op comments.
3. `20261103120000_app_releases.sql` - release tables + RPCs.
4. `20261204060000_admin_plan_history.sql` - plan history + `admin_change_org_plan`.
5. `20261204063000_admin_release_health.sql` - `admin_release_health`.
6. `20261204100000_release_review_revision.sql` - release revision + updated publish RPC.
7. `20261204110000_transactional_org_usage.sql` - `usage_receipts`, `record_org_usage` (3-arg).
8. `20261204113000_admin_account_grants.sql` - `admin_account_grants` (no auto grants).
9. `20261204120000_support_requests.sql` - `support_requests`, `support_bot_log`.
10. `20261207100000_admin_plan_paid_through.sql` - `plan_paid_through`, `admin_plan_date_history`, `admin_set_plan_paid_through`.
11. `20261207120000_usage_receipt_month_guard.sql` - replaces `record_org_usage` with the 4-arg version.
12. `20261207130000_support_tickets.sql` - ticket tables, outbox, `support_ticket_inbox` view.

Do not create or apply a new seed file. Validation fixtures in
`supabase/tests/*.sql` are rollback-only and intended for a disposable migrated
database, not as seed data.

### Step 3 - Edge Function secrets (names only)

Supabase normally injects these three automatically; confirm they exist and
keep the legacy names because `_shared/auth.ts` reads them:
`SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`. (Newer
dashboards may also show `SUPABASE_PUBLISHABLE_KEY` / `SUPABASE_SECRET_KEY`;
the code does not read those names.)

Set the rest as staging project secrets (dashboard Edge Functions -> Secrets,
or CLI). Placeholders only:

```powershell
supabase secrets set --project-ref <STAGING_PROJECT_REF> `
  RESEND_API_KEY="<RESEND_KEY>" `
  SUPPORT_EMAIL_FROM="CA Unpacker Staging <support@<staging-sender-domain>>" `
  SUPPORT_DESK_EMAIL="<staging-desk-inbox>" `
  SUPPORT_WEB_URL="https://<STAGING_SITE_HOST>" `
  SUPPORT_MAIL_SECRET="<LONG_RANDOM_SECRET>" `
  OPENAI_API_KEY="<OPENAI_KEY_IF_DESIRED>" `
  SUPPORT_BOT_MODEL="<MODEL_ID_OR_OMIT>"
```

| Secret | Required? | Used by | Notes |
|---|---|---|---|
| `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` | yes | shared auth, all functions | Never put service-role key in Netlify or desktop. |
| `RESEND_API_KEY` | for email | `support-mail`, queued support notifications | Blank: outbox rows stay `pending` with `last_error=not_configured`, nothing is lost. |
| `SUPPORT_EMAIL_FROM` | for email | same | Must be on a Resend-verified domain. |
| `SUPPORT_DESK_EMAIL` | for email | same | Where new requests/customer replies notify. |
| `SUPPORT_WEB_URL` | for links | same | Staging SPA origin (no trailing slash needed). |
| `SUPPORT_MAIL_SECRET` | for cron/secret drain | `support-mail` bearer check | Generate a fresh staging-only secret. |
| `OPENAI_API_KEY` | optional | `support-bot` | Absent: bot returns 503 `ai_unavailable`; escalate path still works. |
| `SUPPORT_BOT_MODEL` | optional | `support-bot` | Defaults to `gpt-4o-mini`. |
| `CUSTOMER_RELEASE_DOWNLOADS_ENABLED` | leave unset | `latest-release` | Portal download is off unless exactly `true`. Set only after the signed installer/publisher check passes. |

Do not set `ADMIN_ALLOWED_EMAILS`. Do not put any of these in Netlify build
env (anything `VITE_*` is baked into public browser JS).

### Step 4 - Deploy all Edge Functions

Migrations first, then every function (satisfies the rollout orders in
`admin-plan-expiry-notices.md` and `ADMIN-FIRM-OPERATIONS.md`; deploy shared
auth changes before clients are tested):

`admin-get-org`, `admin-list-orgs`, `admin-list-releases`,
`admin-publish-release`, `admin-release-health`, `admin-save-release`,
`admin-update-plan`, `admin-withdraw-release`, `check-quota`, `heartbeat`,
`latest-release`, `record-usage`, `support-bot`, `support-mail`,
`support-request`, `support-ticket`, `support-tickets`.

```powershell
$functions = @(
  "admin-get-org","admin-list-orgs","admin-list-releases","admin-publish-release",
  "admin-release-health","admin-save-release","admin-update-plan","admin-withdraw-release",
  "check-quota","heartbeat","latest-release","record-usage",
  "support-bot","support-mail","support-request","support-ticket","support-tickets"
)
foreach ($f in $functions) { supabase functions deploy $f --project-ref <STAGING_PROJECT_REF> }
```

`_shared/` is not a function; it is imported relatively and bundled at deploy.

**JWT verification caveat (not encoded in repo):** `config.toml` has no
per-function `verify_jwt` entries, so hosted deploys default to JWT
verification on. `docs/RELEASING.md` says keep JWT verification on for the
release-control functions. `support-mail` is called by cron with a non-JWT
`Authorization: Bearer $SUPPORT_MAIL_SECRET` (or by an MFA admin with a user
JWT). A secret-bearer cron call will be rejected by the gateway unless
`support-mail` is deployed with `--no-verify-jwt` (the function enforces its
own secret/admin check). Confirm production's setting before choosing; the
repo does not record it. Also verify dashboard JWT settings match the deployed
functions (legacy anon/service keys vs new API keys).

### Step 5 - Hosted Auth settings (dashboard; not in repo)

`supabase/config.toml` only configures local dev. Set on staging in the
Supabase dashboard:

- **Site URL:** `https://<STAGING_SITE_HOST>`
- **Redirect URLs:** `https://<STAGING_SITE_HOST>/login` (signup confirmation
  redirect) and `https://<STAGING_SITE_HOST>/reset-password` (password reset).
  Add preview URLs only if previews are tested.
- **Email provider:** enabled; confirm email on (matches signup screen copy
  "Check your email to confirm your account"). Minimum password length 8.
- **TOTP MFA:** enabled (`AdminMfa.tsx` enrolls TOTP; admin/ops functions
  require `aal2`).
- **SMTP:** staging's built-in email is heavily rate-limited and only reaches
  project team addresses. For real confirmation/reset mail, configure custom
  SMTP (e.g. Resend SMTP, sender on the verified domain) or confirm synthetic
  users manually in the dashboard.
- Hosted Auth settings are an open item in `docs/AUTH-THREAT-MODEL.md` (A-13);
  they must be checked in the dashboard, not assumed from `config.toml`.

### Step 6 - Create the isolated Netlify staging site for `apps/web`

Two isolation options; both leave production `ca-unpacker-auth` and the
landing site untouched:

- **A. New Git-connected site (recommended for repeatable deploys):** create
  site `ca-unpacker-web-staging` in the Ben-owned team, base directory
  `apps/web`, build `npm run build`, publish `dist` (also in
  `apps/web/netlify.toml`), production branch = a dedicated branch (for
  example `staging`), **not `main`** (root `main` auto-deploys the landing
  site).
- **B. Manual CLI deploy from a separate checkout/worktree:** keeps
  `apps/web/.netlify` in the main checkout pointed at production.

Using the authenticated Netlify CLI from a **separate worktree/checkout**
(or always passing `--site <STAGING_SITE_ID>` and verifying with
`netlify status` first so production cannot be targeted by accident):

```powershell
netlify sites:create --name ca-unpacker-web-staging --account-slug <NETLIFY_TEAM_SLUG>
$env:NETLIFY_SITE_ID = "<STAGING_SITE_ID>"   # or: netlify link --id <STAGING_SITE_ID>
netlify env:set VITE_SUPABASE_URL "https://<STAGING_PROJECT_REF>.supabase.co" --site <STAGING_SITE_ID>
netlify env:set VITE_SUPABASE_ANON_KEY "<STAGING_ANON_KEY>" --site <STAGING_SITE_ID>
# from apps/web in the staging worktree:
netlify deploy --build --prod
```

- Set the env vars for the context that will build (Production / All scopes);
  Vite bakes them at build time, so changing them requires a redeploy.
- Only publishable values belong here: staging Supabase URL + anon key.
- `apps/web/.netlify/netlify.toml` (absolute Windows paths) is local state;
  never copy it into the repo.

### Step 7 - Create synthetic staging accounts and firms

Use fictional names and staging-only mailboxes (e.g. plus-addressed on Ben's
mailbox or a test domain). Never use a production or customer account.

1. **Two customer firms (minimum):** sign up at the staging SPA `/signup` with
   firm names like `Staging Synthetic Firm A` / `B`, or add users in the Auth
   dashboard with user metadata `{"firm_name": "Staging Synthetic Firm A"}`.
   The `handle_new_user` trigger creates one `organizations` row (`starter`)
   and one `profiles` row (`owner`) per new auth user. Confirm email if
   confirmations are on. Confirm with SQL:

   ```sql
   select o.id, o.name, o.plan, p.email, p.role
   from public.organizations o
   join public.profiles p on p.org_id = o.id
   order by o.created_at;
   ```

2. **Staging operator/admin (separate account):** create a dedicated admin
   email, confirm it, sign in to the staging portal and enroll TOTP at
   `/admin-mfa`. Then, as database administrator in the staging SQL editor:

   ```sql
   insert into public.admin_account_grants (user_id)
   select id from auth.users where email = '<STAGING_ADMIN_EMAIL>';
   ```

   Grants are UUID-based and deliberately have no email fallback; empty grants
   fail closed. Do not seed via `admin_users` or the placeholder migration.
3. **Desktop candidate (optional, only from `docs/transactional-usage-rollout.md`):**
   a frozen Windows build ignores env vars, so it must be built with staging
   values in `apps/config.json` (uncommitted build artifact) or run from source
   with `SUPABASE_URL`, `SUPABASE_ANON_KEY` and `CA_UNPACKER_AUTH_URL` set to
   staging. Do not patch a shipped build or point a candidate at production.
4. **Optional support-mail schedule:** `docs/SUPPORT-TICKETS.md` suggests a
   5-minute cron calling `support-mail` with `Authorization: Bearer
   $SUPPORT_MAIL_SECRET`. The scheduling mechanism (Supabase Cron / pg_cron /
   Vault) is not defined in the repo; decide and record it, or drain manually
   as an MFA admin.

---

## (c) Inputs only Ben can provide

1. **Supabase access and org:** login/PAT for the Supabase account, the target
   organisation ID, approval/billing for a second project, chosen region
   (same as production), and the staging DB password (stored in a password
   manager, not in git).
2. **Staging Supabase credentials for configuration:** staging project ref,
   URL and anon/publishable key (to Netlify); service-role key stays in
   Supabase/secret manager only.
3. **Resend:** account/API key, verified sending domain, from-address
   (`SUPPORT_EMAIL_FROM`), desk inbox (`SUPPORT_DESK_EMAIL`). Fresh staging
   `SUPPORT_MAIL_SECRET` (can be generated locally and stored by Ben).
4. **Email for Auth:** decide whether staging Auth uses Resend SMTP for real
   confirmation/reset emails (SMTP credentials) or synthetic users are
   confirmed manually in the dashboard.
5. **AI helper (optional):** whether staging sets `OPENAI_API_KEY` for
   `support-bot` and any `SUPPORT_BOT_MODEL` override.
6. **Netlify decision:** new site `ca-unpacker-web-staging` vs another team
   slug/name; Git auto-deploy from a dedicated staging branch vs manual CLI
   deploy; whether a custom staging domain is required (then Auth redirect URLs
   and `SUPPORT_WEB_URL` follow it).
7. **Test identities:** mailbox access for the two synthetic firms and the
   separate staging admin (needed for confirmation links and TOTP enrollment);
   who holds the authenticator.
8. **Release-download decision:** if web download is in scope, the signed
   staging Windows candidate/build config and approval to set
   `CUSTOMER_RELEASE_DOWNLOADS_ENABLED=true` after installer verification.
9. **Confirmation of production assumptions:** current production function
   `verify_jwt` settings (especially `support-mail`), deployed migration
   parity, and that the Netlify token still has access to the target team.

---

## (d) Verification checklist

**Database**
- [ ] `supabase migration list` shows all 12 migrations paired local/remote on
      the staging ref; production was never linked or pushed to.
- [ ] Expected tables exist: `organizations`, `profiles`, `devices`,
      `usage_monthly`, `admin_users`, `license_keys`, `app_releases`,
      `app_release_audit_log`, `admin_plan_history`, `admin_plan_date_history`,
      `usage_receipts`, `admin_account_grants`, `support_requests`,
      `support_bot_log`, `support_tickets`, `support_ticket_messages`,
      `support_ticket_events`, `support_email_outbox`, view
      `support_ticket_inbox`.
- [ ] `public.admin_account_grants` contains only the intended staging admin
      UUID; no production data or real client data is present.

**Edge Functions and secrets**
- [ ] All 17 functions are deployed and active on the staging ref.
- [ ] `supabase secrets list` shows the required secret names (hashes only)
      and the three `SUPABASE_*` values exist for functions.
- [ ] `CUSTOMER_RELEASE_DOWNLOADS_ENABLED` is unset/false for initial
      sign-off; signed-in `GET latest-release` returns `{ "release": null }`.
- [ ] `support-mail` behaves correctly with the chosen auth mode: secret
      bearer drain succeeds when enabled for it; non-admin user is refused 403.

**Web SPA on staging**
- [ ] Staging Netlify URL serves the SPA; deep links (`/login`, `/admin`,
      `/admin-mfa`, `/ops`, `/app/support`, `/reset-password`) return the app.
- [ ] Built JS/network calls target the staging Supabase host, not production.
- [ ] Signup creates a new Starter firm and owner profile; confirmation email
      arrives and `/login` redirect works; password reset lands on
      `/reset-password`.
- [ ] Production `ca-unpacker-auth` and the landing site are unchanged.

**Admin / MFA**
- [ ] Non-granted user cannot load `/admin` or `/ops` data (403 Forbidden).
- [ ] Granted user with password only (AAL1) is sent to `/admin-mfa`
      (`MFA required` from functions).
- [ ] Granted user after TOTP reaches `/admin` and `/ops`.
- [ ] Revoking the grant row removes access.
- [ ] Firm detail shows plan, usage, devices; a plan change adds one history
      row; Paid-through (UTC) set/change/clear writes history and shows the
      notice on portal and a staging desktop candidate.

**Usage, support, releases**
- [ ] `record-usage` with a fresh `operation_id` increments usage once;
      replaying the same id does not double count; `check-quota` reports
      Starter's 100-file allowance.
- [ ] Customer files a ticket at `/app/support`; it appears in `/ops`; a desk
      reply is stored and `email.state` is `sent` (Resend configured) or
      `not_configured` (not configured); an internal note never appears to
      the customer.
- [ ] With Resend configured, outbox rows drain via `support-mail`; with it
      unset, rows stay `pending` with `not_configured`.
- [ ] `support-bot` returns a grounded answer with `OPENAI_API_KEY` or 503
      `ai_unavailable` without it; escalation still opens a ticket.

**Evidence and sign-off**
- [ ] Run the scenarios in `docs/transactional-usage-rollout.md` only against
      this staging project with synthetic data, and fill its evidence receipt.
      Hosted scenarios stay **Not run** until actually executed; a local or
      mock pass is not a hosted pass.
- [ ] No tokens, keys, customer data, or secret screenshots appear in logs or
      evidence.

---

## Not verifiable from the repo

- Actual hosted state of the production Supabase project and production
  Netlify sites (auto-deploy branch, env values, domains, token validity).
- Hosted `verify_jwt` settings and deployed function versions; whether
  `support-mail` currently runs with `--no-verify-jwt` anywhere.
- Hosted Supabase Auth settings (Site URL, redirect allowlist, confirmation,
  password policy, TOTP, SMTP) - dashboard-only.
- Exact current Supabase CLI flags for project creation/secrets; check
  `--help` before running.
- Whether Resend's sending domain is verified for the addresses staging would
  use.
- The cron mechanism for `support-mail` (described in docs, defined nowhere in
  the repo).
