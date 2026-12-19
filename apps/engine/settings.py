from __future__ import annotations

import copy
import errno
import hashlib
import json
import os
import re
import stat
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Sequence
from pathlib import Path, PureWindowsPath

from apps.engine.library import get_library_path, init_library

# settings.json is written from several threads (the UI thread, the import
# worker, the auth refresh). Read-merge-write has to be serialised or two
# saves interleave and leave invalid JSON. One lock for the whole process.
# Readers take the same lock: on Windows a file opened for reading blocks
# os.replace until the reader closes it, so a lock-free read made a concurrent
# save fail with PermissionError [WinError 5] and silently dropped data.
_SAVE_LOCK = threading.RLock()
_WRITE_RETRY_SECONDS = 2.0
_WRITE_RETRY_INITIAL_SLEEP = 0.005
_WRITE_RETRY_MAX_SLEEP = 0.05
# Last settings payload successfully read or written in this process, keyed by
# settings path. If an external program holds settings.json exclusively past
# the retry budget, a writer must never treat the unreadable file as `{}` and
# overwrite every other key; it reuses this snapshot (or fails visibly when no
# snapshot exists yet).
_LAST_GOOD: dict[str, dict] = {}


def settings_path() -> Path:
    return get_library_path() / "settings.json"


def _is_transient_file_lock(exc: BaseException) -> bool:
    """True for sharing/lock errors Windows raises while another handle is open."""
    if isinstance(exc, PermissionError):
        return True
    if isinstance(exc, OSError):
        if getattr(exc, "winerror", None) in {5, 32, 33}:
            return True
        return exc.errno in {errno.EACCES, errno.EPERM, errno.EBUSY}
    return False


def _settings_cache_key(path: Path) -> str:
    try:
        return os.path.normcase(str(path.resolve()))
    except OSError:
        return os.path.normcase(str(path))


def _read_settings_file(path: Path, *, for_write: bool = False) -> dict:
    """Read and parse settings.json, retrying briefly if a handle holds it.

    A transient lock that outlasts the retry budget falls back to the last
    successfully read/written snapshot for this path. If there is no snapshot
    and the caller is about to write, the lock error is raised instead of
    silently merging the patch into an empty base (which would wipe every
    other setting). Read-only callers still get the safe empty fallback.
    """
    key = _settings_cache_key(path)
    deadline = time.monotonic() + _WRITE_RETRY_SECONDS
    sleep = _WRITE_RETRY_INITIAL_SLEEP
    last_lock_error: BaseException | None = None
    while True:
        try:
            raw = path.read_text(encoding="utf-8")
            break
        except FileNotFoundError:
            _LAST_GOOD.pop(key, None)
            return {}
        except (OSError, ValueError) as exc:
            # A briefly locked file (antivirus, backup tool, another handle)
            # gets a short retry. A genuinely half-written or corrupt file is
            # not a lock error: it degrades to "nothing saved yet" so a crash
            # can never be caused by a bad settings file.
            if _is_transient_file_lock(exc):
                last_lock_error = exc
                if time.monotonic() < deadline:
                    time.sleep(sleep)
                    sleep = min(_WRITE_RETRY_MAX_SLEEP, sleep * 1.5)
                    continue
                cached = _LAST_GOOD.get(key)
                if cached is not None:
                    return copy.deepcopy(cached)
                if for_write and last_lock_error is not None:
                    raise last_lock_error
            return {}
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        _LAST_GOOD.pop(key, None)
        return {}
    if not isinstance(data, dict):
        _LAST_GOOD.pop(key, None)
        return {}
    _LAST_GOOD[key] = copy.deepcopy(data)
    return data


def load_settings() -> dict:
    path = settings_path()
    with _SAVE_LOCK:
        return _read_settings_file(path)


def _write_settings_atomic(path: Path, payload: dict) -> None:
    """Write settings.json through a temp file so readers never see half a file."""

    temp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        deadline = time.monotonic() + _WRITE_RETRY_SECONDS
        sleep = _WRITE_RETRY_INITIAL_SLEEP
        while True:
            try:
                os.replace(temp, path)
                break
            except OSError as exc:
                # Even with the in-process lock, a scanner or backup tool may
                # hold settings.json open for a few milliseconds on Windows.
                if _is_transient_file_lock(exc) and time.monotonic() < deadline:
                    time.sleep(sleep)
                    sleep = min(_WRITE_RETRY_MAX_SLEEP, sleep * 1.5)
                    continue
                raise
        _LAST_GOOD[_settings_cache_key(path)] = copy.deepcopy(payload)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def save_settings(data: dict) -> dict:
    init_library()
    path = settings_path()
    with _SAVE_LOCK:
        current = _read_settings_file(path, for_write=True)
        current.update(data)
        _write_settings_atomic(path, current)
    return current


