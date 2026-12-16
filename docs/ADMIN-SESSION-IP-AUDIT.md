# Admin: recent session IPs

This is an on-demand, read-only view under Admin → Firms → firm details, not a desktop agent, IP-based lockout, or historical sign-in log. It shows up to 20 provider-reported IPs from a firm's available Supabase Auth sessions started in the past 30 days. Session timestamps are creation times, not timestamps for a particular IP observation. Provider retention, deleted sessions, missing fields, and VPNs mean the result is incomplete. No forwarding headers are read by this feature and no new copy of IP values is kept. The database access audit records only the operator ID, firm ID and access time.

The Edge Function requires a confirmed administrator with a current MFA session. A service-role-only RPC rechecks the administrator grant, scopes reads to the selected firm, and writes the access audit before returning a result. Authenticated clients have no direct execute or audit table privileges. Responses are not cacheable. Never use the IP as authentication, proof of identity or a substitute for MFA.

## Before enabling

1. Apply the migration and deploy the admin endpoint in staging only. Leave the default-off `ADMIN_SESSION_IPS_ENABLED` switch off until the migration and rollout review are ready. Verify the provider's session schema and that staging's Auth gateway reports the expected address with a synthetic account.
2. On staging, verify ordinary accounts and admins without MFA cannot view this data; an admin with MFA can only view the selected firm's records, and each view writes one audit entry without the addresses. Verify logout, firm switching, and disabled/error/empty states. Verify the customer portal and firm list never request this endpoint.
3. Confirm the privacy notice and approved retention/access policy before enabling production. The 30-day display window does not purge Supabase Auth sessions or the operator access audit. Restrict audit access to designated operators and set an approved retention procedure for it. Disabling the flag stops the view without changing sign-in or deleting underlying Auth records.
