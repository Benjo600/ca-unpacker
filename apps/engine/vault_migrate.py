"""Migration engine for live library encryption (proof stage).

Not wired into the running application yet: this module proves the migration,
interruption, rollback and recovery behaviour on a disposable library before any
real customer data is touched.

Rules enforced here:
* an encrypted replacement is written to a temporary name and read back to
  verify its hash before it replaces anything;
* the journal records every state, so an interrupted run resumes;
* a database migration keeps the plaintext database as ``.premaintenance``
  until the caller deletes it after the approved checks;
* backups and recovery-key checks are the caller's prerequisite, not optional.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
from pathlib import Path

from apps.engine import catalogue, crypto, vault

JOURNAL_NAME = ".vault-journal.json"
DB_BACKUP_SUFFIX = ".premaintenance"


class MigrationError(ValueError):
    pass


def _journal_path(root: Path) -> Path:
    return Path(root) / JOURNAL_NAME


def load_journal(root: Path) -> dict:
    path = _journal_path(root)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "files": {}, "database": {}}
    if not isinstance(data, dict):
        return {"version": 1, "files": {}, "database": {}}
    data.setdefault("files", {})
    data.setdefault("database", {})
    return data


def save_journal(root: Path, journal: dict) -> None:
    path = _journal_path(root)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(journal, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temp, path)


def _verify(path: Path, expected_sha: str) -> None:
    scratch = path.with_name(path.name + ".verify")
    try:
        got = vault.decrypt_file(path, scratch)
    finally:
        try:
            scratch.unlink()
        except OSError:
            pass
    if got != expected_sha:
        raise MigrationError("The encrypted copy does not match the original.")


def migrate_file(path: Path, root: Path, *, apply: bool = True) -> dict:
    """Encrypt one library file. Returns the journal entry."""
    path = Path(path)
    if not path.is_file():
        raise MigrationError("The file is missing.")
    journal = load_journal(root)
    relative = path.relative_to(root).as_posix()
    entry = journal["files"].get(relative, {})
    if vault.is_encrypted(path):
        expected = entry.get("sha256")
        if not expected:
            raise MigrationError(
                "This file is already encrypted but the journal has no record of it; "
                "stop and restore from a backup."
            )
        if apply:
            _verify(path, expected)
        entry["state"] = "verified"
        journal["files"][relative] = entry
        save_journal(root, journal)
        return entry

    temp = path.with_name(path.name + ".enc-tmp")
    info = vault.encrypt_file(path, temp)
    _verify(temp, info["sha256"])
    entry = {
        "state": "verified" if apply else "planned",
        "sha256": info["sha256"],
        "size": info["size"],
        "key_id": info["key_id"],
    }
    if not apply:
        temp.unlink(missing_ok=True)
        return entry
    os.replace(temp, path)
    journal["files"][relative] = entry
    save_journal(root, journal)
    return entry


def restore_file(path: Path, scratch_dir: Path) -> Path:
    """Decrypt one library file into a scratch folder for use or rollback."""
    path = Path(path)
    target = Path(scratch_dir) / (path.name + ".plain")
    vault.decrypt_file(path, target)
    return target


def _table_counts(conn) -> dict[str, int]:
    names = [
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
    ]
    counts: dict[str, int] = {}
    for name in names:
        counts[name] = int(conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0])
    return counts


def _row_digest(conn, table: str) -> str:
    digest = hashlib.sha256()
    for row in conn.execute(f'SELECT * FROM "{table}"'):
        digest.update(repr(row).encode("utf-8", "replace"))
    return digest.hexdigest()


def migrate_database(path: Path, *, apply: bool = True) -> dict:
    """Export the plaintext SQLite database into an encrypted copy and verify it."""
    path = Path(path)
    if not path.is_file():
        raise MigrationError("The database is missing.")
    if catalogue.is_encrypted_database(path):
        raise MigrationError("The database is already encrypted.")
    if not catalogue.is_plaintext_sqlite(path):
        raise MigrationError("The database is not a plaintext SQLite file.")
    # Flush any WAL frames into the main file and remove plaintext sidecars
    # before the encrypted copy replaces it.
    plain_conn = sqlite3.connect(str(path))
    try:
        try:
            plain_conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            plain_conn.commit()
        except sqlite3.DatabaseError:
            pass
    finally:
        plain_conn.close()
    target = path.with_name(path.name + ".encdb")
    for stale in (target, *[target.with_name(target.name + suffix) for suffix in ("-wal", "-shm")]):
        stale.unlink(missing_ok=True)
    key_id, key = catalogue.current_key(create=True)
    quoted = catalogue.quote_key(key)

    import sqlcipher3

    enc = sqlcipher3.connect(str(target))
    try:
        enc.execute(f'PRAGMA key = "{quoted}"')
        enc.execute("ATTACH DATABASE ? AS plain KEY ''", (str(path),))
        try:
            enc.execute("SELECT sqlcipher_export('main', 'plain')")
        except Exception:
            enc.execute("SELECT sqlcipher_export('plain', 'main')")
        enc.commit()
        enc.execute("DETACH DATABASE plain")
    finally:
        enc.close()

    plain = sqlite3.connect(str(path))
    encrypted = sqlcipher3.connect(str(target))
    try:
        encrypted.execute(f'PRAGMA key = "{quoted}"')
        before = _table_counts(plain)
        after = _table_counts(encrypted)
        if before != after:
            raise MigrationError(
                f"The encrypted database has different row counts: {before} vs {after}"
            )
        for table in before:
            if _row_digest(plain, table) != _row_digest(encrypted, table):
                raise MigrationError(f"Rows in {table} changed during migration.")
    finally:
        plain.close()
        encrypted.close()

    report = {
        "tables": len(before),
        "rows": sum(before.values()),
        "target": str(target),
        "key_id": key_id,
    }
    if not apply:
        for stale in (target, *[target.with_name(target.name + suffix) for suffix in ("-wal", "-shm")]):
            stale.unlink(missing_ok=True)
        return report

    backup = path.with_name(path.name + DB_BACKUP_SUFFIX)
    moved_original = False
    if not backup.exists():
        os.replace(path, backup)
        moved_original = True
    os.replace(target, path)
    if moved_original:
        for suffix in ("-wal", "-shm"):
            sidecar = path.with_name(path.name + suffix)
            kept = backup.with_name(backup.name + suffix)
            if sidecar.exists():
                if kept.exists():
                    sidecar.unlink(missing_ok=True)
                else:
                    os.replace(sidecar, kept)
    for suffix in ("-wal", "-shm"):
        path.with_name(path.name + suffix).unlink(missing_ok=True)
    catalogue.remember_database_key(key_id)
    journal = load_journal(path.parent)
    journal["database"] = {
        "state": "encrypted",
        "plaintext_backup": backup.name,
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tables": report["tables"],
        "rows": report["rows"],
        "key_id": key_id,
    }
    save_journal(path.parent, journal)
    return report


def cleanup_plaintext(path: Path) -> bool:
    """Delete ``.premaintenance`` only when every approved check has passed."""
    path = Path(path)
    backup = path.with_name(path.name + DB_BACKUP_SUFFIX)
    journal = load_journal(path.parent)
    state = journal.get("database", {})
    if state.get("state") != "encrypted" or state.get("plaintext_backup") != backup.name:
        raise MigrationError("The journal does not permit removing the plaintext database.")
    if not backup.exists():
        return False
    backup.unlink()
    for suffix in ("-wal", "-shm"):
        backup.with_name(backup.name + suffix).unlink(missing_ok=True)
    journal["database"]["plaintext_removed"] = True
    save_journal(path.parent, journal)
    return True


__all__ = [
    "DB_BACKUP_SUFFIX",
    "JOURNAL_NAME",
    "MigrationError",
    "cleanup_plaintext",
    "load_journal",
    "migrate_database",
    "migrate_file",
    "restore_file",
    "save_journal",
]
