# Live encryption migration — design and risk plan

Design snapshot. This file started as a design only; dated proof and
implementation records are appended in sections 12–14. The original plan was
written on branch `darshan-branch`, HEAD `797ee30`; main was untouched.

## 1. What is stored today

| Item | Location | Current state |
|---|---|---|
| Imported documents | `%LOCALAPPDATA%\CAUnpacker\files\...` via `files`, `storage_key` | Plaintext copy of the original |
| Catalogue | `CAUnpacker\app.db` (SQLite, WAL) | Plaintext, including client name, GSTIN, `files.original_name`, `extracted_rows.payload_json` (all financial fields) |
| Previews and crops | `CAUnpacker\cache\previews`, `cache\crops` | Plaintext PNG/JPG of client pages |
| Pack snapshots | `CAUnpacker\packs\...` (safety snapshots) | Plaintext copies of exports |
| Exports | User-chosen folder | Plaintext by design; first external pack write shows a one-time warning |
| Backups | Chosen folder | **Already encrypted** (Phase 5) |
| Keys | `CAUnpacker\keys\library.key` | AES keyring, DPAPI-wrapped, rotation + passphrase recovery |

## 2. Goal and honest limit

Goal: a stolen disk, copied library folder or support pull yields no readable
client document, page image or catalogue row. Limit: while the app is signed in
and running, decrypted bytes exist in memory and briefly in app-private staging.
Encryption at rest is not protection against a process running as that user.

## 3. Key architecture

- Reuse the Phase 5 keyring (AES-256, DPAPI-wrapped, rotation, recovery export).
  Add `data_key_id` to every encrypted artefact so rotation is safe.
- Every file blob: magic `CAENC1` + `FILESEG1`, key id, per-file random nonce,
  segment index as AAD, plaintext length and SHA-256 inside the header so
  integrity is checked before use.
- The catalogue uses the same key id; SQLCipher derives its key from the ring.
- **Migration is blocked until a recovery export has been saved.** Losing the
  Windows profile without it means the library is unreadable. This is the main
  operational risk and must be an explicit user step, not a dialog nobody reads.

## 4. File encryption and read paths

- Encrypt on import at the point where the verified copy is written, so the
  plaintext never lands in the library.
- Reads decrypt **only** into app-private staging (`private_staging`), never
  system temp; staging is deleted after parse/preview. The parser sandbox
  already works this way.
- Keep `files.size` as the plaintext size; hash the plaintext on read to verify.
- Journal table `encryption_journal(storage_key, state, plaintext_sha256,
  key_id, updated_at)` drives a resumable migration: `pending → encrypted →
  verified → original_removed`.

## 5. Catalogue encryption

**Chosen: whole-database encryption with SQLCipher** through
`sqlcipher3-wheels`. Verified today: wheels exist for both the local Python
3.11 and the shipped Python 3.13 on Windows (`cp311`/`cp313 win_amd64`). This
keeps every existing query, index and reconciliation path unchanged, which is
the only option that does not risk silent behaviour changes.

Migration uses `sqlcipher_export()` into `app.db.enc`, verifies row counts and
spot-checked payloads, then swaps atomically. The plaintext `app.db` is kept as
`app.db.premaintenance` until two successful launches and a verified backup.
WAL and `synchronous=NORMAL` stay. Downgrade to a build without SQLCipher must
refuse with a clear message rather than open a broken file.

Fallback if the SQLCipher bundle fails on the build machine: field-level
encryption of `clients.name`, `clients.gstin`, `files.original_name`,
`extracted_rows.payload_json` with a blind index for name search. This is more
code and more behaviour change; it is the fallback, not the plan.

## 6. Previews, OCR, parsing, reconciliation, backups

- Previews/crops encrypted at write and decrypted in memory for display.
- OCR intermediates stay in private staging and are removed; nothing new on disk.
- Parsing already receives a decrypted copy in staging through the sandbox.
- Reconciliation reads `payload_json` from the DB, so it is covered by the
  database encryption; no algorithm change.
- Backups already encrypt the library; after migration they must record that the
  source was encrypted and restore must produce a working encrypted library.
