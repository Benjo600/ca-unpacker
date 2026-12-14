# Transactional usage: local checks and staging sign-off

Starter allows 100 files per **UTC calendar month**. The counter is not the
total files in the local library. The desktop queues original operation IDs
in a durable, account-scoped outbox. The server records each accepted batch
once and gives back the current month's total. An unsent prior-month batch
stays held for reconciliation; it does not consume the new month's allowance.

The pre-import quota check is advisory, not a reservation. Two PCs can use
local resources before the server rejects the later usage write. Do not claim
server-enforced offline limits or device revocation. Old callers without an
operation ID are not idempotent; never create a new ID to retry the same batch.

## Local preflight

From the repository root, with the project's test dependencies installed:

    python -m pytest -q apps/engine/tests/test_usage_ledger.py apps/engine/tests/test_plan_expiry_notice.py

This exercises the desktop outbox with mocked network calls. It covers a lost
acknowledgment, rollover holding, and cached expiry notices; it does not verify
a real tenant or a packaged Windows desktop.

On an already running **disposable local** Supabase database with the candidate
migrations applied, run the rollback-only fixtures. Use the local DB port
from [config.toml](../supabase/config.toml), not any linked project's URL:

    psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 54322 -U postgres -d postgres -f supabase/tests/transactional_org_usage.sql
    psql -X -v ON_ERROR_STOP=1 -h 127.0.0.1 -p 54322 -U postgres -d postgres -f supabase/tests/admin_plan_paid_through.sql

The usage fixture checks the four-argument RPC, privileges, a duplicate
within the current month, a committed prior-month retry, and an unseen
prior-month request. The date fixture checks isolation, stale-edit rejection,
clearing the date and audit history. Neither simulates two live devices.

## Future sign-off on isolated hosted staging

Run this section only when a dedicated staging project and signed Windows
candidate are authorized. Use a fresh dummy Starter firm, two separate clean Windows machines or VMs
(A and B) that register as distinct devices, one ordinary customer login on
both, a separate staging admin with MFA, and synthetic files only. Verify both
desktop and portal point to that staging project. Record the exact desktop version, app and web commits,
installed migrations and staging project alias. Required usage changes include
20261204110000_transactional_org_usage.sql and
20261207120000_usage_receipt_month_guard.sql plus matching record-usage,
check-quota, and heartbeat functions. Follow the existing
[expiry rollout order](admin-plan-expiry-notices.md) for the admin date controls.
Don't change client or server clocks, patch shipped settings, or use a
customer account, service key, or production tenant as a shortcut.

1. **Month-boundary replay.** Establish known prior/current month totals for a
   disposable staging firm and schedule a run around an actual UTC boundary.
   Treat the two cases separately. For a previous-month import the service
   already accepted, retain evidence that its original receipt was written
   once; the transition must not create an additional receipt or change the
   new month's total. If the old response was lost, the current desktop keeps
   its prior-month entry held rather than automatically sending it after
   rollover. Only an approved staging harness should deliberately lose a
   response after a commit; record that part as not run if unavailable. For
   an offline import never committed before the boundary,
   reconnect after the boundary: old pending remains visible, the current
   count does not rise, and no new receipt is written for the held batch.
   A new one-file current-month import must consume exactly one file even
   with the held batch still present. Record authoritative staging receipt
   counts and usage_monthly totals for both months via the authorized
   operator. A hosted test without a real boundary (or approved isolated
   test harness controlling both clocks) is **not run**, not a pass.
2. **Two-device convergence.** Use another fresh Starter firm with no held
   backlog. Confirm both desktops and the customer dashboard start at 0/100.
   With both signed in, temporarily disconnect A, import two distinct
   synthetic files on A, and verify that A shows two awaiting sync while
   the dashboard has not counted them. Import three different files on
   online B; the dashboard should reach 3/100. Reconnect A, then keep
   both apps running and the dashboard visible. Desktop syncs on reconnect or
   its 60-second interval; web refreshes on focus or after 30 seconds.
   Check both desktops and the customer dashboard agree on 5/100 (95
   remaining on the dashboard), with no pending count after sync. The
   operator should see exactly two receipts and one shared current-month
   total of five. Reopen both desktop apps or wait another full desktop poll
   and verify totals stay unchanged. This does not test quota reservation
   during concurrent jobs.
3. **Admin-adjusted paid-through date.** On the staging admin user's detail
   page, use **Paid through (UTC)** for the dummy firm's plan controls. Set
   yesterday (UTC): after a connected desktop sync and dashboard refresh,
   both must say the recorded term ended. Save today: both say it ends today
   (inclusive, not suspended). Save three UTC days ahead: both show the
   revised date and days remaining. Check that the disconnected desktop, once
   it reports offline, calls its cached date **Last saved**, then resync it.
   Clear the date and verify notices disappear on both surfaces after refresh.
   The authorized operator confirms exactly one private history entry for each
   real change, **Save date** is disabled for an unchanged value with no new
   audit entry, and there is no change to usage or plan access. Do not edit dates through a direct database write for this scenario.

### Staging evidence receipt

Copy this receipt for the exact candidate. It starts at **Not run**; a local
pass is not a hosted pass. Use sanitized labels rather than tenant or device IDs.

- Candidate web commit / desktop commit / signed installer SHA-256:
- Verified Windows publisher and Windows version:
- Staging alias / migrations and functions confirmed / reviewer / UTC time:
- Desktop A and B: verified distinct Windows profiles and registered devices:
- Evidence location (restricted; no raw tokens, customer data, or file contents):

| Scenario | Expected hosted evidence | Observed / evidence reference | Result |
| --- | --- | --- | --- |
| UTC rollover: previously committed receipt | One original receipt in the previous month; no new current-month charge | — | Not run |
| UTC rollover: previously unseen offline import | Old receipt held and visible; new one-file import adds exactly one | — | Not run |
| Two-device reconnect | Both desktops and dashboard read 5/100; two receipts; pending reaches zero | — | Not run |
| Admin date change | Both surfaces reflect expired, today, renewed, disconnected cached, and cleared states; no usage/access changes | — | Not run |

Record which parts were actually completed. Leave the parent task open if any
scenario was skipped, was run only on a mock, or was run against another build.

For every scenario record UTC timestamps, expected and observed totals/notice
on each surface, receipt counts and their month, and pass/fail/not-run. Use
fictional labels or redacted evidence: no customer data, tokens, document
contents, device fingerprints, screenshots of secrets, or raw settings.
A test that fails to converge after two desktop poll intervals with reliable
network remains open, even if backend totals look correct. The hosted/staging
Tandem item stays open until all three match on the authorized candidate.
