# Password recovery rollout

The Windows reset button and web reset form return to the web app at
`/reset-password`. Deploy the web route before shipping the desktop change.
In the intended Supabase project, add the exact HTTPS web URL for
`/reset-password` to Auth's redirect allowlist. Do not add a wildcard or
use customer credentials to perform rollout testing.

The browser uses a separate, nonpersistent recovery session. A recovery
callback must not populate the real browser sign-in session or hand tokens
back to the desktop app. Device check-in status is telemetry, not a remote
lock or revocation control.

Before release, use an isolated test project and test inbox: request one
reset from each entry point, follow the link, set a new password, then
verify that the old password no longer works and that the new one does.
Also check that a normal signed-in window is not switched to the reset
account, and that expired/used links do not display a new-password form.
No hosted configuration was applied by this patch.
