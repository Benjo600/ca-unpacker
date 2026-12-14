# One approved Windows release for the website and installed apps

1. Build a test candidate and validate it on clean Windows. Follow
   [the signing and publishing gate](verified-installer-release.md): sign with
   the approved publisher, verify the publisher identity, and recompute the
   size and checksum **after** signing. Use a versioned, immutable asset.
2. Create a draft in **Admin → Releases** with that version, notes and verified
   asset information. Use **Publish release** only after review. This saves the
   one active published release; a Git push or GitHub prerelease does not
   publish it to customers.
3. The signed-in **customer dashboard** reads the active published release
   from the same Edge Function used by installed copies. It shows the version,
   notes and installer, and rechecks on focus and every five minutes while
   visible. If a check stalls for 15 seconds, the dashboard offers Try again.
   Drafts and withdrawn releases are not listed. The existing public
   landing page is unchanged.
4. An older, signed-in desktop checks at launch and roughly every five minutes
   while open and online. It offers the update instead of silently installing
   it. Checks do not interrupt a download, installation, or a build awaiting
   installation. Customers who are offline see the offer on their next
   successful check. Only an explicit “no newer release” response is cached as
   a successful check. If a reply cannot be read, the app keeps a previously
   verified update offer or shows a retryable error instead of “up to date”.

## Staging before production

Deploy the updated `latest-release` Edge Function and portal only to staging
first. The portal download is **off by default**. Set
`CUSTOMER_RELEASE_DOWNLOADS_ENABLED=true` only after the signed installer and
publisher approval process are verified in that environment. This flag does not
change desktop eligibility, relax the release rules, or sign an installer.

Use a test account, a verified staging installer, and an older packaged
Windows version. Check that a draft offers no download, publishing makes both
surfaces show the same version and checksum, a current desktop is not offered
an update, and withdrawal removes the offer on refresh. Test offline reconnect
and ensure that choosing Install still follows the existing download/integrity
checks. No staging or production service is modified by this source change.
