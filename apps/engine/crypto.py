"""Encryption keys for local data protection.

The keyring is a JSON document of AES-256 keys, itself encrypted with Windows
DPAPI (current user) through ``auth.encrypt_for_storage``. It lives in the
library under ``keys/library.key``. Rotation adds a key and makes it current
while old keys stay readable, so archives written before a rotation still open.

Recovery: DPAPI ties the keyring to this Windows account. ``export_recovery``
wraps the keyring with a passphrase (PBKDF2-SHA256 + AES-GCM) so a written-down
recovery key can restore backups on another machine. Losing both the Windows
profile and the recovery export makes encrypted backups unreadable; that is
stated in the docs, not hidden.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
from pathlib import Path

from apps.engine.library import get_library_path

MAGIC = b"CAENC1"
KEY_BYTES = 32
_PBKDF2_ITERATIONS = 240_000


class CryptoError(ValueError):
    """A blob could not be decrypted; never includes key material."""


def _key_path() -> Path:
    return get_library_path() / "keys" / "library.key"


def _seal(text: str) -> str:
    from apps.engine.auth import encrypt_for_storage

    return encrypt_for_storage(text)


def _open(text: str) -> str:
    from apps.engine.auth import decrypt_from_storage

    value = decrypt_from_storage(text)
    if not value:
        raise CryptoError("The local keyring could not be opened on this account.")
    return value


def _load_raw() -> dict | None:
    path = _key_path()
    try:
        sealed = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not sealed:
        return None
    try:
        data = json.loads(_open(sealed))
    except (CryptoError, ValueError):
        raise
    if not isinstance(data, dict) or not data.get("keys"):
        raise CryptoError("The local keyring is damaged.")
    return data


def _save_raw(data: dict) -> None:
    path = _key_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(_seal(json.dumps(data, sort_keys=True)), encoding="utf-8")
    os.replace(temp, path)


def keyring(*, create: bool = True) -> dict:
    """Load the keyring, creating a first key on a fresh library.

    ``create=False`` is for opening an already-encrypted library: a missing
    keyring must refuse instead of creating an unrelated key that cannot open
    the existing ciphertext.
    """
    data = _load_raw()
    if data is None:
        if not create:
            raise CryptoError(
                "The local keyring is missing on this PC. "
                "Restore the matching recovery key to open the encrypted library."
            )
        key_id = "k1"
        data = {
            "version": 1,
            "current": key_id,
            "keys": {key_id: base64.b64encode(secrets.token_bytes(KEY_BYTES)).decode("ascii")},
        }
        _save_raw(data)
        return data
    current = data.get("current")
    if current not in data["keys"]:
        raise CryptoError("The local keyring has no current key.")
    return data


def _key_bytes(data: dict, key_id: str) -> bytes:
    raw = data.get("keys", {}).get(key_id)
    try:
        value = base64.b64decode(raw or "", validate=True)
    except (ValueError, TypeError):
        raise CryptoError("A stored key is not readable.") from None
    if len(value) != KEY_BYTES:
        raise CryptoError("A stored key is the wrong length.")
    return value


def encrypt(data: bytes, *, aad: bytes = b"") -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    rings = keyring()
    key_id = rings["current"]
    nonce = secrets.token_bytes(12)
    blob = AESGCM(_key_bytes(rings, key_id)).encrypt(nonce, data, aad)
    return MAGIC + key_id.encode("ascii").ljust(8, b"\0") + nonce + blob


def decrypt(blob: bytes, *, aad: bytes = b"") -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    if not blob.startswith(MAGIC) or len(blob) < len(MAGIC) + 8 + 12 + 16:
        raise CryptoError("This file is not an encrypted CA Unpacker archive.")
    body = blob[len(MAGIC):]
    key_id = body[:8].rstrip(b"\0").decode("ascii", "replace")
    nonce, ciphertext = body[8:20], body[20:]
    try:
        rings = keyring()
        key = _key_bytes(rings, key_id)
    except CryptoError:
        raise
    try:
        return AESGCM(key).decrypt(nonce, ciphertext, aad)
    except Exception:
        raise CryptoError("The encryption key does not open this file.") from None


def rotate() -> dict:
    """Add a new current key. Old keys stay for reading existing archives."""
    rings = keyring()
    used = set(rings["keys"])
    number = 1
    while f"k{number}" in used:
        number += 1
    key_id = f"k{number}"
    rings["keys"][key_id] = base64.b64encode(secrets.token_bytes(KEY_BYTES)).decode("ascii")
    rings["current"] = key_id
    _save_raw(rings)
    return {"current": key_id, "keys": sorted(rings["keys"])}


def export_recovery(passphrase: str) -> bytes:
    """Wrap the whole keyring with a passphrase for off-machine recovery."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    if len(passphrase or "") < 12:
        raise CryptoError("Use a recovery passphrase of at least 12 characters.")
    salt = secrets.token_bytes(16)
    nonce = secrets.token_bytes(12)
    derived = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt,
        iterations=_PBKDF2_ITERATIONS,
    ).derive(passphrase.encode("utf-8"))
    payload = json.dumps(keyring(), sort_keys=True).encode("utf-8")
    return MAGIC + b"RECOVR\0\0" + salt + nonce + AESGCM(derived).encrypt(nonce, payload, b"recovery")


