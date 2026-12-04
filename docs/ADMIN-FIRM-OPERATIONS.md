# Admin firm and device view

Open **Admin → Firms → a firm** to see its current plan, monthly usage, device
check-ins, and recent plan changes. A device row is a last-reported installation,
not a live connection. The view uses existing version and check-in metadata and
does not fetch device fingerprints, computer names, or client documents.

Plan changes now happen on the firm detail screen. The database records the old
and new plan, operator, and time in the same transaction as the update. The dashboard
rejects edits based on a stale plan rather than silently overwriting another
operator. Suspend and restore require confirmation, and restoration requires an
explicit plan choice. A no-op isn't a history event. The history starts at deployment
and is not retroactive.

## Staging and deployment

1. Apply `20261204060000_admin_plan_history.sql` in a staging Supabase project.
2. Deploy the updated `admin-update-plan` and new `admin-get-org` functions
   to staging. Both use the existing server-side admin authorization. Keep
   the service role credential out of the browser.
3. Deploy the web dashboard to staging. Verify the firm view with two test
   firms and both an admin and a non-admin. Confirm that each firm view shows only
   its own devices, that a plan change appears once in history, and that old
   browsers can still submit a plan during the backend-first rollout.
4. To check database privileges and transactional behavior, execute
   `supabase/tests/admin_plan_history.sql` in a disposable migrated database.
   The test rolls back its fixtures.

Pending phases: release adoption and Windows signed-release checks, then
explicit opt-in support diagnostics. Do not transmit client document data.
