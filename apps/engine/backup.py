"""Encrypted, verified backups of the local library.

The archive is a ZIP of the library (excluding transient staging), encrypted in
8 MB AES-GCM segments, with a manifest that records every file's SHA-256. A
restore verifies the manifest and each hash before a file is written, and
refuses unsafe paths. Nothing is deleted from the live library by this module.

Limits, stated: the manifest detects corruption and casual tampering, not an
attacker who can re-encrypt with the same key. Losing both the Windows profile
and the exported recovery key makes an archive unreadable.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import time
import zipfile
from pathlib import Path

from apps.engine import crypto
from apps.engine.library import get_library_path

FORMAT = b"SEGBK001"
SEGMENT = 8 * 1024 * 1024
MANIFEST_NAME = "backup-manifest.json"
_EXCLUDED_TOP = {".private-staging-v1", "updates"}
MAX_RESTORE_BYTES = 8 * 1024 * 1024 * 1024


class BackupError(ValueError):
    pass


def _safe_relative(name: str) -> str | None:
    if not name or name.startswith(("/", "\\")) or "\\" in name or ":" in name:
        return None
    parts = name.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    return name


def _iter_library() -> tuple[list[dict], list[tuple[str, Path]]]:
    root = get_library_path()
    entries: list[dict] = []
    files: list[tuple[str, Path]] = []
    if not root.is_dir():
        return entries, files
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(root).as_posix()
        if relative.split("/")[0] in _EXCLUDED_TOP:
            continue
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        entries.append({
            "path": relative,
            "size": path.stat().st_size,
            "sha256": digest.hexdigest(),
        })
        files.append((relative, path))
    return entries, files


def _encrypt_stream(payload: io.BufferedIOBase, out: Path) -> None:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    import secrets

    rings = crypto.keyring()
    key = crypto._key_bytes(rings, rings["current"])
    cipher = AESGCM(key)
    with open(out, "wb") as handle:
        handle.write(crypto.MAGIC + FORMAT + rings["current"].encode("ascii").ljust(8, b"\0"))
        index = 0
        while True:
            chunk = payload.read(SEGMENT)
            if not chunk:
                break
            nonce = secrets.token_bytes(12)
            body = cipher.encrypt(nonce, chunk, str(index).encode("ascii"))
            handle.write(len(body).to_bytes(4, "big"))
            handle.write(nonce)
            handle.write(body)
            index += 1


def _decrypt_stream(path: Path) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    raw = path.read_bytes()
    head = crypto.MAGIC + FORMAT
    if not raw.startswith(head):
        raise BackupError("That file is not a CA Unpacker backup.")
    key_id = raw[len(head):len(head) + 8].rstrip(b"\0").decode("ascii", "replace")
    rings = crypto.keyring()
    key = crypto._key_bytes(rings, key_id)
    cipher = AESGCM(key)
    offset = len(head) + 8
    output = io.BytesIO()
    index = 0
    while offset < len(raw):
        if offset + 4 > len(raw):
            raise BackupError("The backup is truncated.")
        length = int.from_bytes(raw[offset:offset + 4], "big")
        offset += 4
        if offset + 12 + length > len(raw) or length > SEGMENT + 1024:
            raise BackupError("The backup has an invalid segment.")
        nonce = raw[offset:offset + 12]
        offset += 12
        body = raw[offset:offset + length]
        offset += length
        try:
            output.write(cipher.decrypt(nonce, body, str(index).encode("ascii")))
        except Exception:
            raise BackupError("The backup key does not open this file, or it was altered.") from None
        index += 1
    return output.getvalue()


def create_backup(destination: Path) -> dict:
    """Write an encrypted backup and return its record. Never touches the library."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    target = destination / f"CAUnpacker-backup-{stamp}.caenc"
    entries, files = _iter_library()
    manifest = {
        "format": 1,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "files": entries,
        "total_bytes": sum(entry["size"] for entry in entries),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST_NAME, json.dumps(manifest, sort_keys=True))
        for relative, path in files:
            archive.write(path, arcname=relative)
    buffer.seek(0)
    _encrypt_stream(buffer, target)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    record = {
        "path": str(target),
        "files": len(entries),
        "bytes": manifest["total_bytes"],
        "sha256": digest,
    }
    (destination / f"{target.name}.json").write_text(
        json.dumps(record, indent=2), encoding="utf-8"
    )
    return record


def read_manifest(path: Path) -> dict:
    data = _decrypt_stream(Path(path))
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
    except (KeyError, zipfile.BadZipFile, ValueError):
        raise BackupError("The backup manifest is missing or unreadable.") from None


def verify_backup(path: Path) -> dict:
    """Check every file's hash without writing anything."""
    data = _decrypt_stream(Path(path))
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
            for entry in manifest.get("files", []):
                relative = _safe_relative(entry.get("path"))
                if relative is None:
                    raise BackupError("The backup contains an unsafe path.")
                try:
                    payload = archive.read(relative)
                except KeyError:
                    raise BackupError(f"The backup is missing {relative}.") from None
                if hashlib.sha256(payload).hexdigest() != entry.get("sha256"):
                    raise BackupError(f"The backup file {relative} does not match its hash.")
    except (KeyError, zipfile.BadZipFile, ValueError) as exc:
        if isinstance(exc, BackupError):
            raise
        raise BackupError("The backup archive is unreadable.") from None
    return manifest


def restore_backup(path: Path, target: Path | None = None, *, overwrite: bool = False) -> dict:
    """Restore into an empty folder (or overwrite after explicit approval)."""
    data = _decrypt_stream(Path(path))
    if len(data) > MAX_RESTORE_BYTES:
        raise BackupError("This backup is larger than the supported restore size.")
    destination = Path(target) if target else get_library_path()
    if destination.exists() and any(destination.iterdir()) and not overwrite:
        raise BackupError(
            "The destination is not empty. Choose an empty folder or explicitly allow overwrite."
        )
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
            validated: list[tuple[str, bytes]] = []
            # Validate every path, size, hash and destination conflict before
            # writing any file, so a corrupt/tampered later entry cannot leave
            # a partially restored library behind.
            for entry in manifest.get("files", []):
                relative = _safe_relative(entry.get("path"))
                if relative is None:
                    raise BackupError("The backup contains an unsafe path.")
                try:
                    payload = archive.read(relative)
                except KeyError:
                    raise BackupError(f"The backup is missing {relative}.") from None
                if len(payload) != entry.get("size"):
                    raise BackupError(f"The backup file {relative} is the wrong size.")
                if hashlib.sha256(payload).hexdigest() != entry.get("sha256"):
                    raise BackupError(f"The backup file {relative} does not match its hash.")
                out = destination / relative
                if out.exists() and not overwrite:
                    raise BackupError(f"{relative} already exists.")
                validated.append((relative, payload))
            for relative, payload in validated:
                out = destination / relative
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(payload)
    except (KeyError, zipfile.BadZipFile, ValueError) as exc:
        if isinstance(exc, BackupError):
            raise
        raise BackupError("The backup archive is unreadable.") from None
    return {"restored": len(manifest.get("files", [])), "target": str(destination)}


__all__ = [
    "BackupError",
    "create_backup",
    "read_manifest",
    "restore_backup",
    "verify_backup",
]
