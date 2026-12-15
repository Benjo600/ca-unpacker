# Phase 5 audit — encryption and customer data protection

Audit only. No code was changed. Branch `darshan-branch`, HEAD `3c668a4`
(verified on origin). Scope: encryption at rest, key storage and rotation,
temporary files, customer document isolation, backups and recovery, export
protection, and memory/temp cleanup.

## 1. What is already protected (preserve, do not rebuild)

| Control | Evidence |
|---|---|
| Session tokens at rest | Current-user DPAPI on Windows (`auth.py`, `windows_secrets.py`); no token on disk when "keep me signed in" is off |
| Pending sign-in handoff | DPAPI-encrypted in `app.py` |
| Archive, raster and workbook intermediates | App-private staging inside the library with per-run folders, mode 0700, PID-checked stale cleanup (`private_staging.py`) |
| Client data deletion | "Delete everything" removes the library folder and clears passwords, OCR cache and the DB handle (`wipe.py`) |
| Archive expansion | Entry, member and total size caps; safe names; fresh folder per run (`archives.py`) |
| Parser isolation | Per-document child process with time, memory and result caps (`parse_sandbox.py`) |
| Update and integrity | Signed publisher check, checksum, signed application manifest |
| Logs | Passwords redacted; security log hashed and redacted |

## 2. Findings

### E-01 Customer documents are stored unencrypted at rest — High

**Evidence.** Imported documents are copied byte-for-byte into the library with
`shutil.copy2` (`dump.copy_verified`). The catalogue (`app.db`, SQLite), pack
snapshots (`safety.snapshot`) and rendered previews are also plaintext. Nothing
in the library folder is encrypted.

**Scenario.** A stolen or resold laptop, a shared Windows profile, a copied
library folder or a support bundle exposes complete client invoices and
statements. The app's own login does not protect them: anyone with the Windows
account can read the folder.

**Fix (product decision required).** Either (a) require and verify BitLocker/EFS
as a deployment control and document it, or (b) encrypt the document store and
SQLite with a key protected by DPAPI (per-user) or a user passphrase, with a
migration for existing libraries. (b) is a substantial change and must not be
rushed.

**Tests required.** Existing library still readable after migration; encrypted
file bytes contain no plaintext; wrong key/passphrase denied; key rotation;
backup/restore; search and preview still work; wipe still deletes everything.

**External.** Cryptographic choice and dependency (e.g. SQLCipher binding) or an
explicit policy decision. Needs Ben.

### E-02 Parser sandbox writes the PDF password to system temp — Medium

**Evidence.** `parse_sandbox.isolated_dispatch` creates `tempfile.mkdtemp()` in
the system temp folder and writes `request.json`, which includes the file
password. The folder is removed on normal exit; a crash or power loss leaves it,
and no stale-cleanup covers `caunpacker-parse-*`. Every other intermediate uses
app-private staging.

**Scenario.** A colleague or forensic recovery of `%TEMP%` finds a password to a
client's protected statement, and possibly the document path.

**Fix.** Put the sandbox folder under `private_staging` (purpose `archive` or a
new `parse` purpose), DPAPI-protect the password field or pass it over stdin,
and extend PID-checked stale cleanup to abandoned parse folders.

**Tests.** Killing the worker leaves no plaintext password anywhere; abandoned
folders are pruned; normal parsing still receives the password; environment
whitelist unchanged.

**External.** None.

### E-03 OCR row re-read uses system temp — Medium

**Evidence.** `ocr.py:741` creates `tempfile.TemporaryDirectory(prefix=
"caunpacker_row_reread_")` outside private staging, while the other OCR paths
use `private_staging`. Client page images or text can survive a crash there.

**Fix.** Move to `private_staging` and rely on the existing stale cleanup.

**Tests.** Crash leaves nothing in `%TEMP%`; normal re-read unchanged; cleanup
removes stale folders.

**External.** None.

### E-04 Non-Windows token fallback is obfuscation, not encryption — Low

**Evidence.** `auth._fernet` derives the key from a salt stored beside the
ciphertext plus a device fingerprint. On Windows, DPAPI is used, so this path is
development-only; the shipped product is Windows.

**Fix.** Refuse to persist tokens on platforms without DPAPI, or derive the key
from an OS keychain. Document the limitation.

**Tests.** On a non-Windows platform, saving a session with DPAPI unavailable
either refuses or uses a keychain; no silently weak storage.

**External.** None for Windows.

### E-05 Deletion is not secure erase — Low to Medium

**Evidence.** `library.delete_library_folder` uses `shutil.rmtree`; imported
files are deleted, not overwritten.

**Scenario.** A machine resold or returned with the disk intact; file recovery
tools reconstruct client documents.

**Fix.** Overwrite regular files before unlink where feasible, and document that
SSDs, copy-on-write filesystems and snapshots defeat software overwrite —
BitLocker plus disk destruction is the real control.

**Tests.** Wipe removes files; overwrite attempted only for regular files;
failure tolerated; documentation states SSD limits.

**External.** None.

### E-06 No local backup or restore for library and database — Medium

**Evidence.** Snapshots cover generated export folders only (`safety.py`,
retention default 30 days). There is no backup of `app.db` or the retained
originals, and no restore path for them.

**Scenario.** Disk corruption or an accidental library deletion loses the
catalogue and every retained source; the pack snapshots do not restore them.

**Fix.** Document a supported backup (copy the library folder while the app is
closed, with a hash manifest), and add a verified restore test. An automatic
backup is a separate decision.

**Tests.** Backup manifest verifies; restore into an empty profile yields the
same clients, periods and files; restore refuses a modified or partial backup.

