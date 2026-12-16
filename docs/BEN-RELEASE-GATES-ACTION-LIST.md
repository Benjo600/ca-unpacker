# Ben release-gates action list — cybersecurity completion

Checked on 15 December 2026 against `darshan-branch` code commit
`fc92a9be972bf773fcaa96dd8389b8fe9ad078fc` (final independent audit pass). This lists every external gate
still blocking a signed release. None of these blocks are caused by missing
application code; they need Ben's identity, machine, account or hosted access.
The audit report is `docs/FINAL-SECURITY-AUDIT-2026-12-15.md`; the per-candidate
acceptance record is `docs/RELEASE-ACCEPTANCE-CHECKLIST.md`.
Do not send private keys, certificates, passwords or service-role keys in chat
or commit them to the repository.

## Current local checkpoint (for reference)

- Unsigned candidate `0.11.0`: `dist\CAUnpacker-Setup.exe`, `192,722,772`
  bytes, SHA-256
  `81e45dd9f458048839765f31fbf18f59f686b2cf5486471d0fa20d8742123a1c`.
- Built locally from final audited code commit `fc92a9b` with Python 3.13.17,
  PyInstaller 6.22.3, Inno Setup 6.7.4; build receipt recipe hashes match the
  repository; deterministic build inputs (`PYTHONHASHSEED=0`,
  `SOURCE_DATE_EPOCH=1797321105`) were set.
- Installed into a disposable folder and verified: **2,830** manifest files
  checked, install and reinstall/repair, normal launched window, packaged parser
  worker, encrypted import and SQLite catalogue, preview, pack, reconciliation,
  encrypted snapshot, backup/restore, recovery-key restore and uninstall all
  passed. Signed version upgrade and rollback remain untestable until a signed
  previous release and publisher identity exist.
- Authenticode status of `CAUnpacker-Setup.exe`, `CAUnpacker.exe` and
  `CAUnpackerUpdater.exe`: **NotSigned**. `TRUSTED_PUBLISHER_CERTIFICATES` is empty;
  `TRUSTED_MANIFEST_KEYS` is empty; integrity manifest key id is
  `unprovisioned`. **This artifact is not release-ready and must not be
  distributed.**

## 1. Release signing identities (Ben provides; private material stays offline)

### 1a. Authenticode publisher certificate
- Provide/choose the legal entity and purchase or use a standard OV (or EV)
  code-signing certificate. This is a purchase/identity decision and was not
  authorised by the session.
- Keep the private key on the approved hardware token/HSM or signing service;
  never put it in the repo, CI secrets as a raw PFX, or chat.
- Send the developer only the **SHA-256 fingerprint of the DER certificate**
  and the exact subject/publisher name to pin. The public fingerprint goes into
  `TRUSTED_PUBLISHER_CERTIFICATES` in reviewed source.
- Sign the **installer**, the **desktop executable** and the **updater helper**,
  with timestamping. Also confirm release metadata signing requirements.

### 1b. Ed25519 application-integrity key
- Generate one 32-byte Ed25519 seed on an offline machine/hardware token and
  keep it with Ben; record a recovery holder.
- Send the developer only:
  - the **key id** (for example `main-2027`);
  - the **64-character hex public key** from
    `apps.engine.integrity.public_key_hex(...)`.
- The developer pins these in `TRUSTED_MANIFEST_KEYS` with a fixture test.
- For release builds, the release owner supplies the private seed **only** as
  the build-time signing secret `CAUNPACKER_MANIFEST_KEY_HEX` (or `--key-file`
  outside the repo) after the public key is pinned; it must never enter the
  bundle, repo, logs or customer machine.

## 2. Visual review (Ben, on Windows)

Open the current desktop app and confirm:
1. **Recovery key screen:** Settings → Recovery key, save a test recovery key
   with a disposable passphrase, check a file, restore mode and warnings render
   correctly, and passphrases are masked/cleared.
2. **Export notice:** on a disposable library, process a synthetic period so a
   pack is written outside the library; the one-time notice appears, requires
   acknowledgement, and does not appear again for that profile after
   acknowledgement.

Record a short confirmation (date, Windows version, app version/commit and any
visual issues). The session can only verify tests and packaging, not visual
appearance on Ben's screen.

## 3. Genuine second Windows account recovery (Ben, on Windows)

Using **synthetic/disposable data only**, on a second Windows account:
1. Sign in to the app on account A, import a synthetic document with import
   encryption enabled, create a recovery key file outside the library, and copy
   the library folder to account B's profile location.
2. Sign in as account B; confirm the copied key file cannot open the library and
   a wrong passphrase changes nothing.
3. Restore using the recovery file and passphrase; confirm the encrypted
   document, encrypted snapshot and encrypted backup open and parse.
4. Return the result: pass/fail, file sizes/hashes, Windows build and any error
   message (no real client data).

The existing automated test simulates the reset profile on one Windows account;
this gate requires a genuinely separate Windows account.

## 4. Signed installer clean-Windows acceptance (Ben, clean VM)

After the signing identities are pinned and a signed candidate is built from the
final reviewed commit:
1. Verify `Get-AuthenticodeSignature` is `Valid` and the signer thumbprint
   matches the pinned value on the exact release bytes; record size and SHA-256
   after signing.
2. On a clean Windows VM complete every row in
   `docs/WINDOWS-CANDIDATE-ACCEPTANCE.md`: clean install and first launch,
   synthetic import/export, dashboard/desktop agreement, interrupt/retry,
   upgrade over the previous signed release, and withdrawal/rollback using a
   signed higher-version build.
3. Confirm wrong-publisher/unsigned installers are refused by the update path
   and the app remains usable with existing test data.
4. Record tester, UTC time, Windows build, artifact hash and pass/fail.

## 5. Hosted staging verification (Ben's staging project and access)

Provide/authorise and run on an isolated staging Supabase project (not
production data):
- Deploy the SQL migrations and edge functions (support tickets, support
  ticket, support mail, release/usage functions) and set the required
  `SUPPORT_*` / `RESEND_*` secrets in the approved secret store.
- Configure test sign-in email delivery and redirect URLs; verify the
  password-reset flow and admin MFA/verified-email settings.
- Create two disposable accounts/firms and prove cross-tenant isolation:
  one account cannot read another's records/tickets through any API route.
- Confirm the email verification, secure password-change, token-lifetime and
  admin allowlist settings in the hosted dashboard.
- For the remaining browser-handoff risk, implement/approve the state-bound
  authorization-code + PKCE change on the hosted sign-in page before claiming
  that control; the repository already documents the open design.

## Definition of release-ready

All four sections above must pass on the exact signed artifact, with evidence
recorded. Until then the status remains **Hold / not release-approved**.
