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

The staged rollout needs Windows signed-release checks before any production use. Do not transmit client document data.

## Release and support preview

Deploy migration `20261204063000_admin_release_health.sql` followed by the
`admin-release-health` function to staging. The Releases page displays the share
of devices checking in during the last 30 days that report the published build.
It does not infer update success or failure from devices that haven't checked in.
Verify the aggregate in a disposable empty database with
`supabase/tests/admin_release_health.sql`.

The desktop **Support summary** shows a fixed, local-only report with app
version, build type, platform family and update state. The user chooses whether
to copy or share it. The app does not upload the report or read logs, filenames,
or documents to produce it.

Remaining release gates: validate the signing certificate and signed Windows
installer, test it on a standard Windows account, then add pilot-cohort rollout
and privacy-reviewed failure metrics. The adoption panel is not a publish gate.
