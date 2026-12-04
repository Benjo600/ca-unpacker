# Windows security hardening and release checklist

Review base for this branch: `main` at `d265be1`. This follow-up to the December 3
review inventories the shipped desktop/engine/UI, companion web app, Supabase
edge functions and migrations, dependency manifests, and CI/installer. It is a
defensive source review with targeted regression tests, not a penetration test,
a line-by-line certification, or an audit of production resources.

## Changes in this branch

- Installed builds cannot unlock developer licensing. The original licensing
  fix was backported without merging the development branch.
- Opening a pack export no longer treats editable metadata as an authority for
  arbitrary paths. Only the expected names for supported exports in the
  configured period folder are eligible, and linked files are refused.
- GSTR parsing and fallback classification use a bounded JSON read. XML/text
  classification reads only its intended prefix. Oversize input must be split.
- New per-file parser diagnostics contain error type and code locations but no
  original document names or exception messages. Older `app.log` files may
  still contain historical details; review them before sharing them.

- An installed app and its update helper require a valid Windows Authenticode
  signature from a publisher certificate whose SHA-256 fingerprint is pinned
  in reviewed source. The helper rechecks the downloaded bytes and signer after
  waiting for the app to exit. The trust list is intentionally empty until the
  release owner provisions a signing identity. Automatic installation therefore
  refuses by default. Unsigned release metadata cannot set a mandatory import
  block in installed builds. Checksums alone are not proof of publisher identity.
- The desktop only hands recognizable PDF and raster images to an external
  viewer. Other imported sources must use the in-app preview where supported;
  selecting a document does not authorize Windows to execute it.
- Each archive expands into a newly created temporary folder, not a shared
  on-disk cache. Windows device names and invalid components are rejected,
  trailing spaces and dots are normalized, and members are never overwritten.
  Only folders created by the current process are cleaned up. A hard shutdown
  can leave staging files; no risky sweep of prior temporary folders is done.
- Tally imports reject XML declarations that enable entities and bound how much
  data the parser can read from standalone XML and ZIPs.
- Reconciliation reports save document-derived strings as literal cells, not
  executable spreadsheet formulas. Supported numeric cells stay numeric.
- Windows sessions and persisted browser handoffs use current-user DPAPI.
  Existing Windows sessions migrate when read; old plaintext handoff files are
  not processed. The desktop validates the callback route and bundled releases
  ignore development environment overrides for auth destinations.
- Supabase admin authorization requires an email marked verified by Supabase
  and an exact lower-case allowlist match. Normalize existing admin emails
  before deploying. Changing repository config does not change hosted settings.
- Patched the companion site's React Router lockfile. Installer CI pins its
  GitHub actions by commit and restricts release publication to main.

## Before sending installers to firms

1. Provision a publisher certificate, set its SHA-256 certificate fingerprint
   in `TRUSTED_PUBLISHER_CERTIFICATES`, and sign and timestamp release binaries
   with the key kept out of the repo and outside Supabase. Run a signed
   install/update test on Windows 10 and 11, including a standard user and a
   separately signed or unsigned installer that must be refused. Verify DPAPI
   round trips and upgrade behaviour on Windows. Old shipped binaries are not
   patched by a source branch; distribute a new trusted installer.
2. Sign update metadata independently (including version and minimum version)
   before re-enabling mandatory updates. Authenticode authenticates the binary,
   not the release metadata or the requested version.
3. Verify hosted Supabase settings separately: require email verification and
   secure password changes, verify tenant isolation with disposable accounts,
   review historical admin accounts, configure admin MFA, and review function
   deployment and production secrets. Keep local-client quota limitations
   documented as such.
4. Treat pywebview as a privileged surface. Restrict intake to native-picked
   file identifiers and exercise the full drag/drop, folder selection, and
   preview workflow on WebView2. Replace the legacy browser token-bearing
   deep link with a state-bound authorization-code flow. DPAPI and validating
   the route do not bind the callback to a desktop-initiated request.
5. Isolate document parsers and OCR from app credentials and user files,
   with memory/time and expanded-archive budgets. Verify the installed native
   parser and OCR binaries and the build toolchain separately. The Python and
   npm dependency scans do not cover those binaries or production services.