def open_recovery(passphrase: str, blob: bytes) -> dict:
    """Decode a recovery export without installing it or writing anything."""
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

    if not blob.startswith(MAGIC) or blob[len(MAGIC):len(MAGIC) + 8] != b"RECOVR\0\0":
        raise CryptoError("That is not a CA Unpacker recovery file.")
    body = blob[len(MAGIC) + 8:]
    salt, nonce, ciphertext = body[:16], body[16:28], body[28:]
    derived = PBKDF2HMAC(
        algorithm=hashes.SHA256(), length=32, salt=salt,
        iterations=_PBKDF2_ITERATIONS,
    ).derive(passphrase.encode("utf-8"))
    try:
        payload = AESGCM(derived).decrypt(nonce, ciphertext, b"recovery")
    except Exception:
        raise CryptoError("The recovery passphrase does not open this file.") from None
    data = json.loads(payload.decode("utf-8"))
    if not isinstance(data, dict) or not data.get("keys"):
        raise CryptoError("The recovery file is damaged.")
    return data


def verify_recovery(passphrase: str, blob: bytes) -> dict:
    """Prove the export opens and carries the current key. Writes nothing."""
    data = open_recovery(passphrase, blob)
    current = keyring()["current"]
    if current not in data["keys"]:
        raise CryptoError("The recovery file does not contain the current key.")
    return {"keys": sorted(data["keys"]), "current": current}


def import_recovery(passphrase: str, blob: bytes) -> dict:
    """Replace the local keyring from a recovery export after checking it."""
    data = open_recovery(passphrase, blob)
    _save_raw(data)
    return {"keys": sorted(data["keys"]), "current": data["current"]}


def _local_keyring_or_none() -> dict | None:
    """The readable keyring, or None when this profile has no usable key file.

    A copied library on a new Windows profile still carries the old DPAPI-sealed
    key file. That file exists but cannot be opened here, and it must be treated
    like a missing keyring so a recovery export can replace it.
    """
    try:
        return _load_raw()
    except CryptoError:
        return None


def inspect_recovery(passphrase: str, blob: bytes) -> dict:
    """Describe what restoring *blob* would do here, without changing anything.

    Key identifiers are safe to show: every encrypted blob already carries one.
    Key bytes are never returned.
    """
    data = open_recovery(passphrase, blob)
    local = _local_keyring_or_none()
    conflicts = 0
    same_library = False
    if local is not None:
        conflicts = sum(
            1
            for key_id, value in data["keys"].items()
            if key_id in local["keys"] and local["keys"][key_id] != value
        )
        local_current = local.get("current")
        same_library = (
            local_current in data["keys"]
            and local["keys"].get(local_current) == data["keys"].get(local_current)
        )
    return {
        "keys": sorted(data["keys"]),
        "current": data["current"],
        "local_keyring_readable": local is not None,
        "local_keys": len(local["keys"]) if local is not None else 0,
        "same_library": same_library,
        "needs_replace": conflicts > 0,
    }


def restore_recovery(passphrase: str, blob: bytes, *, replace: bool = False) -> dict:
    """Put a recovery export's keys back without losing newer local keys.

    A readable keyring from the same library is merged, so keys added by a later
    rotation stay usable and the current key is never downgraded. A keyring that
    cannot be opened on this profile is replaced, which is the fresh-Windows-
    profile case. A different library (the same key id with different bytes) is
    refused unless the caller has explicitly confirmed the replacement.
    """
    data = open_recovery(passphrase, blob)
    local = _local_keyring_or_none()
    if local is not None:
        conflicts = any(
            key_id in local["keys"] and local["keys"][key_id] != value
            for key_id, value in data["keys"].items()
        )
        if conflicts and not replace:
            raise CryptoError(
                "This recovery key belongs to a different library. Restoring it "
                "would replace this PC's keys, so documents encrypted with them "
                "may stop opening. Confirm the replacement first."
            )
        if not conflicts:
            merged = dict(local)
            merged["keys"] = {**local["keys"], **data["keys"]}
            if merged.get("current") not in merged["keys"]:
                merged["current"] = data["current"]
            _save_raw(merged)
            return {
                "keys": sorted(merged["keys"]),
                "current": merged["current"],
                "merged": True,
                "replaced": False,
            }
    _save_raw(data)
    return {
        "keys": sorted(data["keys"]),
        "current": data["current"],
        "merged": False,
        "replaced": True,
    }


__all__ = [
    "CryptoError",
    "MAGIC",
    "decrypt",
    "encrypt",
    "export_recovery",
    "import_recovery",
    "inspect_recovery",
    "keyring",
    "open_recovery",
    "restore_recovery",
    "rotate",
    "verify_recovery",
]