- Exports remain plaintext (separate decision E-07). The one-time warning for
  the first pack written outside the library was added 15 December 2026;
  optional encrypted export remains open.

## 7. Migration sequence (resumable, reversible)

0. **Preflight**: app closed (single-writer lock), free space ≥ 1.3× library,
   encrypted backup created **and verified**, recovery export saved, manifest
   written.
1. **Files**: encrypt each blob to a temp name, decrypt-verify the hash, fsync,
   rename into place, mark `verified`, then remove the plaintext. Interruption
   at any step resumes from the journal; a plaintext original is never removed
   before its encrypted copy is verified.
2. **Derived data**: re-encrypt previews/crops; prune anything stale.
3. **Catalogue last**: export to SQLCipher, verify counts and sample rows, swap,
   keep the plaintext file aside.
4. **Post-checks**: open with the app, import one test document, build one pack,
   run one reconciliation on a copy.
5. **Cleanup**: after two clean launches, delete the plaintext DB copy and
   journal entries, then take a fresh verified backup.

**Rollback**: before step 5, `app.db.premaintenance` plus plaintext originals in
the encrypted backup restore the previous state. After step 5, rollback is from
the pre-migration backup only — which is why it is verified before anything is
touched. A failed key check puts the app in read-only "repair" mode: no writes,
clear instructions, no silent data loss.

## 8. Tests required

1. Encrypt/decrypt round trip, wrong key, tampered header, truncated segment.
2. Migration interrupted after each journal state; resume completes; no data
   loss; no duplicate rows.
3. Original removed only after verified copy; failure path keeps it.
4. Catalogue migration: row counts equal, sample payloads identical, search and
   reconciliation unchanged, WAL behaves.
5. Restart after migration; second launch; downgrade refusal.
6. Backup created before migration restores to a working encrypted library.
7. Wrong recovery key refused; correct recovery key restores on a fresh profile.
8. Unicode and 100 MB document; 400-file batch timing recorded.
9. Full regression plus the existing 1,973-test suite.

## 9. Risks

| Risk | Mitigation |
|---|---|
| Data loss mid-migration | Journal, verify-before-delete, pre-migration verified backup |
| Key loss or profile reset | Mandatory recovery export before migration |
| SQLCipher bundling in PyInstaller | Build and cold-start test on Windows before rollout; fallback design ready |
| Performance (encrypt/decrypt per file) | Measure import of 400 files; accept a stated budget |
| Support burden and downgrade | Version gate with a clear refusal message; documented recovery |
| Backup contains pre-migration key | Key is in the DPAPI keyring; recovery export is separate and required |

## 10. Decisions needed before implementation

1. Approve **SQLCipher** as the catalogue approach (or choose the field-level
   fallback).
2. Approve **mandatory recovery-key export** before migration starts.
3. Confirm the plaintext-DB retention (two clean launches) and that deleting it
   afterwards is acceptable.
4. Confirm exports stay plaintext for now, with E-07 warning work still open.
5. Confirm performance acceptance once measured on 400 files.

## 12. 400-document batch (measured, disposable)

A disposable library imported 400 generated statement files with import encryption
enabled (quota bypassed for the harness only):

| Measure | Result |
|---|---|
| Documents | 400 |
| Total size | 1.14 MB |
| Import time | 39.16 s |
| Rate | 10.2 documents/s |
| Stored rows | 400 |
| Encrypted at rest | 400 |
| Missing storage key | 0 |
| Plaintext bytes left in the library | 0 |
| Outcome | done, no duplicates, nothing blocked |

The batch is small in bytes and dominated by per-file overhead (copy, hash,
classify, encrypt, verify), so 10 documents/s is the honest number for many
small files, not a throughput claim for large ones. A separate 20 MB file round
trip measured 0.22 s earlier.

## 13. Remaining before any real-library migration

1. ~~Recovery-key screen inside the application.~~ **Done 14 December 2026** —
   Settings › Recovery key saves and restores a passphrase-wrapped key file.
