# Application file-integrity protection — design

Status: **implemented in code on `darshan-branch`, not yet production-ready.**
It awaits a provisioned signing key, a real signed installer run on a clean
Windows machine, and independent validation of the signing chain. Evidence for
each claim is in `docs/INTEGRITY-VERIFICATION-EVIDENCE.md`. Repository state:
`darshan-branch` @ `34aedc1` plus the integrity change set.

## 1. Problem being solved

ANTARDOC ships as a PyInstaller *onedir* bundle (`dist/CAUnpacker/*` installed
to `{app}` by `installer/ca-unpacker.iss`). Today the app locates its bundled
files but never checks them. If one mandatory file is missing, replaced or
altered, the app starts anyway and processes client documents with code nobody
vouched for. Today there is exactly one build-receipt style control (update
installer checksum + publisher pin) and nothing for the installed program
itself.

## 2. What gets verified (classification)

Inventories are built from the *built bundle*, never from the install folder,
so runtime clutter cannot become "mandatory".

| Category | Examples | Missing/altered behaviour |
|---|---|---|
| 1. Mandatory security-critical | `CAUnpacker.exe`, `_internal` Python modules, DLLs, pinned parser and OCR binaries, bundled UI assets, `apps/config.json` equivalents | Hard security response (section 5) |
| 2. Optional application files | Unused locale data, optional viewer helpers | Warning only; app continues |
| 3. Logs, caches, temp | `%LOCALAPPDATA%\CAUnpacker\app.log`, library caches, update staging | Never inventoried |
| 4. Generated reports and customer documents | `library/`, `packs/`, exported workbooks, retained PDFs | Never inventoried, never hashed at startup |
| 5. Version-dependent | Files whose presence depends on build flags or Python minor version | Listed in the manifest for that build only; a manifest for another app version is refused, not partially applied |

Rules: paths are relative, forward-slash normalised, case-folded for comparison
only; symlinks/reparse points refused; the inventory must contain an explicit
minimum count per category (so a manifest cannot silently shrink to three
files).

## 3. Manifest and signature

- `integrity/manifest.json`: `{schema: 1, app_version, generated_at, key_id, files: [{path, sha256, size, category}]}`, sorted by path.
- `integrity/manifest.sig`: detached Ed25519 signature over the exact manifest bytes.
- Trust anchor: `TRUSTED_MANIFEST_KEYS: {key_id: <32-byte hex public key>}` as a reviewed source constant, rotated only by shipping a release.
- Build step (in `build_installer.bat` / a new `scripts/build_manifest.py`) generates the manifest from `dist\CAUnpacker`, signs it offline, and fails the build if the manifest is empty, unsigned or still contains placeholders.
- The **private key never enters the repo, the build machine's app bundle, Supabase or any customer machine.** It is held by the release owner (Ben) on an offline/HSM-backed store.

## 4. When verification runs

1. **Startup (frozen builds only), on a background thread.** Signature first,
   then hashes of Category 1 files, then the minimum-count check. Measured at
   25–27 s for a 1.17 GB / 8,923-file bundle, so the window opens immediately
   and the check runs alongside it.
2. **Document entry points wait for the result.** `start_dump`,
   `run_reconciliation`, `start_recon_run` and `restore_pack_version` refuse to
   run until the check has finished and passed. This is the gate that matters:
   a failed check cannot process client documents.
3. **Before an update is installed** — implemented: `UpdateController` forces a
   synchronous runtime re-check of the running install before handing any
   installer to the helper (existing checksum + publisher path still apply).
4. **Runtime re-check before the first document action/pack export of a
   session** — implemented: the first integrity-gated desktop entry action
   re-hashes the installed program once per session; tampering after startup is
   refused before document work or pack export.
5. Development runs (`sys.frozen` false) are unaffected; tests run with
   fixtures.

Cost: roughly one SHA-256 pass over the installed bundle at startup. It runs
in a worker thread with a bounded timeout; a timeout is a failure, not a pass.

