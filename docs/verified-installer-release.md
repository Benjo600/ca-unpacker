# Windows installer release gate

The installer workflow and local batch script only build **unsigned test
candidates**. Neither uploads a file, creates or replaces a tag/release, or
copies a candidate into the public landing site. A GitHub Actions summary hash
identifies that specific test build, not a publishable artifact. Existing
GitHub releases are untouched; this change does not certify any older
download. The landing site stays disabled for installer downloads until a
reviewed signed release is available.

Before restoring downloads or publishing an update:

1. Build from a reviewed commit in the approved Windows environment. Pin and
   verify the packaging tools and any executable or language data you bundle.
   Do not package Tesseract from AppData or from an inherited PATH. The
   automated candidate does not bundle Tesseract; validate OCR separately
   before distributing a build.
2. Use the approved publisher signing service to sign the installer and
   shipped executables. `scripts/sign_windows_artifacts.ps1` is the reviewed
   helper for a certificate installed in the signing account: it verifies the
   certificate SHA-256 fingerprint, timestamps, requires a `Valid` signature and
   emits the post-signing receipt. Sign the installed program files before
   writing the integrity manifest, then sign the packaged installer after the
   build (see `docs/SIGNING-KEY-REQUIREMENTS.md`). Verify a valid Authenticode
   chain and the configured publisher certificate fingerprint on a clean Windows
   machine. No signing credentials or trusted certificate fingerprints are
   provisioned by this change. Verify install, uninstall and update, including
   rejection of an unsigned or wrong-publisher file.
3. Calculate SHA-256 and size **after signing**. Record the exact commit,
   version, digest, and signed artifact in the approval record. Publish a
   new immutable version through the approved publisher, never delete or
   overwrite an existing tag or release asset, and re-download the published
   file to verify its hash and signature. Apply equivalent rules to rollback.
4. Link only the specifically verified signed artifact from the public site
   and approved update record. Do not infer trust from a “latest” link,
   prerelease title, unsigned workflow summary, or mutable release notes.

No release or publishing step should run while signing and approval are not
configured. This also requires review of the app/admin publishing controls,
GitHub release protections, and any older public assets outside this change.