def mutate_settings(mutator: Callable[[dict], dict | None]) -> dict:
    """Atomically read-modify-write settings under the save lock.

    ``mutator`` receives the current settings dict and returns the replacement
    dict (or ``None`` to leave the file untouched). Usage charging and other
    counters must use this instead of reading then calling ``save_settings``,
    so two concurrent updates can never overwrite each other's increment.
    """
    init_library()
    path = settings_path()
    with _SAVE_LOCK:
        current = _read_settings_file(path, for_write=True)
        updated = mutator(dict(current))
        if updated is None:
            return current
        if not isinstance(updated, dict):
            raise TypeError("A settings update must return a dict or None.")
        _write_settings_atomic(path, updated)
        return updated


def get_default_profession() -> str:
    """Return the local default preset, or a blank value when no preset applies."""
    from apps.engine.profiles import is_profession_preset

    key = load_settings().get("default_profession")
    return key if isinstance(key, str) and is_profession_preset(key) else ""


def set_default_profession(key: str) -> str:
    """Save a catalog preset (or clear the default with a blank key)."""
    from apps.engine.profiles import is_profession_preset

    if not isinstance(key, str):
        raise ValueError("Choose a profession from the list.")
    key = key.strip()
    if key and not is_profession_preset(key):
        raise ValueError("Choose a profession from the list.")
    save_settings({"default_profession": key})
    return key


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


EXPORT_WARNING_SETTING = "export_warning_acknowledged"
EXPORT_SHARING_GUIDANCE = (
    "Excel packs are not encrypted. Cover sheets carry the client's name, GSTIN and period.",
    "Share a pack only with the client or people who need it, using a secure method agreed with them.",
    "Avoid shared drives, public links and consumer AI tools unless you are sure who can open the copy.",
    "Delete copies from synced or shared folders when they are no longer needed.",
)


def is_guide_dismissed() -> bool:
    return bool(load_settings().get("guide_dismissed"))


def _strip_windows_extended_prefix(path: Path | str) -> Path:
    """Turn ``\\\\?\\C:\\...`` / ``\\\\?\\UNC\\...`` into a normal Windows path.

    ``Path.resolve()`` keeps the extended-length prefix, so comparing it with
    the normal library path textually would misclassify an in-library folder
    as external when callers hand the engine a prefixed path directly.
    """
    text = str(path)
    if text.startswith("\\\\?\\UNC\\"):
        text = "\\\\" + text[len("\\\\?\\UNC\\") :]
    elif text.startswith("\\\\?\\"):
        text = text[4:]
    return Path(text)


def output_writes_outside_library() -> bool:
    """True when a chosen output folder sends packs outside the app library."""
    root = get_output_root()
    if root is None:
        return False
    try:
        library = _strip_windows_extended_prefix(get_library_path()).resolve()
        target = _strip_windows_extended_prefix(root).resolve()
    except OSError:
        # Cannot prove the folder is inside the library, so warn rather than risk silence.
        return True
    return target != library and library not in target.parents


def is_export_warning_acknowledged() -> bool:
    return load_settings().get(EXPORT_WARNING_SETTING) is True


def acknowledge_export_warning() -> None:
    save_settings({EXPORT_WARNING_SETTING: True})


def reset_export_warning_acknowledgement() -> None:
    save_settings({EXPORT_WARNING_SETTING: False})


def pack_export_warning_required() -> bool:
    """The first external pack write shows the notice until it is acknowledged."""
    return output_writes_outside_library() and not is_export_warning_acknowledged()


EXPORT_CONSENT_PACK_MESSAGE = (
    "The output folder is outside the app library and the export notice has not "
    "been acknowledged, so nothing was packed. Acknowledge the notice, or choose "
    "a folder inside the library, then run the pack again."
)


class ExportConsentRequired(ValueError):
    """A pack write was stopped before touching an external folder without consent."""


def folder_requires_pack_export_consent(folder: Path | str) -> bool:
    """True when writing pack outputs into *folder* needs the export notice.

    The check is against the concrete folder the pack would be written to, not
    only the current setting, so changing the output folder while an import is
    already running cannot bypass the pre-write consent gate.
    """
    try:
        library = _strip_windows_extended_prefix(get_library_path()).resolve()
        target = _strip_windows_extended_prefix(folder).resolve()
    except OSError:
        return True
    outside = target != library and library not in target.parents
    return outside and not is_export_warning_acknowledged()