**External.** None.

### E-07 Exports are plaintext and carry client identity — Medium

**Evidence.** Client packs, reconciliation reports and previews are written as
plain Excel/PDF into the user's chosen folder. Cover sheets carry client name,
GSTIN and period.

**Scenario.** A pack is emailed or placed on a shared drive; anyone with the
file has the client's data, with no warning at the point of export.

**Fix (product decision).** At minimum, a one-time, explicit warning the first
time a pack is written outside the library, and guidance for sharing. Optional
password-protected export is a separate feature with a real dependency (most
Python libraries can decrypt Office files but not encrypt them reliably), so it
must not be promised before it is proven.

**Tests.** Warning shown once per profile and not again until acknowledged;
existing export contents unchanged; no silent format change.

**Implementation record (15 December 2026).** The minimum warning is in place
for pack writes to a user-chosen folder outside the library: imports, rebuilds,
file removal, duplicate cleanup and pack restore. The notice is per library
profile, cancelling does not acknowledge it, and internal snapshots/cache are
not gated. Pack contents are untouched. Optional encrypted export is still a
separate product decision.

**External.** Encryption library/product decision for optional protected
exports.

### E-08 File passwords stay in memory until "delete everything" — Low

**Evidence.** `pdf_passwords` keeps passwords in a module dictionary; only
`wipe_all` clears them. Logout does not clear them.

**Fix.** Clear the password map on logout and on library switch; keep redaction
behaviour.

**Tests.** Logout clears stored passwords; parsing after logout asks again;
redaction still works.

**External.** None.

### E-09 Preview and crop caches have no age limit — Low

**Evidence.** `legacy_preview_cache.purge_previews` deletes by file id when a
file is removed; nothing prunes by age. Rendered pages of client documents can
remain under the library cache long after a period is closed.

**Fix.** Add age-based pruning aligned with the snapshot-retention setting, and
include the cache in the documented retention policy.

**Tests.** Old previews pruned; recent ones kept; a removed file's previews
deleted immediately.

**External.** None.

### E-10 Key rotation is not supported for `auth_salt` — Low

**Evidence.** The salt is generated once and stored in settings; there is no
rotation or re-encryption path. On Windows the salt is not the token key
(DPAPI is), so impact is limited.

**Fix.** Document that rotating the salt signs everyone out, and provide a
supported "sign out all devices and re-key" action if rotation is required.

**Tests.** Rotation invalidates old ciphertext and forces sign-in; no crash on
old data.

**External.** None.

## 3. Recommended order

1. E-02 and E-03 — small, local, removes plaintext passwords and client content
   from `%TEMP%`.
2. E-06 — backup and restore documentation plus a verified restore test.
3. E-08, E-09 — cleanup and retention.
4. E-01 and E-07 — need a product decision (Ben) because they change how data is
   stored or exported.
5. E-04, E-05, E-10 — documentation and hardening.

No Tandem task will be marked complete until the corresponding fix and its tests
are verified.

## 4. Implementation record — 14 December 2026

| ID | Status | What changed |
|---|---|---|
| E-02 | Fixed | Sandbox work folder moved into app-private staging (`parse` purpose); the password is sealed with Windows DPAPI before it is written and opened only inside the worker. A crash leaves no readable password. |
| E-03 | Fixed | OCR row re-read uses private staging instead of the system temp folder. |
| E-06 | Fixed (module) | `apps/engine/backup.py`: encrypted, segmented backup of the library with a SHA-256 manifest; `verify_backup` checks every hash; `restore_backup` refuses unsafe paths, wrong sizes, hash mismatches and a non-empty destination unless overwrite is explicit. No UI button yet. |
| E-08 | Fixed | Logout clears all held document passwords. |
| E-09 | Fixed | Previews and crops older than the snapshot-retention window are pruned at startup. |
| E-01 | **Partially addressed — live documents and catalogue are still not encrypted** | Encrypted backups and key management are in place, but imported documents and the SQLite catalogue remain plaintext at rest. Encrypting them needs a migration across storage, parse, preview and reconciliation paths; doing that without a verified migration risks the data the instruction says must not be lost. Explicitly **not** claimed as done. |
| E-07 | Fixed (minimum warning; optional encrypted export open) | The first pack write to a chosen folder outside the app library now stops before writing and returns `export_warning_required`. The desktop shows a one-time notice that the pack is unencrypted and carries client name, GSTIN and period, with sharing guidance. Accepting stores `export_warning_acknowledged` in that library profile and replays the action; cancelling writes nothing and asks again until accepted. Default in-library packs, internal safety snapshots and cache files never prompt. Workbook bytes and formats are unchanged. Covered by `test_export_warning.py`, `test_export_warning_api.py` and `export-warning.test.js`. Optional password-protected export remains a separate decision. |
| E-04, E-05, E-10 | Documented | Non-Windows fallback, secure-erase limits, and salt rotation are recorded; no code change. |

Key management delivered with E-06: AES-256 keys in a DPAPI-wrapped keyring,
rotation that keeps old archives readable, and a passphrase recovery export and
import. Covered by 10 tests (round trip, wrong key, rotation, recovery, backup
restore, tamper refusal, unsafe path).

The recovery export is now available in the application: Settings › Recovery key
saves a verified `.carecovery` file, checks one without writing, and restores it
over an unreadable keyring. A same-library restore merges keys so rotation is not
undone; a different library is refused until the user confirms the replacement.
Covered by 10 engine, 9 bridge and 1 UI tests; a real second Windows profile run
is still outstanding.

