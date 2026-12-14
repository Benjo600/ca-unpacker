# API, database and customer-data security — Phase 4

Reviewed 14 December 2026 on `darshan-branch`, base commit `61cfade`. Source
audit plus local adversarial tests. Deno is not installed on this machine, so
the hosted functions were changed carefully and verified by contract, not
executed; a staging run is still required.

## 1. What the audit found

| Area | State |
|---|---|
| Customer API authorisation | Every customer function calls `requireUser`, which validates the bearer token with the auth server. Organisation and account are derived from that user, never from the request. |
| Admin API authorisation | `requireAdmin` requires a verified email, an `admin_account_grants` row and an `aal2` (second-factor) claim. Admin-only routes take a target id; ids are required to be UUIDs. |
| Service-role key | Read only inside `_shared/auth.ts`; never returned in a response. A test fails if any other function reads it. |
| Database policies | 18 public tables, all with row-level security. 7 explicit policies; the rest default-deny for non-service roles. No permissive `using (true)` policy and no anonymous grants. |
| Request bodies | 12 functions parsed JSON. `await req.json()` buffered whatever was sent before any check. |
| Error responses | Mostly fixed sentences. One admin function echoed database constraint text, which can name columns and values. |
| CORS | `Access-Control-Allow-Origin: *`, with bearer tokens and no cookies. Credentials are never allowed. |
| Rate limits | Support endpoints limit replies and messages. Quota and usage endpoints rely on the platform limit plus transactional database functions. |
| Local database | SQLAlchemy for ordinary queries; the checkpoint store uses parameterised `?` statements; no interpolated SQL was found. |
| Uploads and downloads | No HTTP upload endpoint exists: documents enter through desktop intake, which checks magic bytes, bounds archives and now parses in a child process. Downloads are the signed-update path and in-app previews with validated paths. |

## 2. Changes in this phase

1. **Capped request bodies** (`supabase/functions/_shared/validate.ts`). The
   shared JSON helper now reads the body as a stream with a 64 KB limit, stops
   at the cap and returns `413`, instead of buffering an unlimited body before
   validation. All 12 body-reading functions go through this helper; a test
   fails if any function returns to `req.json()`.
2. **No internal error text** (`admin-save-release`). Database constraint
   messages were echoed to the operator. Constraint codes now map to fixed
   sentences: duplicate version, disallowed details, invalid details.
3. **Local identifier hardening** (`get_period`). A non-numeric or non-positive
   period id is refused before it reaches the database instead of producing a
   driver-level warning.
4. **Adversarial tests**:
   - 7 local customer-data tests: SQL metacharacters in client names and period
     labels, unknown ids, non-numeric ids, two clients' period listings, a
     hostile client name trying to escape the export folder, and schema
     integrity after every attempt.
   - 15 API/database contract tests: capped bodies, no org id accepted from a
     customer request, admin ids validated as UUIDs, no internal error text, no
     service key in responses, no permissive policies, no anonymous grants,
     row-level security on every table, `auth.uid()` in the profile policy, and
     no committed key material.

## 3. Adversarial results

| Attempt | Result |
|---|---|
| `Robert'); DROP TABLE clients;--` as a client name | stored as text, tables intact, listing correct |
| Injection text as a period label | refused by month/year validation, nothing stored |
| Unknown or non-numeric period id | returns nothing; no driver warning |
| Hostile client name `../../outside` | export folder stays inside the library |
| Body over 64 KB | refused with 413 before parsing |
| Any function reading a raw body | impossible: no `req.json()` outside the helper (test-enforced) |
| Customer request naming another organisation | refused: unexpected field, and org comes from the token |
| Service key in a response | impossible by test: key is read only in `_shared/auth.ts` |
| Permissive RLS policy or anonymous grant | none present (test-enforced) |

## 4. Unresolved risks

1. **Hosted functions were not executed.** The TypeScript changes are small and
   pass static contracts, but only a staging deploy with two disposable
   accounts proves behaviour. Requires Ben.
2. **Wildcard CORS remains.** It is safe only while authentication uses bearer
   tokens and no cookies. If a cookie flow is ever added, the origin list must
   become explicit first.
3. **Quota and usage endpoints have no per-user rate limit of their own.**
   Their database functions are transactional and idempotent, but a hostile
   signed-in client can still generate load; platform limits are the control.
4. **Cross-customer isolation is unobserved.** Policies and tests argue it; the
   live check with two accounts has not been run.
5. **Local library sharing.** Two Windows accounts on one profile still share a
   vault; that is a profile problem, not an API one (S-06).
6. **No certification.** This is a source review with tests, not a penetration
   test or an assurance report.
