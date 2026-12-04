from __future__ import annotations

import json
import os
import re
import tempfile
import threading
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
    raw = load_settings().get("output_root")
    if not isinstance(raw, str) or not raw.strip() or "\x00" in raw:
        return None

    path = Path(raw.strip())
    # Keep the saved location when a directory temporarily disappears, but
    # never accept an existing file as a directory.
    try:
        if path.is_dir():
            return path
        path.mkdir(parents=True, exist_ok=True)
        return path
    except (OSError, ValueError):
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
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Choose a folder for the cleaned Excels.")
    if "\x00" in raw:
        raise ValueError("Choose a valid output folder.")
    path = Path(raw.strip())
    try:
        path.mkdir(parents=True, exist_ok=True)
    except (OSError, ValueError) as exc:
        raise ValueError(f"That folder could not be created. {exc}") from exc
    try:
        # A fixed probe name could already belong to the user. Create and
        # remove only a unique temporary file of our own.
        with tempfile.TemporaryFile(mode="w+b", prefix=".ca-unpacker-", dir=path) as probe:
            probe.write(b"ok")
            probe.flush()
    except OSError as exc:
        raise ValueError(f"That folder cannot be written to. {exc}") from exc
    try:
        save_settings({"output_root": str(path)})
    except OSError as exc:
        raise ValueError("Could not save the output folder setting.") from exc
    return path


def safe_folder_name(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\\\|?*]+', " ", value or "").strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned or "Untitled")[:80]


def period_output_dir(client_name: str, period_label: str) -> Path:
    root = get_output_root()
    if root is None:
        root = get_library_path() / "packs"
    dest = root / safe_folder_name(client_name) / safe_folder_name(period_label)
    dest.mkdir(parents=True, exist_ok=True)
    return dest