def get_ui_location() -> dict | None:
    """Where the user was last looking, so a restart can put them back."""
    entry = load_settings().get("ui_last_nav")
    return entry if isinstance(entry, dict) else None


def save_ui_location(entry: dict | None) -> None:
    if not isinstance(entry, dict):
        save_settings({"ui_last_nav": None})
        return
    save_settings({"ui_last_nav": entry})


def forget_ui_location(
    client_id: int | None = None, period_ids: Sequence[int] = ()
) -> None:
    """Drop the remembered screen once the row it points at is gone.

    The desk saves where the user was so a restart can return there. Deleting
    that client (or month) used to leave the pointer behind, and the next
    launch then tried to reopen a row that no longer existed — a red "Client
    was not found." that survived every reload because the pointer was saved
    again on the way out. Forgetting it is the whole fix.
    """
    entry = get_ui_location()
    if not entry:
        return
    known = {int(value) for value in (client_id, *period_ids) if value is not None}
    try:
        pointed = {int(entry.get("clientId") or 0), int(entry.get("periodId") or 0)}
    except (TypeError, ValueError):
        # A hand-edited settings file must not keep the desk from opening.
        save_ui_location(None)
        return
    pointed.discard(0)
    if pointed & known:
        save_ui_location(None)


def get_last_import_folder() -> Path | None:
    """The folder the last import came from, so the next picker starts there."""
    raw = str(load_settings().get("last_import_folder") or "").strip()
    if not raw:
        return None
    path = Path(raw)
    return path if path.exists() else None


def set_last_import_folder(path) -> None:
    text = str(path or "").strip()
    if not text:
        return
    save_settings({"last_import_folder": text})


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


def _windows_remote_drive(path: PureWindowsPath) -> bool:
    drive = path.drive
    slash = chr(92)
    unc_prefix = slash * 2
    extended_prefix = unc_prefix + "?" + slash
    device_prefix = unc_prefix + "." + slash
    # A UNC share does not require a connectivity check.
    if drive.upper().startswith(extended_prefix + "UNC" + slash):
        return True
    if drive.startswith(unc_prefix) and not drive.startswith((extended_prefix, device_prefix)):
        return True
    if os.name != "nt" or not path.anchor:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        get_drive_type = ctypes.WinDLL("kernel32", use_last_error=True).GetDriveTypeW
        get_drive_type.argtypes = (wintypes.LPCWSTR,)
        get_drive_type.restype = wintypes.UINT
        return get_drive_type(path.anchor) == 4  # DRIVE_REMOTE
    except (AttributeError, OSError):
        return False


def path_sync_warnings(*raw_paths: str) -> list[str]:
    """Identify likely shared/synced export destinations without writing to them."""
    notes: list[str] = []
    for raw in raw_paths:
        text = str(raw or "").strip()
        if not text:
            continue
        win_path = PureWindowsPath(text)
        parts = tuple(part.casefold() for part in win_path.parts)
        candidates: list[str] = []
        if _windows_remote_drive(win_path):
            candidates.append(
                "This is a network folder. Client packs can leave this PC and may be visible "
                "to people who have access to the share. Use a private local folder if unsure."
            )
        if any("onedrive" in part for part in parts):
            candidates.append(
                "This folder appears to be in OneDrive. Client packs can sync off this PC, "
                "and OneDrive may keep previous copies. Use a private local folder if unsure."
            )
        if any(part in {"dropbox", "google drive", "icloud drive", "box sync"} for part in parts):
            candidates.append(
                "This appears to be a cloud-synced folder. Client packs can leave this PC "
                "and synced copies may remain after deletion here."
            )
        if "desktop" in parts:
            candidates.append(
                "Windows Desktop can be backed up or shared. Use a private local folder "
                "if client packs must stay on this PC."
            )
        for note in candidates:
            if note not in notes:
                notes.append(note)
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


def _legacy_period_relative(period, library_id: str, identity: str) -> Path:
    return (
        Path(f"library-{library_id}")
        / f"client-{period.client_id}"
        / f"period-{period.id}-{identity}"
    )


