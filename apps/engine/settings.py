from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import tempfile
import threading
import uuid
from pathlib import Path

from apps.engine.library import get_library_path, init_library

# settings.json is written from several threads (the UI thread, the import
# worker, the auth refresh). Read-merge-write has to be serialised or two
# saves interleave and leave invalid JSON. One lock for the whole process.
_SAVE_LOCK = threading.RLock()


def settings_path() -> Path:
    return get_library_path() / "settings.json"


def load_settings() -> dict:
    path = settings_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        # A half-written or locked file must never crash the app; the caller
        # treats it as "nothing saved yet" and the next save rewrites it.
        return {}
    return data if isinstance(data, dict) else {}


def _write_settings_atomic(path: Path, payload: dict) -> None:
    """Write settings.json through a temp file so readers never see half a file."""

    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def save_settings(data: dict) -> dict:
    init_library()
    path = settings_path()
    with _SAVE_LOCK:
        current = load_settings()
        current.update(data)
        _write_settings_atomic(path, current)
    return current


def get_output_root() -> Path | None:
    raw = (load_settings().get("output_root") or "").strip()
    if not raw:
        return None
    path = Path(raw)
    if path.exists():
        return path
    # The folder was chosen once but is gone (moved, renamed, network drive
    # back after a reboot). Recreate it instead of returning None — that is
    # what kept throwing the app back to first-run setup on every relaunch.
    try:
        path.mkdir(parents=True, exist_ok=True)
        return path
    except OSError:
        return None


def is_guide_dismissed() -> bool:
    return bool(load_settings().get("guide_dismissed"))


def get_ui_location() -> dict | None:
    """Where the user was last looking, so a restart can put them back."""
    entry = load_settings().get("ui_last_nav")
    return entry if isinstance(entry, dict) else None


def save_ui_location(entry: dict | None) -> None:
    if not isinstance(entry, dict):
        save_settings({"ui_last_nav": None})
        return
    save_settings({"ui_last_nav": entry})


def get_snapshot_retention_days() -> int:
    """How long previous versions of a pack are kept before they are cleared out."""
    from apps.engine.safety import DEFAULT_RETENTION_DAYS

    raw = load_settings().get("snapshot_retention_days", DEFAULT_RETENTION_DAYS)
    try:
        days = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_RETENTION_DAYS
    return max(1, days)


def set_snapshot_retention_days(days: int) -> int:
    from apps.engine.safety import DEFAULT_RETENTION_DAYS

    try:
        value = int(days)
    except (TypeError, ValueError) as exc:
        raise ValueError("Choose how many days to keep previous versions.") from exc
    if value < 1 or value > 3650:
        raise ValueError(
            "Keep previous versions for 1 to 3650 days "
            f"(the default is {DEFAULT_RETENTION_DAYS})."
        )
    save_settings({"snapshot_retention_days": value})
    return value


def set_guide_dismissed(dismissed: bool = True) -> None:
    save_settings({"guide_dismissed": bool(dismissed)})


def path_sync_warnings(*raw_paths: str) -> list[str]:
    """Warn when a library or output folder sits on OneDrive or Desktop sync."""
    notes: list[str] = []
    for raw in raw_paths:
        text = str(raw or "").strip()
        if not text:
            continue
        lowered = text.replace("/", "\\").lower()
        if "onedrive" in lowered and not any("onedrive" in n.lower() for n in notes):
            notes.append(
                "This folder is in OneDrive. Packs can sync or clash if two PCs write at once. "
                "Prefer a local folder, or keep only one writer."
            )
        desktopish = "\\desktop\\" in lowered or lowered.endswith("\\desktop")
        if desktopish and not any("desktop" in n.lower() for n in notes):
            notes.append(
                "Desktop is often OneDrive-backed. A local Documents folder is safer for this firm."
            )
    return notes


def set_output_root(raw: str) -> Path:
    clean = (raw or "").strip()
    if not clean:
        raise ValueError("Choose a folder for the cleaned Excels.")
    path = Path(clean)
    try:
        path.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        # Callers only translate ValueError into a friendly message.
        raise ValueError(f"That folder could not be created. {exc}") from exc
    try:
        with tempfile.TemporaryFile(dir=path, prefix=".ca_unpacker_write_test_") as probe:
            probe.write(b"ok")
            probe.flush()
    except OSError as exc:
        raise ValueError(f"That folder cannot be written to. {exc}") from exc
    save_settings({"output_root": str(path)})
    return path


_WINDOWS_DEVICE_NAME = re.compile(
    r"^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])$", re.IGNORECASE
)


def safe_folder_name(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", value or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)[:80].rstrip(" .")
    if not cleaned:
        return "Untitled"
    if _WINDOWS_DEVICE_NAME.fullmatch(cleaned.split(".", 1)[0].rstrip(" ")):
        return f"_{cleaned}"
    return cleaned


def period_output_dir(client_name: str, period_label: str) -> Path:
    root = get_output_root()
    if root is None:
        root = get_library_path() / "packs"
    dest = root / safe_folder_name(client_name) / safe_folder_name(period_label)
    resolved_root = root.resolve()
    if resolved_root not in dest.resolve().parents:
        raise OSError("The pack folder must stay inside the configured export folder.")
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def isolated_period_output_dir(period, *, create: bool = False) -> Path:
    """Address a pack by library, client and immutable period identity."""
    if period is None or not period.client_id or not period.id or period.created_at is None:
        raise OSError("That client period could not be found.")
    with _SAVE_LOCK:
        library_id = load_settings().get("pack_library_id")
        if not isinstance(library_id, str) or not re.fullmatch(r"[0-9a-f]{32}", library_id):
            library_id = uuid.uuid4().hex
            save_settings({"pack_library_id": library_id})
    root = (get_output_root() or (get_library_path() / "packs")).resolve()
    created = period.created_at.replace(tzinfo=None).isoformat(timespec="microseconds")
    identity = hashlib.sha256(created.encode("ascii")).hexdigest()[:16]
    relative = Path(f"library-{library_id}") / f"client-{period.client_id}" / f"period-{period.id}-{identity}"
    folder = root
    for part in relative.parts:
        folder = folder / part
        try:
            info = folder.lstat()
        except FileNotFoundError:
            if create:
                folder.mkdir(parents=True, exist_ok=True)
                info = folder.lstat()
            else:
                continue
        if (
            not stat.S_ISDIR(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise OSError("A pack folder is linked or is not a folder.")
    return folder