2. ~~Fresh Windows profile recovery run (automated, disposable profile copy).~~ **Done 15 December 2026** — a copied library whose DPAPI-sealed key file cannot be opened on the new profile is unlocked by the recovery file; encrypted document, snapshot and backup restore, and a wrong passphrase changes nothing. A real second Windows account and Ben's visual check are still outstanding; see §14.
3. ~~Packaged Windows end-to-end verification (installer, worker, previews,
   snapshots, recovery).~~ **Done 15 December 2026** — unsigned candidate
   installer 0.11.0 installed into a disposable folder; 8,943 manifest files
   checked; packaged `--parse-worker` parsed encrypted documents; encrypted
   catalogue, pack, reconciliation, preview, encrypted snapshot, backup,
   recovery-key restore and backup restore passed; uninstall exited 0. See
   `docs/PACKAGED-VERIFICATION-EVIDENCE.md`. Signed release, Authenticode and
   clean-VM upgrade/rollback remain outstanding.
4. ~~Export warnings/protection (E-07).~~ **Done 15 December 2026** — one-time
   plaintext-export notice and acknowledgement; exports remain plaintext by
   design. Optional password-protected export remains a separate product
   decision.
5. ~~Live catalogue/library migration readiness.~~ **Done 15 December 2026**
   as opt-in readiness — SQLCipher runtime, recovery/rotation lookup, migration
   with plaintext WAL handling, encrypted schema backups and reconciliation/
   export proof are covered on disposable libraries. No real customer library
   was migrated.
6. Phase 6 final security verification — automated verification complete;
   human/staging/signing gates remain listed in `docs/TASK-QUEUE.json`.

## 14. Proof results — disposable dataset, 14 December 2026

Run on a throwaway library under a temporary `LOCALAPPDATA`, using the
repository's synthetic documents. **No customer library was touched and the
migration is not wired into import, parse, preview or export yet.**

`apps/engine/tests/test_vault_migration.py` — 10 tests, all passing:

| Proof | Result |
|---|---|
| File encrypt → verify → replace → restore | plaintext restored byte-identical |
| Failure during verification | original left untouched, no half-replaced file |
| Interrupted run with a leftover temp file | resumed, temp replaced cleanly |
| Re-running on an encrypted file | re-verified from the journal, no double work |
| Different keyring | decryption refused |
| Recovery export | verified without writing; wrong passphrase refused |
| Database migration | 3 tables / 15 rows, counts and row digests equal; plaintext SQLite cannot open the result |
| Plaintext cleanup | refused without a journal record; allowed after parity |
| 20 MB file round trip | **0.22 s** (~90 MB/s) |
| 8 small documents encrypted + verified | **0.27 s** (~30 docs/s, per-file overhead dominant) |

Command-line gate (`scripts/migrate_library.py`) on the same disposable library:
a verified backup plus a verified recovery key allowed a dry run that listed the
file and changed nothing; a wrong passphrase stopped before any change.

### What is deliberately not done yet

1. **A real second Windows account recovery run** has still not been performed.
   The automated fresh-profile run on a disposable copied library passes (see
   below); it simulates the reset profile with an unreadable copied key file.
2. **Packaged application workflow** has not been demonstrated end to end.

### Recovery-key screen (implemented, tests passing)

`apps/engine/recovery_key.py` owns the file flow and the Settings screen calls it
through four bridge methods. The export is written through a temporary file,
read back and verified before it is reported as saved. A restore first proves
the passphrase and reports what it will do; key material never crosses the
bridge and the passphrase is never stored.

- A missing or unreadable keyring (the fresh-profile case) is replaced by the
  export. A readable keyring from the same library is merged, so a later
  rotation key survives an older restore and the current key is not downgraded.
- A different library (the same key id with different bytes) is refused unless
  the screen's explicit replacement confirmation is ticked.
- Files over 1 MB, empty files, damaged files and wrong passphrases are refused
  with a plain message.
- Saving inside the app's library returns a warning, because a reset can remove
  both copies.
- The Settings line shows the last save or restore and whether the saved file is
  still at that location.

Evidence: 10 engine tests (`test_recovery_key.py`), 9 bridge tests
(`test_recovery_api.py`) and the UI script test (`recovery.test.js`). No
customer library was used; all libraries were disposable. The window itself is
awaiting Ben's visual confirmation on a Windows PC.