def _friendly_period_relative(
    period, client_name: str, period_label: str, *, root: Path | None = None
) -> Path:
    """A folder a CA can recognise in Explorer: ``<client>/<period>``.

    The plain name is the one a person writes by hand, so it is used whenever
    it is free.  A ``(period id)`` suffix is only added when that folder
    already belongs to a *different* period - two clients that genuinely hold
    two "Jul 2026" periods, or a folder the CA created.  The suffix used to be
    unconditional, which made ``Jul 2026 (8)`` look like the eighth copy of
    July to every CA who saw it.
    """
    client_part = safe_folder_name(client_name) if client_name else f"Client {period.client_id}"
    period_part = safe_folder_name(period_label) if period_label else "Period"
    plain = Path(client_part) / period_part
    if root is None or _plain_period_folder_is_free(period, plain, root):
        return plain
    return Path(client_part) / f"{period_part} ({period.id})"


def _plain_period_folder_is_free(period, plain: Path, root: Path) -> bool:
    """True when *period* may use ``<client>/<period>`` without a suffix.

    A suffix is only for a folder that is demonstrably someone else's: another
    period records it as its own, its own ``pack_summary.json`` names another
    period, or it holds something the app never writes. A folder left by an
    interrupted run holds only the app's own files, so the period reclaims it
    instead of producing ``Jul 2026 (8)`` on the second attempt.
    """
    folder = root / plain
    if folder.exists():
        owner = _period_folder_owner(folder)
        if owner is not None:
            return owner == int(period.id)
    # Checked before the folder exists on disk: another period may already
    # record this name as its own without having written the folder yet, and
    # two clients must never share one pack folder.
    if _period_folder_claimed_elsewhere(period, plain):
        return False
    if not folder.exists():
        return True
    from apps.engine.pack.names import holds_only_pack_outputs

    return holds_only_pack_outputs(folder)


def _reclaim_plain_period_folder(
    period, relative: Path, client_name: str, period_label: str, root: Path
) -> Path | None:
    """The clean folder a period stored under the old `` (<id>)`` name may move to.

    The ``(period id)`` suffix used to be unconditional, and a remembered
    ``output_dir`` is never revisited, so a period that got ``Jul 2026 (8)`` once
    kept that name for good - every CA who saw it read it as the eighth copy of
    July. The plain name is taken back only when it is demonstrably available and
    the numbered folder holds nothing but this app's own outputs. A folder that
    holds another period's pack or a file the CA put there is never moved, and in
    that case the period keeps the name it already has.
    """
    client_part = safe_folder_name(client_name) if client_name else f"Client {period.client_id}"
    period_part = safe_folder_name(period_label) if period_label else "Period"
    numbered = Path(client_part) / f"{period_part} ({period.id})"
    if relative != numbered:
        return None
    plain = Path(client_part) / period_part
    if not _plain_period_folder_is_free(period, plain, root):
        return None
    plain_folder = root / plain
    if plain_folder.exists():
        # Already this period's own folder (a rename whose note was not saved,
        # or an older build's interrupted run): adopt it, move nothing.
        if _period_folder_owner(plain_folder) == int(period.id):
            return plain
        # Two of this app's own packs cannot be merged without choosing which
        # workbook is current, so nothing is touched.
        return None
    numbered_folder = root / numbered
    if numbered_folder.exists():
        from apps.engine.pack.names import holds_only_pack_outputs

        if not holds_only_pack_outputs(numbered_folder):
            return None
    return plain


def _period_folder_claimed_elsewhere(period, plain: Path) -> bool:
    """True when another period's stored ``output_dir`` is exactly *plain*."""
    try:
        from sqlalchemy import inspect as sa_inspect

        session = sa_inspect(period).session
    except Exception:  # noqa: BLE001 - a detached period has no other rows to ask
        return False
    if session is None:
        return False
    try:
        from apps.engine.db import Period

        return (
            session.query(Period.id)
            .filter(Period.output_dir == plain.as_posix(), Period.id != int(period.id))
            .first()
            is not None
        )
    except Exception:  # noqa: BLE001 - never fail a pack over the naming check
        return False


def _period_folder_owner(folder: Path) -> int | None:
    """The period id recorded in *folder*'s own pack summary, when there is one."""
    try:
        raw = (folder / "pack_summary.json").read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    try:
        summary = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(summary, dict):
        return None
    try:
        return int(summary.get("period_id"))
    except (TypeError, ValueError):
        return None


def _stored_relative(period) -> Path | None:
    raw = str(getattr(period, "output_dir", "") or "").strip()
    if not raw:
        return None
    relative = Path(raw)
    if relative.is_absolute() or any(part in ("..", "") for part in relative.parts):
        raise OSError("A pack folder is linked or is not a folder.")
    return relative


