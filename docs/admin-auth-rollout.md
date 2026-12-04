# Admin authentication and desktop sign-in rollout

The web dashboard no longer sends reusable session credentials to the Windows
protocol. Open the desktop app and sign in directly with email/password.
Legacy associations can remain registered on Windows, but the upgraded app
ignores them. Deploy the web change before relying on older desktop clients.

The operator console uses a verified Supabase user UUID grant and a verified
AAL2 session. Before deploying enforcement, verify and provision operator UUIDs
in the private grant table as a database administrator; do not seed from
unverified email mappings. Enable TOTP in isolated staging and test an enrolled
operator, a password-only operator, a user without a grant, and revocation of a
grant. Empty grants fail closed. No hosted setting was changed by this patch.
