"""Save and restore the passphrase-wrapped recovery key.

The keyring itself is sealed with Windows DPAPI, so it cannot be read after a
Windows profile reset or on another PC. A recovery export wraps the same keyring
with a passphrase instead. This module owns the file side of that flow for the
in-app Recovery key screen: a verified write, a check that writes nothing, and a
restore that refuses to replace a different library's keys without confirmation.
"""

from __future__ import annotations

import json
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path

from apps.engine import crypto
from apps.engine.library import get_library_path
from apps.engine.settings import load_settings, save_settings

RECOVERY_SUFFIX = ".carecovery"
MAX_RECOVERY_BYTES = 1024 * 1024
MAX_PASSPHRASE = 1024
_EXPORTED_AT = "recovery_key_exported_at"
_EXPORTED_TO = "recovery_key_exported_to"
_RESTORED_AT = "recovery_key_restored_at"
_RESTORED_FROM = "recovery_key_restored_from"


class RecoveryError(crypto.CryptoError):
    """A recovery file could not be read, checked or written."""


def suggested_filename(now: datetime | None = None) -> str:
    day = (now or datetime.now()).date().isoformat()
    return f"CA Unpacker recovery key {day}{RECOVERY_SUFFIX}"


def check_passphrase(passphrase: str) -> str:
    """Return the passphrase unchanged when it meets the export rule."""
    text = str(passphrase or "")
    if len(text) < 12:
        raise RecoveryError("Use a recovery passphrase of at least 12 characters.")
    if len(text) > MAX_PASSPHRASE:
        raise RecoveryError("Use a recovery passphrase of at most 1024 characters.")
    return text


def _stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _record(values: dict) -> bool:
    try:
        save_settings(values)
        return True
    except OSError:
        # The recovery file itself is valid; only the "last saved" note failed.
        return False


def _inside_library(target: Path) -> bool:
    try:
        target.resolve().relative_to(get_library_path().resolve())
        return True
    except (OSError, ValueError):
        return False


def _read_blob(path) -> bytes:
    text = str(path or "").strip()
    if not text:
        raise RecoveryError("Choose a recovery key file first.")
    target = Path(text)
    try:
        info = target.stat()
    except OSError:
        raise RecoveryError("That recovery key file could not be found.") from None
    if not target.is_file():
        raise RecoveryError("That is not a recovery key file.")
    if info.st_size <= 0:
        raise RecoveryError("That recovery key file is empty.")
    if info.st_size > MAX_RECOVERY_BYTES:
        raise RecoveryError("That file is too large to be a recovery key file.")
    try:
        return target.read_bytes()
    except OSError:
        raise RecoveryError("That recovery key file could not be read.") from None


def _library_has_encrypted_data() -> bool:
    """Whether this library already contains ciphertext that needs its keyring."""
    from apps.engine import catalogue, vault

    root = get_library_path()
    try:
        db_path = root / "app.db"
        if db_path.is_file() and catalogue.is_encrypted_database(db_path):
            return True
    except Exception:
        pass
    files_root = root / "files"
    try:
        for path in files_root.rglob("*"):
            if path.is_file() and vault.is_encrypted(path):
                return True
    except OSError:
        pass
    snapshots = root / "safety" / "snapshots"
    try:
        for folder in snapshots.iterdir():
            try:
                marker = json.loads(
                    (folder / "format.json").read_text(encoding="utf-8")
                )
            except (OSError, ValueError):
                continue
            if isinstance(marker, dict) and marker.get("format") == "vault-v1":
                return True
    except OSError:
        pass
    return False