def _remember_period_dir(period, relative: Path) -> None:
    """Store the chosen folder on the period when the row is still attached."""
    try:
        from sqlalchemy import inspect as sa_inspect

        session = sa_inspect(period).session
    except Exception:  # noqa: BLE001 - a detached period simply is not persisted
        session = None
    if session is None:
        return
    try:
        period.output_dir = relative.as_posix()
        session.commit()
    except Exception:  # noqa: BLE001 - the folder still works without the note
        session.rollback()


def _period_client_name(period) -> str:
    """The client's name, when the row is attached to a session."""
    try:
        from sqlalchemy import inspect as sa_inspect

        session = sa_inspect(period).session
    except Exception:  # noqa: BLE001 - a detached period has no client to read
        session = None
    if session is None:
        return ""
    try:
        from apps.engine.db import Client

        client = session.get(Client, period.client_id)
        return str(getattr(client, "name", "") or "") if client is not None else ""
    except Exception:  # noqa: BLE001 - the name is a nicety, not a requirement
        return ""


_FALLBACK_PACK_LIBRARY_IDS: dict[str, str] = {}


def _fallback_library_id() -> str:
    """Stable stand-in for pack_library_id when settings cannot be written."""
    try:
        seed = os.path.normcase(str(get_library_path().resolve()))
    except OSError:
        seed = os.path.normcase(str(get_library_path()))
    return hashlib.sha256(seed.encode("utf-8", "surrogatepass")).hexdigest()[:32]


def isolated_period_output_dir(period, *, create: bool = False) -> Path:
    """Address a pack by library, client and immutable period identity.

    A period keeps the folder it was first given. New periods get a readable
    ``<client>/<period>`` path; anything written before that change keeps
    resolving through the old opaque path, so no existing pack moves. A period
    still stored under the old ``<client>/<period> (<id>)`` name reclaims the
    clean name when it is next written (``create``), and only when that folder
    is free or holds nothing but this app's own files.
    """
    if period is None or not period.client_id or not period.id or period.created_at is None:
        raise OSError("That client period could not be found.")
    with _SAVE_LOCK:
        library_id = load_settings().get("pack_library_id")
        if not isinstance(library_id, str) or not re.fullmatch(r"[0-9a-f]{32}", library_id):
            fallback_key = _settings_cache_key(settings_path())
            cached_fallback = _FALLBACK_PACK_LIBRARY_IDS.get(fallback_key)
            if cached_fallback:
                # Avoid paying the settings lock timeout again on every pack
                # path lookup during the same outage.
                library_id = cached_fallback
            else:
                library_id = uuid.uuid4().hex
                try:
                    save_settings({"pack_library_id": library_id})
                except OSError:
                    # settings.json can be locked by another handle (backup tool,
                    # scanner) or read-only. That is not a problem with the output
                    # folder: derive a stable id from the library path so packing
                    # can still proceed and never misreport the destination.
                    library_id = _fallback_library_id()
                    _FALLBACK_PACK_LIBRARY_IDS[fallback_key] = library_id
    root = (get_output_root() or (get_library_path() / "packs")).resolve()
    created = period.created_at.replace(tzinfo=None).isoformat(timespec="microseconds")
    identity = hashlib.sha256(created.encode("ascii")).hexdigest()[:16]
    legacy = _legacy_period_relative(period, library_id, identity)
    relative = _stored_relative(period)
    if relative is None:
        if (root / legacy).exists():
            # Packs already written under the old scheme stay where they are.
            relative = legacy
        else:
            client_name = _period_client_name(period)
            if client_name:
                relative = _friendly_period_relative(
                    period, client_name, period.label, root=root
                )
                if create:
                    _remember_period_dir(period, relative)
            else:
                relative = legacy
    elif create:
        reclaimed = _reclaim_plain_period_folder(
            period, relative, _period_client_name(period), period.label, root
        )
        if reclaimed is not None:
            numbered_folder, plain_folder = root / relative, root / reclaimed
            moved = True
            if not plain_folder.exists() and numbered_folder.exists():
                try:
                    # Move the folder itself: the pack and any Reconciliation
                    # workbook travel with it, and deleting the client still
                    # removes this period's client data from disk.
                    numbered_folder.rename(plain_folder)
                except OSError:
                    moved = False  # it stays where it is; the note still matches
            if moved:
                relative = reclaimed
                _remember_period_dir(period, relative)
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
