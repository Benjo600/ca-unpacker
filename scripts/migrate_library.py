"""Migrate a CA Unpacker library to encryption. Dry run unless --apply.

Safety gates, all required before anything is written:
  1. An encrypted backup that verifies.
  2. A recovery export that opens with the supplied passphrase and contains the
     current key. The passphrase is read from an environment variable named by
     --passphrase-env, never from the command line, and is never printed.
  3. A journal written beside the library.

Deleting the plaintext database needs --allow-plaintext-delete *and* an
encrypted database whose row counts and row digests match, which the migration
has already verified.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from apps.engine import backup, crypto, library, vault_migrate  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True, help="verified encrypted backup file")
    parser.add_argument("--recovery-file", required=True, help="exported recovery key")
    parser.add_argument("--passphrase-env", default="CA_RECOVERY_PASSPHRASE",
                        help="environment variable holding the recovery passphrase")
    parser.add_argument("--apply", action="store_true", help="write changes")
    parser.add_argument("--allow-plaintext-delete", action="store_true")
    args = parser.parse_args(argv)

    passphrase = os.environ.get(args.passphrase_env, "")
    if not passphrase:
        print(f"No passphrase in {args.passphrase_env}; nothing was changed.", file=sys.stderr)
        return 2

    try:
        crypto.verify_recovery(
            passphrase, Path(args.recovery_file).read_bytes()
        )
    except crypto.CryptoError as exc:
        print(f"Recovery check failed: {exc}", file=sys.stderr)
        return 3
    try:
        manifest = backup.verify_backup(Path(args.backup))
    except backup.BackupError as exc:
        print(f"Backup check failed: {exc}", file=sys.stderr)
        return 4
    print(f"Recovery key verified. Backup verified: {len(manifest['files'])} files.")

    root = library.get_library_path()
    try:
        library.acquire_library_lock()
    except ValueError as exc:
        print(f"Migration stopped before any change: {exc}", file=sys.stderr)
        return 5
    try:
        journal = vault_migrate.load_journal(root)
        paths = sorted((root / "files").rglob("*"))
        for path in paths:
            if path.is_file() and not path.name.endswith((".enc-tmp", ".verify")):
                entry = vault_migrate.migrate_file(path, root, apply=args.apply)
                if not args.apply:
                    print(f"would encrypt {path.relative_to(root)} ({entry['size']} bytes)")
        if not args.apply:
            print("Dry run only. Nothing was changed.")
            return 0

        db = library.get_db_path()
        report = vault_migrate.migrate_database(db, apply=True)
        print(f"Database migrated: {report['rows']} rows across {report['tables']} tables.")
        print(f"Plaintext kept as {db.name}{vault_migrate.DB_BACKUP_SUFFIX}.")

        if args.allow_plaintext_delete:
            # All approved checks are the caller's: backup verified above, row
            # parity verified inside migrate_database, recovery verified above.
            removed = vault_migrate.cleanup_plaintext(db)
            print(f"Plaintext database removed: {removed}.")
        journal = vault_migrate.load_journal(root)
        print(f"Journal records {len(journal['files'])} files.")
        return 0
    finally:
        library.release_library_lock()


if __name__ == "__main__":
    raise SystemExit(main())
