# Encrypted pack snapshots — design

Design prepared while the preview regression runs. No code changed yet.

## 1. Current behaviour (inspected)

- `safety.snapshot(folder)` copies a pack **export folder** into
  `safety/snapshots/<id>/content` with a plaintext JSON manifest listing every
  file name, size and total.
- `safety.restore_snapshot(id, target)` snapshots the live folder, swaps the
  snapshot content into place, and rolls back if the swap fails.
- Retention (`DEFAULT_RETENTION_DAYS = 30`) prunes old snapshots.
- Export folders themselves stay plaintext (approved temporary position, E-07).
  Pack writes outside the library show a one-time warning with sharing guidance
  (added 15 December 2026); internal safety snapshots never prompt.

## 2. Chosen approach

1. **Encrypt each stored content file** with the vault format already proven for
   documents (AES-GCM, key id, plaintext SHA-256 and size in the header).
2. **Encrypt the manifest** with the same key, so client file names are not
   readable from the snapshot folder. Keep a tiny plaintext sidecar naming the
   format (`format: vault-v1`, snapshot id, created time) so listing a snapshot
   does not require the key.
3. **Restore through protected staging**: decrypt the content into
   `private_staging`, verify every file hash, run the existing rollback swap
   against the staging folder, then delete the staging folder. An interrupted
   restore leaves the live pack untouched and the staging folder is removed by
   the PID-checked cleanup.
4. **Read both formats**: a snapshot with a `vault-v1` sidecar is decrypted; an
   older snapshot without it is treated as plaintext, so existing work keeps
   restoring.
5. **No in-place migration of old snapshots.** They remain plaintext until
   retention prunes them, or the user deletes them deliberately. Nothing is
   rewritten or deleted as part of this change. This needs approval; the
   alternative (encrypt-in-place) rewrites customer data with no rollback value.

## 3. Integrity and failure rules

| Case | Behaviour |
|---|---|
| Wrong key | restore refused with a plain message; live pack untouched |
| Corrupted ciphertext or hash mismatch | restore refused before the swap |
| Missing manifest | snapshot reported incomplete, not restored |
| Interrupted decryption | staging removed; live pack untouched; retry allowed |
| Interrupted swap | existing pre-restore snapshot and rollback behaviour unchanged |
| Key rotated | old snapshots stay readable through the key id in each header |
| No keyring (fresh profile without recovery) | snapshots cannot be restored; message says so; nothing deleted |

## 4. Tests (disposable data only)

1. Snapshot then restore round trip; files byte-identical.
2. Snapshot folder contains no readable `%PDF`, workbook text or client names.
3. Wrong key refused; live pack unchanged.
4. Corrupted snapshot refused before swap.
5. Interrupted decrypt leaves no staging folder and no change.
6. Interrupted restore rolls back as it does today.
7. Plaintext legacy snapshot still restores.
8. Retention still prunes by age.
9. Existing pack and reconciliation suites unchanged.
10. Full regression.

## 5. Decisions requiring approval

1. **Legacy snapshots** stay plaintext until retention removes them (proposed),
   rather than being rewritten in place.
2. Snapshot encryption is defence in depth while **exports remain plaintext**
   (a one-time warning now covers the first external pack write); encrypting
   exports remains the separate E-07 decision.
3. If a snapshot cannot be decrypted (lost key), the app must refuse restore and
   must not delete the snapshot automatically.

## 6. Scope boundary

No real customer library is migrated. No snapshot is rewritten in place in this
change. Pack contents, reconciliation results and export formats are unchanged.
