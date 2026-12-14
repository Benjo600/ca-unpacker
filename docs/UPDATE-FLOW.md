# How a reviewed Windows update reaches an installed app

A push to GitHub does **not** send an update to customers. The installer
workflow tests the code and, on eligible main runs, builds an unsigned
candidate and records its digest. It does not upload an installer, tag a
release, sign anything, or publish to customers.

1. Build from the reviewed source and follow the
   [installer signing and publishing gate](verified-installer-release.md).
   Verify a signed installer on clean Windows and record its exact version,
   size, SHA-256 and verified publisher before making it available.
2. On a dedicated staging project, enter the immutable reviewed asset in
   **Admin → Releases**. A draft is not an update offer. Publishing on
   staging allows the customer dashboard and an older installed app there to
   see the same active version. See [published release connection](PUBLISHED-RELEASE-CONNECTION.md).
3. A signed-in installed app offers the update after a successful check. A
   customer chooses when to install; the helper rechecks the asset before
   launching it. Updating or withdrawing a staging offer does not modify
   production, and withdrawal does not downgrade a copy that already
   installed it.

## Verify an interrupted update on staging

Use a clean Windows VM snapshot, an older signed app, a reviewed signed
upgrade, and a synthetic account. Create a sample client pack before testing
and record its known row count, saved evidence and export checksum.

- Start downloading the approved release. Cancel it, or separately interrupt
  the network before it finishes. The current app should remain open and
  the sample pack should still open.
- Restore the connection. In the account panel, retry and download without
  choosing **Install now** in the popup. The verified download should wait
  for a new install choice rather than reusing the old one.
- Choose Install for the approved update and check that the app restarts on
  the expected version. Reopen the same sample pack and verify retained rows,
  source evidence and the original export. Record Windows version, exact
  app and installer versions, signed digest, and each result.
- Restore the VM snapshot between scenarios. If the installed upgrade itself
  fails, preserve its logs and don't claim recovery or rollback from a
  cancelled-download test.

The local UI tests check consent and retry using synthetic states. They do
not prove that a real network interruption or installer failure preserves
customer data. Keep the signed Windows/staging verification open until the
above checks have run.