## 5. Security response

| Condition | Response |
|---|---|
| Missing or altered Category 1 file | Block processing, show an integrity error naming the safe relative path, write an audit entry, offer "Copy diagnostics" and "Repair" |
| Invalid or missing signature / missing manifest | Same hard block; never fall back to "no manifest = trust everything" |
| Manifest `app_version` ≠ running version | Hard block with "installation incomplete, reinstall from the approved installer" |
| Category 2 file absent | Non-blocking notice |
| Verification timeout or I/O error | Hard block, retryable |

Deliberately **not** done: deleting or "self-healing" files, phoning home,
locking the customer out permanently, or refusing to show the recovery path.
A blocked app must always offer: copy diagnostics, open the repair/reinstall
instructions, and exit cleanly. Read-only access to *existing exports* stays
available because those are customer data, not program code.

## 6. Avoiding lockout on legitimate updates

- The manifest travels with the build it describes; upgrades replace manifest,
  signature and program files in one installer transaction.
- Installer writes `{app}\integrity\manifest.json` last, so an interrupted
  upgrade fails closed with a clear reinstall message rather than a half-verified tree.
- Repair path = run the signed installer again; no customer data directories are
  touched (they live in `%LOCALAPPDATA%`).
- A staged rollout flag in config can downgrade Category 1 to "warn" **only** in
  a development build, never in a shipped one.

## 7. Key rotation, revocation, recovery

- Manifests carry `key_id`. The app accepts any key in the pinned trust map that
  is not revoked; revoked keys are removed in the next release.
- Rotation: ship a release signed by the old key that also embeds the new public
  key, then start signing with the new key. Two keys may be trusted during the
  overlap window.
- Loss of the private key does not lock customers out of their data; it stops
  *new* builds from verifying, so a new key plus a re-release is required.
- Revocation of a stolen key requires a release; document this window honestly.

## 8. Documented limits

Local integrity checks detect accidental corruption and unsophisticated
tampering. An attacker with administrator rights on the machine can patch the
verifier, the manifest or the trust anchor. Claims must therefore say
"tamper-evident", never "tamper-proof". Detection is meaningful because it turns
silent compromise into a visible, auditable event.

## 9. Tests to prove detection *and* response

In an isolated temporary copy of a synthetic bundle (never a real install):

1. One mandatory file deleted → blocked, path named, audit event written.
2. One mandatory file modified (one byte) → blocked.
3. One mandatory file replaced by a same-size different file → blocked.
4. Manifest signature invalid → blocked before hashing.
5. Manifest body edited after signing → signature check fails.
6. Manifest and signature both absent → blocked.
7. Manifest for a different app version → blocked.
8. Category 2 file removed → app continues with a notice.
9. Log/cache/temp and customer output paths present but untracked → no effect.
10. Dependency (bundled module) modified → blocked (Category 1).
11. Interrupted startup during verification → retryable, no partial trust.
12. Recovery: reinstall a clean signed bundle → verified, app runs, client data
    untouched.
13. Verification timeout → blocked, no processing.

Each test asserts the *response*, not just the hash mismatch.

## 10. Work items if approved

1. `apps/engine/integrity.py` — manifest parse, signature verify, bounded hash
   sweep, categorisation, result object with a status enum.
2. `scripts/build_manifest.py` — generate + sign at build time; called from
   `build_installer.bat`.
3. Startup gate in `apps/desktop/app.py` (frozen only) plus a UI blocker state.
4. Audit log entry and redacted diagnostics for failures.
5. Installer ordering change in `installer/ca-unpacker.iss`.
6. `apps/engine/tests/test_integrity.py` + desktop bridge tests for the blocked state.
7. Docs: update `docs/WINDOWS-SECURITY-HARDENING.md` and the coverage matrix.
8. Provision the signing key with Ben before any signed build is attempted.
