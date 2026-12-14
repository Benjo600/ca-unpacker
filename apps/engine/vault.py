"""Encrypted storage for library files (design proof, not yet wired into reads).

Format: magic + key id + plaintext SHA-256 + plaintext size, then AES-GCM
segments of 4 MB with the segment index as associated data. Decryption verifies
the whole-file hash before the caller uses the bytes, so a truncated or altered
file is refused rather than parsed.

Wiring this into import/parse/preview is a separate step: until it is wired, no
customer library is encrypted and this module only powers the migration proof.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from pathlib import Path

from apps.engine import crypto

MAGIC = b"CAENC1F1"
SEGMENT = 4 * 1024 * 1024


class VaultError(ValueError):
    pass


def _key() -> tuple[dict, str, bytes]:
    rings = crypto.keyring()
    key_id = rings["current"]
    return rings, key_id, crypto._key_bytes(rings, key_id)


def is_encrypted(path: Path) -> bool:
    try:
        with open(path, "rb") as handle:
            return handle.read(len(MAGIC)) == MAGIC
    except OSError:
        return False


def encrypt_file(source: Path, destination: Path) -> dict:
    """Encrypt source to destination. The source is never modified."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    source, destination = Path(source), Path(destination)
    digest = hashlib.sha256()
    size = 0
    with open(source, "rb") as handle:
        chunks: list[bytes] = []
        while True:
            chunk = handle.read(SEGMENT)
            if not chunk:
                break
            chunks.append(chunk)
            digest.update(chunk)
            size += len(chunk)
    rings, key_id, key = _key()
    cipher = AESGCM(key)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with open(destination, "wb") as out:
        out.write(MAGIC + key_id.encode("ascii").ljust(8, b"\0"))
        out.write(digest.hexdigest().encode("ascii"))
        out.write(size.to_bytes(8, "big"))
        for index, chunk in enumerate(chunks):
            nonce = secrets.token_bytes(12)
            body = cipher.encrypt(nonce, chunk, str(index).encode("ascii"))
            out.write(len(body).to_bytes(4, "big"))
            out.write(nonce)
            out.write(body)
    return {"path": str(destination), "sha256": digest.hexdigest(), "size": size,
            "key_id": key_id}


def decrypt_file(source: Path, destination: Path) -> str:
    """Decrypt into destination and return the verified plaintext SHA-256."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    source, destination = Path(source), Path(destination)
    raw = source.read_bytes()
    if not raw.startswith(MAGIC):
        raise VaultError("This file is not an encrypted library file.")
    offset = len(MAGIC)
    key_id = raw[offset:offset + 8].rstrip(b"\0").decode("ascii", "replace")
    offset += 8
    expected = raw[offset:offset + 64].decode("ascii", "replace")
    offset += 64
    expected_size = int.from_bytes(raw[offset:offset + 8], "big")
    offset += 8
    rings = crypto.keyring()
    key = crypto._key_bytes(rings, key_id)
    cipher = AESGCM(key)
    digest = hashlib.sha256()
    written = 0
    destination.parent.mkdir(parents=True, exist_ok=True)
    with open(destination, "wb") as out:
        index = 0
        while offset < len(raw):
            if offset + 4 > len(raw):
                raise VaultError("The encrypted file is truncated.")
            length = int.from_bytes(raw[offset:offset + 4], "big")
            offset += 4
            if offset + 12 + length > len(raw) or length > SEGMENT + 1024:
                raise VaultError("The encrypted file has an invalid segment.")
            nonce = raw[offset:offset + 12]
            offset += 12
            body = raw[offset:offset + length]
            offset += length
            try:
                chunk = cipher.decrypt(nonce, body, str(index).encode("ascii"))
            except Exception:
                raise VaultError("The key does not open this file, or it was altered.") from None
            out.write(chunk)
            digest.update(chunk)
            written += len(chunk)
            index += 1
    if written != expected_size or digest.hexdigest() != expected:
        raise VaultError("The decrypted file does not match its recorded hash.")
    return expected


__all__ = ["MAGIC", "VaultError", "decrypt_file", "encrypt_file", "is_encrypted"]