def status() -> dict:
    """What the Recovery key screen should show, without exposing key material."""
    settings = load_settings()
    exported_at = str(settings.get(_EXPORTED_AT) or "")
    exported_to = str(settings.get(_EXPORTED_TO) or "")
    restored_at = str(settings.get(_RESTORED_AT) or "")
    restored_from = str(settings.get(_RESTORED_FROM) or "")
    try:
        # Opening the Recovery screen on a copied encrypted profile must not
        # create a fresh unrelated keyring when the original key file is
        # missing; that would look healthy while leaving every file locked.
        if not crypto._key_path().exists() and _library_has_encrypted_data():
            raise crypto.CryptoError(
                "The local keyring is missing on this PC. "
                "Restore the matching recovery key to open the encrypted library."
            )
        rings = crypto.keyring()
    except crypto.CryptoError as exc:
        return {
            "keyring_ok": False,
            "error": str(exc),
            "keys": 0,
            "current": "",
            "exported_at": exported_at,
            "exported_to": exported_to,
            "export_present": bool(exported_to) and Path(exported_to).is_file(),
            "restored_at": restored_at,
            "restored_from": restored_from,
            "needs_export": not (exported_at or restored_at),
        }
    return {
        "keyring_ok": True,
        "error": "",
        "keys": len(rings["keys"]),
        "current": rings["current"],
        "exported_at": exported_at,
        "exported_to": exported_to,
        "export_present": bool(exported_to) and Path(exported_to).is_file(),
        "restored_at": restored_at,
        "restored_from": restored_from,
        "needs_export": not (exported_at or restored_at),
    }


def export_to(path, passphrase: str) -> dict:
    """Write a verified recovery file and remember that it was saved."""
    text = check_passphrase(passphrase)
    raw = str(path or "").strip()
    if not raw:
        raise RecoveryError("Choose where to save the recovery key.")
    target = Path(raw)
    if not target.name:
        raise RecoveryError("Choose a file name for the recovery key.")
    if target.exists() and target.is_dir():
        raise RecoveryError("Choose a file name, not a folder.")
    if not target.parent.is_dir():
        raise RecoveryError("That folder does not exist. Choose another folder.")

    blob = crypto.export_recovery(text)
    # Prove the blob opens before any bytes reach the disk.
    crypto.verify_recovery(text, blob)

    temp = target.with_name(f".{target.name}.{secrets.token_hex(6)}.tmp")
    try:
        with temp.open("xb") as handle:
            handle.write(blob)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, target)
        written = target.read_bytes()
        summary = crypto.verify_recovery(text, written)
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass
        raise RecoveryError(
            "The recovery key could not be saved in that folder. Choose another folder."
        ) from None

    exported_at = _stamp()
    metadata_saved = _record({_EXPORTED_AT: exported_at, _EXPORTED_TO: str(target)})
    warnings: list[str] = []
    if not metadata_saved:
        warnings.append(
            "The recovery key was saved, but this PC could not remember where. "
            "Note the file location yourself."
        )
    if _inside_library(target):
        warnings.insert(
            0,
            "This file is inside the app's own library folder. Save a copy somewhere "
            "else as well, so resetting this PC does not remove both copies.",
        )
    return {
        "path": str(target),
        "exported_at": exported_at,
        "keys": len(summary["keys"]),
        "current": summary["current"],
        "warnings": warnings,
        "metadata_saved": metadata_saved,
    }


def verify_from(path, passphrase: str) -> dict:
    """Check a recovery file and report what restoring it would do here."""
    blob = _read_blob(path)
    info = crypto.inspect_recovery(str(passphrase or ""), blob)
    return {**info, "path": str(Path(str(path)).resolve())}


def import_from(path, passphrase: str, *, replace: bool = False) -> dict:
    """Restore the keyring from a checked recovery file and record the restore."""
    blob = _read_blob(path)
    result = crypto.restore_recovery(str(passphrase or ""), blob, replace=bool(replace))
    imported_at = _stamp()
    target = Path(str(path)).resolve()
    metadata_saved = _record({_RESTORED_AT: imported_at, _RESTORED_FROM: str(target)})
    return {
        **result,
        "path": str(target),
        "imported_at": imported_at,
        "metadata_saved": metadata_saved,
    }


__all__ = [
    "MAX_PASSPHRASE",
    "MAX_RECOVERY_BYTES",
    "RECOVERY_SUFFIX",
    "RecoveryError",
    "check_passphrase",
    "export_to",
    "import_from",
    "status",
    "suggested_filename",
    "verify_from",
]
