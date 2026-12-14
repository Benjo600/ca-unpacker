# Browser sign-in handoff — review and required change

Reviewed 14 December 2026 on `darshan-branch` @ `34aedc1`. Read-only review; no
authentication behaviour was changed in this phase.

## What exists today

1. The app opens the hosted sign-in page in the default browser.
2. After sign-in, the browser is sent to a `caunpacker://auth/callback` link
   that carries `access_token` and `refresh_token` in the URL fragment or query.
3. Windows hands that link to the running app (or to a second launch, which
   parks it in a file for the running instance).
4. `handle_auth_callback` checks the scheme, host and path, then accepts the
   tokens and stores the session encrypted with DPAPI.

## What is already good

- Exact scheme, host and path are required, so an arbitrary deep link is
  rejected.
- Only the current Windows user can decrypt the stored session.
- A pending callback file left by a crash is deleted at startup.
- Bundled releases ignore development environment overrides for auth endpoints.

## The gap

The callback is not bound to a sign-in the desktop app itself started. Anyone
who can get the machine to open a crafted `caunpacker://auth/callback?...` link
with their own tokens — for example a link in an email, or a script on a shared
machine — can cause the app to adopt a session the app never requested. The
route check proves the link *looks* right; it does not prove *this app asked
for it*.

Practical severity: medium. It needs local interaction with the machine or a
convincing social-engineering step, and the resulting session is the attacker's
own account, not an existing user's. It still matters because it is the kind of
step that precedes "look at this document in your app".

## Required change (needs Ben, hosted auth)

Switch to the standard authorization-code flow with PKCE:

1. The desktop app generates a random verifier and its challenge, plus a
   one-time `state` value, and remembers both in memory only.
2. The browser is opened with the challenge and state.
3. The hosted page returns `?code=...&state=...` to the app.
4. The app refuses the callback unless `state` matches the pending value, then
   exchanges the code plus verifier for tokens over TLS.
5. Tokens never appear in a URL, so a copied link is useless.

Implementation notes for this repository:

- `handle_auth_callback` gains a state check before any token work; a mismatch
  returns the existing "not recognised" message and logs the event.
- The hosted sign-in page and the Supabase redirect allow-list must accept the
  code flow for the desktop redirect. That is a hosted change and belongs to the
  Ben-owned deployment checklist.
- Keep the current fragment path temporarily as a fallback only while the code
  flow is verified on staging; remove it after one release.

## Tests to add with that change

1. Callback with the correct state and a valid code signs in.
2. Callback with a wrong or missing state is refused and no session changes.
3. Replaying a used state is refused.
4. A link carrying tokens but no state is refused once the fallback is removed.
5. A callback from a different account replaces the session only after the
   state check passes.