### Fresh-profile recovery run (automated, 15 December 2026)

`apps/engine/tests/test_fresh_profile_recovery.py` adds 2 tests on disposable
data only (temporary profile folders, synthetic invoice, no real profile or
customer library):

| Step | Result |
|---|---|
| Source profile | encrypted import parsed; rotated k1 → k2; encrypted snapshot and backup created; recovery file saved outside the library |
| Copied library on a fresh profile | whole library folder copied; copied DPAPI-sealed key file replaced with an unreadable blob so the new profile must recover |
| Before recovery | status reports the keyring unreadable; encrypted document and snapshot cannot be opened; a wrong passphrase is refused and neither the key file nor the library is changed; no staging folder is left behind |
| Correct recovery file | check writes nothing; restore replaces the unreadable keyring with k1 and k2; status reports the restore and source file |
| After recovery | encrypted document decrypts and parses through the normal pipeline; encrypted snapshot restores byte-identical; encrypted backup verifies and restores; a second launch reloads the sealed keyring |

Still open: a real second Windows account recovery run and Ben's visual
confirmation of the Recovery key screen.

### Integration progress (same day, after the proof)

- Import can encrypt each verified copy when
  `CA_UNPACKER_ENCRYPT_IMPORTS=1`; a failure to encrypt fails that file rather
  than storing unverified bytes. Off by default.
- Parsing reads through `vault_access.readable`: an encrypted file is decrypted
  into app-private staging for the operation and removed afterwards; a
  plaintext file passes through. Tests prove an encrypted invoice parses through
  the normal dispatch and the stored ciphertext is unchanged by reading.
- Preview, snapshots, UI recovery, batch timing and packaged proof remain open.

### Encrypted previews (verified)

`preview_file` loads the record, decrypts an encrypted source into app-private
staging with its original suffix, renders, and removes the copy on success,
failure or an interrupted render. Nine tests cover PDF, image, spreadsheet and
JSON previews from encrypted sources, plaintext compatibility, wrong-key
refusal, corrupted ciphertext, no staging leftovers and an interrupted render.
No preview writes into the customer library.

### Import-level encryption (verified)

Three tests on a disposable library: an imported copy is encrypted (no `%PDF`
in the first bytes), the parse then succeeds with at least one row, and the
source file the customer chose is unchanged; a simulated encryption failure
leaves nothing in the library and does not damage the source; a second failure
check confirms no plaintext bytes are left behind. The import path now removes
its plaintext copy when encryption fails.

A packaging check exposed a real bug in this path: classification ran after the
library copy was encrypted, so PDF/XML types could fall to "unknown" when import
encryption was on. `dump.py` now classifies a short-lived decrypted copy in
app-private staging; `test_import_encryption.py` asserts the detected kind,
parsed row count and purchase output rather than only counting Needs_Review
rows.

### Catalogue encryption readiness (15 December 2026)

- `CA_UNPACKER_ENCRYPT_CATALOGUE=1` creates a new SQLCipher catalogue through
  the existing DPAPI keyring; existing encrypted catalogues open automatically
  even without the flag, and plaintext libraries keep opening unchanged.
- Key rotation remains readable because the catalogue key id is recorded in
  settings and opening tries the keyring keys in order. A missing or unreadable
  keyring refuses instead of creating a new key over encrypted data.
- `scripts/migrate_library.py` verifies the encrypted backup and recovery key,
  holds the single-writer library lock, encrypts files, encrypts the catalogue
  with row-count and row-digest parity, moves plaintext WAL sidecars with the
  `.premaintenance` copy and can remove the plaintext copy only with the
  explicit flag. No real customer library was migrated.
- `test_catalogue_encryption.py` (4 tests) proves encrypted create/read,
  reconciliation and PDF/Excel export, encrypted backup/restore with recovery
  key on a copied profile, refusal without replacement when the keyring is
  unreadable, and plaintext migration plus rotation, encrypted schema backup and
  cleanup.
- `docs/PACKAGED-VERIFICATION-EVIDENCE.md` records the unsigned packaged
  installer run covering encrypted import and catalogue through recovery and
  uninstall.


