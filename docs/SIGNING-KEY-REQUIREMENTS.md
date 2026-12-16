# Signing key requirements — what Ben must provision

Status: **requirements only.** No certificate or key was created, downloaded or
purchased by this session. Nothing in this document authorises a purchase.
See also the complete release-gate checklist in
`docs/BEN-RELEASE-GATES-ACTION-LIST.md`.

ANTARDOC needs two separate signing identities. They protect different things
and must not be confused.

## 1. Ed25519 key — application integrity manifest

**Purpose:** signs the inventory of installed program files (see
`docs/INTEGRITY-PROTECTION-DESIGN.md`). The app pins the matching public key in
reviewed source.

| Item | Requirement |
|---|---|
| Algorithm | Ed25519 (32-byte seed, 64-byte signature) |
| Quantity | One key per release line; a second key may overlap during rotation |
| Private key | Held offline by the release owner. Never in the repo, the bundle, CI logs, Supabase or any customer machine |
| Public key | 64 hex characters, pinned in `TRUSTED_MANIFEST_KEYS` in `apps/engine/integrity.py` |
| Key id | Short label (e.g. `main-2027`) recorded in the manifest |
| Access | One named holder, plus a documented recovery holder |
| Rotation | New key shipped in a release signed by the old key; overlap window documented |
| Loss | Customers keep their data; new builds cannot be signed until a new key is provisioned and shipped |

**Provisioning steps (release owner)**

1. Generate the key on an offline Windows machine or hardware token:
   `python -c "import os; import secrets; print(secrets.token_hex(32))"` and
   store it in the chosen vault — never in a chat, ticket or commit.
2. Derive the public half and record it in the release record:
   `python -c "from apps.engine.integrity import public_key_hex; print(public_key_hex('<seed>'))"`.
3. Send only the **public** key and the chosen key id to the developer.
4. Developer pins them as a reviewed change, with a test proving the pinned key
   verifies a fixture manifest.
5. Sign a test bundle, install it on a clean Windows machine, and confirm the
   app starts; then delete one protected file in a scratch copy and confirm it
   refuses to start.

**Until step 4 is done:** the app reports "integrity signing not provisioned",
logs it, and continues. It never blocks a customer on an unprovisioned build,
and the build script refuses to produce an unsigned bundle once a key is pinned.

## 2. Authenticode publisher certificate — installer identity

**Purpose:** proves who built the installer, so Windows and the app's update
helper can refuse an installer from anyone else.

| Item | Requirement |
|---|---|
| Type | Standard code-signing certificate (OV is enough for this gate) or EV if the release process warrants it |
| Publisher | The business entity that will appear in Windows prompts, not an individual's name unless that is intentional |
| Pin | SHA-256 fingerprint of the DER certificate in `TRUSTED_PUBLISHER_CERTIFICATES` in `apps/desktop/updater.py` |
| Signing | Sign the installer and the updater helper; timestamp every signature |
| Storage | Hardware token / HSM. Never on a build VM, never in CI secrets as a raw PFX |
| Purchase | **Not authorised by this session.** Ben decides the vendor, the legal entity and the spend |

**Known limitation to record honestly:** Authenticode authenticates the binary,
not the release metadata (version numbers, mandatory flag). Metadata signing is
a separate follow-up (see `docs/WINDOWS-SECURITY-HARDENING.md` item 2).

### Signing helper (ready for the provisioned certificate)

`scripts/sign_windows_artifacts.ps1` signs unsigned release files with a code-signing
certificate installed in the signing account or on a hardware token. It takes the
certificate's **SHA-256 fingerprint over DER bytes**, signs with SHA-256 and an RFC
3161 timestamp, refuses to overwrite an existing signature, requires Windows to
report `Valid` from that exact certificate, and emits a JSON receipt with the
post-signing byte count and SHA-256 of every file. It never reads or exports the
private key.

Order matters because the integrity manifest hashes installed files:

1. Build the unsigned bundle and updater.
2. Sign `dist\CAUnpacker\CAUnpacker.exe`, `dist\CAUnpacker\CAUnpackerUpdater.exe`
   and `dist\CAUnpackerUpdater.exe` with
   `powershell -File scripts\sign_windows_artifacts.ps1 -CertificateSha256 <64-hex> -Paths <files...>`.
3. Run `scripts\build_manifest.py` over `dist\CAUnpacker` (or sign the manifest with
   the provisioned Ed25519 key once that trust anchor is pinned).
4. Build the installer.
5. Sign `dist\CAUnpacker-Setup.exe` with the same helper and `-OutputReceipt`.
6. Use the receipt's post-signing SHA-256 and byte count in the acceptance record
   and release dashboard — never an unsigned candidate checksum.

A throwaway self-signed test certificate is refused unless Windows trusts its chain,
so the helper cannot quietly accept an unapproved publisher on a real machine.

## 3. What is deliberately not required

- No certificate for the desktop app's own code page or the support assistant.
- No public CA for the integrity key: it is not a TLS identity.
- No new Supabase secret for integrity checks; verification is local and
  offline by design.

## 4. Evidence to keep after provisioning

1. Public key hex and key id, in the release record (not the private key).
2. Certificate SHA-256 fingerprint and its expiry date.
3. A signed installer's checksum.
4. Screenshots or logs of: clean install starting, tampered copy refused,
   unsigned installer refused by the update helper.
