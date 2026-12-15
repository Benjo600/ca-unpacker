# Integrity verification evidence — 14 December 2026

Scope: the file-integrity feature on `darshan-branch`. This is an internal
verification record, not independent certification. **Production-ready claim:
not made.** The signing chain has not been independently validated and no
release key is provisioned.

## 1. What the review checked

| Review question | Result | How it was proven |
|---|---|---|
| Can the manifest be replaced without detection? | Yes, replacement is detected | A manifest signed by any key not pinned in source is refused (`SIGNATURE_INVALID`), even when internally consistent. A whole `integrity` folder swap is refused as missing/absent. |
| Can the manifest be modified without detection? | Yes | Editing one path after signing invalidates the signature; a truncated signature, a mismatched signature/manifest pair, and a truncated manifest all fail closed before any file is hashed. |
| Can an older signed manifest hide new tampering? | No | Restoring a genuinely signed older manifest over changed files still reports `FILE_MODIFIED`. |
| Can an unsigned or plan-text manifest be trusted? | No | With a pinned key, a missing signature is `SIGNATURE_MISSING` and blocks; with no pinned key the result is `UNCONFIGURED`, which is recorded but not treated as verified. The build script refuses to produce an unsigned bundle once a key is pinned. |
| Is the public key securely pinned? | Pinned in reviewed source, not yet provisioned | `TRUSTED_MANIFEST_KEYS` maps a key id to 64 hex characters. An unknown key id is refused even with a valid signature; a malformed pinned value verifies nothing. The private half never appears in the manifest, the bundle or logs (asserted). |
| Legitimate upgrade | Passes | A rebuilt, re-signed manifest for the new version verifies under the new version. |
| Interrupted installation | Fails closed | New files with an old manifest, a new manifest with an old signature, and a truncated manifest each block with a clear status. |
| Rollback | Clean when done as a release, refused when mixed | Program files, manifest and signature rolled back together verify under the old version; the newer app refuses an older tree with `VERSION_MISMATCH` and a reinstall message. |
| Customer documents and user data | Never touched | A blocked check leaves library, database, pack and export bytes unchanged; reinstalling rewrites only program files; customer paths are excluded from the inventory by rule, not by luck. |
| Clean installation | See section 3 | Performed on a real PyInstaller bundle built from this tree. |

## 2. Automated evidence

- `apps/engine/tests/test_integrity.py` — 52 tests: clean install, missing,
  modified and replaced mandatory files, optional-file absence, signature
  attacks, traversal/absolute/duplicate paths, shrink guard, timeout, upgrade,
  rollback, customer-data safety, build-script refusal.
- `apps/desktop/tests/test_integrity_gate.py` — 10 tests: development skip,
  clean start, tamper block with advice, missing manifest, unprovisioned key,
  version mismatch, and the background result gating document work.
- `apps/engine/tests/test_release_security_contracts.py` — 10 tests: gate wiring
  before engine work, no environment bypass, build ordering, installer ordering,
  CI scanning and pinned actions, no service-role key in the shipped config.

Counts below are the actual run for this change set, reported as produced.

## 3. Clean-installation check

A real PyInstaller onedir bundle was built from this tree on 14 December 2026
(`CAUnpacker.spec`, PyInstaller 6.22.3) and verified with a **throwaway local
key** — not a release key, and not added to source.

| Step | Result |
|---|---|
| Bundle size | 8,923 files, 1,166.7 MB |
| Manifest generation + signing | 175 s (build-time only) |
| Clean verification | `ok`, 8,923 files checked, **27.3 s** |
| One byte appended to `CAUnpacker.exe` | `file_modified`, blocked, 22.7 s |
| Mandatory module deleted | `file_missing`, blocked, 27.0 s |
| Both restored | `ok`, 8,923 files |
| Manifest signed for another version | `version_mismatch`, blocked in 0.09 s |
| Customer-like folder placed inside the bundle | excluded from the inventory; bytes unchanged |

**Consequence found by this check:** 25–27 seconds per verification is far too
long to hold the window closed. Verification therefore runs on a background
thread at startup, and the document entry points (`start_dump`,
`run_reconciliation`, `start_recon_run`, `restore_pack_version`) refuse to run
until it finishes and passes. A refused attempt shows the repair message; the
app itself stays open so exports and existing data remain reachable.

## 4. Limitations that remain

1. Independent validation of the signing and verification chain has **not**
   happened. Until it does, this is an internal control, not a certified one.
2. A local administrator can patch the verifier itself. The control is
   tamper-evident, not tamper-proof.
3. Startup verification is now backed by a runtime re-check: once per session
   before the first integrity-gated document action/pack export, and forced
   before every update install. Tests cover tampering after a clean startup and
   an update refused when the forced re-check fails. This remains tamper-evident
   (a local administrator can still patch the verifier), not tamper-proof.
4. The manifest is not bound to the machine or to a monotonic release counter,
   so an attacker with the release key could sign an older, smaller file list.
   Mitigations: key custody, mandatory-entry minimum, and version matching.
5. Rollback protection is by version equality, not by a stored highest-seen
   version.
