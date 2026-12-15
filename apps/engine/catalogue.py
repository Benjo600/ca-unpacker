"""Runtime support for an encrypted SQLCipher catalogue (``app.db``).

Encrypted documents, previews, snapshots and backups were already protected.
This module extends the same keyring to the SQLite catalogue through
``sqlcipher3`` (SQLCipher 4) without changing ordinary SQLAlchemy queries.

Key lookup is explicit: newer libraries record the key id used for the
catalogue in settings (``catalogue_key_id``); opening also tries the other keys
in the keyring so a key rotation does not lock the catalogue out. On a fresh
profile the DPAPI-wrapped keyring must first be restored from the recovery key;
a missing keyring refuses rather than inventing a new key over existing data.

Opt-in for new libraries: ``CA_UNPACKER_ENCRYPT_CATALOGUE=1``. Existing
plaintext libraries keep opening as plaintext until the approved migration
command encrypts them; downgrading to a build without SQLCipher fails closed.
"""

from __future__ import annotations

import os
from pathlib import Path

from apps.engine import crypto
from apps.engine.settings import load_settings, save_settings

PLAINTEXT_HEADER = b"SQLite format 3\x00"
CATALOGUE_KEY_SETTING = "catalogue_key_id"
_ENCRYPT_ENV = "CA_UNPACKER_ENCRYPT_CATALOGUE"


class CatalogueError(crypto.CryptoError):
    """The encrypted catalogue could not be opened or protected."""


def encrypt_new_enabled() -> bool:
    return os.environ.get(_ENCRYPT_ENV, "").strip().lower() in {
        "1", "on", "true", "yes",
    }


def is_plaintext_sqlite(path: str | Path) -> bool:
    target = Path(path)
    try:
        with open(target, "rb") as handle:
            return handle.read(len(PLAINTEXT_HEADER)) == PLAINTEXT_HEADER
    except OSError:
        return False


def is_encrypted_database(path: str | Path) -> bool:
    target = Path(path)
    try:
        return target.is_file() and target.stat().st_size > 0 and not is_plaintext_sqlite(target)
    except OSError:
        return False


def _require_sqlcipher():
    try:
        import sqlcipher3  # type: ignore
    except ImportError:
        raise CatalogueError(
            "This build cannot open the encrypted catalogue because its database "
            "encryption component is missing. Reinstall the approved build."
        ) from None
    return sqlcipher3


def quote_key(key_hex: str) -> str:
    raw = str(key_hex or "").strip()
    try:
        value = bytes.fromhex(raw)
    except ValueError:
        raise CatalogueError("The stored catalogue key is not valid.") from None
    if len(value) != crypto.KEY_BYTES:
        raise CatalogueError("The stored catalogue key is the wrong length.")
    return f"x'{value.hex()}'"


def current_key(*, create: bool = True) -> tuple[str, str]:
    """Return ``(key_id, key_hex)`` for the current keyring key."""
    rings = crypto.keyring(create=create)
    key_id = rings["current"]
    return key_id, crypto._key_bytes(rings, key_id).hex()


def remember_database_key(key_id: str) -> None:
    if not key_id:
        return
    try:
        save_settings({CATALOGUE_KEY_SETTING: str(key_id)})
    except OSError:
        pass  # lookup can still fall back to the current keyring key


def preferred_key_id() -> str:
    value = load_settings().get(CATALOGUE_KEY_SETTING)
    return value if isinstance(value, str) else ""


def _key_opens(path: Path, key_hex: str) -> bool:
    sqlcipher3 = _require_sqlcipher()
    try:
        connection = sqlcipher3.connect(str(path), timeout=5)
    except Exception:
        return False
    try:
        connection.execute(f'PRAGMA key = "{quote_key(key_hex)}"')
        row = connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return bool(row is not None)
    except Exception:
        return False
    finally:
        try:
            connection.close()
        except Exception:
            pass


def resolve_key_for_database(path: str | Path) -> tuple[str, str]:
    """Find the key in this PC's keyring that opens an encrypted catalogue."""
    target = Path(path)
    if not is_encrypted_database(target):
        raise CatalogueError("That catalogue is not encrypted.")
    rings = crypto.keyring(create=False)
    ordered: list[str] = []
    preferred = preferred_key_id()
    if preferred in rings["keys"]:
        ordered.append(preferred)
    if rings["current"] not in ordered:
        ordered.append(rings["current"])
    for key_id in sorted(rings["keys"]):
        if key_id not in ordered:
            ordered.append(key_id)
    for key_id in ordered:
        key_hex = crypto._key_bytes(rings, key_id).hex()
        if _key_opens(target, key_hex):
            if preferred != key_id:
                remember_database_key(key_id)
            return key_id, key_hex
    raise CatalogueError(
        "The encrypted catalogue could not be opened with this PC's key. "
        "Restore the matching recovery key to regain access."
    )


def sqlalchemy_creator(path: str | Path, key_hex: str):
    """Return a DBAPI creator for SQLAlchemy using SQLCipher with *key_hex*."""
    target = Path(path)
    quoted = quote_key(key_hex)

    def connect():
        sqlcipher3 = _require_sqlcipher()
        connection = sqlcipher3.connect(
            str(target), timeout=30, check_same_thread=False
        )
        try:
            connection.execute(f'PRAGMA key = "{quoted}"')
            connection.execute("SELECT count(*) FROM sqlite_master").fetchone()
        except Exception:
            try:
                connection.close()
            except Exception:
                pass
            raise CatalogueError(
                "The encrypted catalogue could not be opened with this PC's key. "
                "Restore the matching recovery key to regain access."
            ) from None
        return connection

    return connect


__all__ = [
    "CATALOGUE_KEY_SETTING",
    "CatalogueError",
    "PLAINTEXT_HEADER",
    "current_key",
    "encrypt_new_enabled",
    "is_encrypted_database",
    "is_plaintext_sqlite",
    "preferred_key_id",
    "quote_key",
    "remember_database_key",
    "resolve_key_for_database",
    "sqlalchemy_creator",
]
