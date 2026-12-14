"""Undo insurance for output packs: snapshots, trash, and safe restore.

Snapshots and trash live under ``<library>/safety``. Restore work lives in a
transaction directory alongside the output folder so both renames stay on the
same volume. Soft failures and interrupted moves can put back the old folder.

The important guarantee is ``restore_snapshot``: the live folder is snapshotted
before it is touched, and if the swap fails half way the folder is put back
byte-for-byte as it was, so a partial restore never reaches the user.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import threading
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from apps.engine.library import get_library_path, packs_root

SAFETY_DIR_NAME = "safety"
SNAPSHOTS_DIR_NAME = "snapshots"
TRASH_DIR_NAME = "trash"
CONTENT_DIR_NAME = "content"
MANIFEST_NAME = "manifest.json"
FORMAT_NAME = "format.json"
VAULT_FORMAT = "vault-v1"
DAILY_REASON = "daily-packs-root"
DEFAULT_RETENTION_DAYS = 30
_RESTORE_LOCK = threading.RLock()


class UnsafeSafetyPath(ValueError):
    """The requested tree is not a self-contained folder of regular files."""


def _plain_stat(path: Path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise UnsafeSafetyPath("Previous versions cannot include linked folders or files.")
    if not (stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)):
        raise UnsafeSafetyPath("Previous versions can only include ordinary folders and files.")
    return info


def _check_ancestors(path: Path) -> None:
    for part in (*reversed(path.absolute().parents), path.absolute()):
        try:
            _plain_stat(part)
        except FileNotFoundError:
            continue


def _copy_plain_tree(source: Path, target: Path) -> None:
    """Copy only ordinary files; reject rather than silently make a partial backup."""
    _check_ancestors(source)
    _check_ancestors(target.parent)
    if not stat.S_ISDIR(_plain_stat(source).st_mode):
        raise UnsafeSafetyPath("Choose a folder for this previous version.")
    root = source.resolve(strict=True)

    def visit(src: Path, dst: Path) -> None:
        info = _plain_stat(src)
        if src.resolve(strict=True) != root / src.relative_to(source):
            raise UnsafeSafetyPath("A previous-version folder changed while being copied.")
        if stat.S_ISDIR(info.st_mode):
            dst.mkdir(exist_ok=False)
            for child in src.iterdir():
                visit(child, dst / child.name)
            return
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(src, flags), "rb") as incoming:
            current = os.fstat(incoming.fileno())
            if (
                not stat.S_ISREG(current.st_mode)
                or not os.path.samestat(info, current)
                or not os.path.samestat(_plain_stat(src), current)
                or src.resolve(strict=True) != root / src.relative_to(source)
            ):
                raise UnsafeSafetyPath("A previous-version file changed while being copied.")
            with dst.open("xb") as outgoing:
                shutil.copyfileobj(incoming, outgoing)
        os.utime(dst, ns=(info.st_atime_ns, info.st_mtime_ns))

    visit(source, target)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def safety_root() -> Path:
    return get_library_path() / SAFETY_DIR_NAME


def snapshots_root() -> Path:
    path = safety_root() / SNAPSHOTS_DIR_NAME
    _check_ancestors(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def trash_root() -> Path:
    path = safety_root() / TRASH_DIR_NAME
    _check_ancestors(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _new_id(when: datetime) -> str:
    return f"{when.strftime('%Y%m%dT%H%M%S')}-{uuid.uuid4().hex[:8]}"


def _valid_id(entry_id: str) -> str:
    text = str(entry_id or "").strip()
    if not text or any(ch in text for ch in '\\/:*?"<>|') or text in {".", ".."}:
        raise ValueError("That version was not found.")
    return text


def _write_manifest(folder: Path, manifest: dict, *, encrypt: bool = False) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / MANIFEST_NAME
    scratch = folder / f"{MANIFEST_NAME}.tmp"
    with scratch.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    scratch.replace(target)
    if encrypt:
        _encrypt_file_in_place(target, folder / f"{MANIFEST_NAME}.vault")
        _write_format_marker(folder, manifest)


def _read_manifest(folder: Path) -> dict | None:
    marker = _read_format_marker(folder)
    if marker == VAULT_FORMAT:
        path = folder / f"{MANIFEST_NAME}.vault"
        if not path.is_file():
            return None
        try:
            import json as _json

            from apps.engine import private_staging, vault

            with private_staging.TemporaryDirectory("workbook") as tmp:
                plain = Path(tmp) / "manifest.json"
                vault.decrypt_file(path, plain)
                data = _json.loads(plain.read_text(encoding="utf-8"))
        except Exception:
            return None
        return data if isinstance(data, dict) else None
    path = folder / MANIFEST_NAME
    _check_ancestors(path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _write_format_marker(folder: Path, manifest: dict) -> None:
    marker = {
        "format": VAULT_FORMAT,
        "id": str(manifest.get("id") or folder.name),
        "created_at": str(manifest.get("created_at") or ""),
    }
    path = folder / FORMAT_NAME
    scratch = folder / f"{FORMAT_NAME}.tmp"
    scratch.write_text(json.dumps(marker, indent=2), encoding="utf-8")
    scratch.replace(path)


def _read_format_marker(folder: Path) -> str:
    path = folder / FORMAT_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(data.get("format") or "") if isinstance(data, dict) else ""


def _encrypt_file_in_place(path: Path, target: Path | None = None) -> None:
    """Encrypt one snapshot file, verifying the output before replacing it."""
    from apps.engine import vault

    target = target or path
    scratch = path.with_name(path.name + ".enc-tmp")
    info = vault.encrypt_file(path, scratch)
    check = path.with_name(path.name + ".verify")
    try:
        got = vault.decrypt_file(scratch, check)
    finally:
        check.unlink(missing_ok=True)
    if got != info["sha256"]:
        scratch.unlink(missing_ok=True)
        raise ValueError("A snapshot file did not verify after encryption.")
    os.replace(scratch, target)
    if target != path:
        path.unlink(missing_ok=True)


def snapshot_is_encrypted(snapshot_id: str) -> bool:
    """Whether this snapshot is stored encrypted (legacy ones are not)."""
    folder = snapshots_root() / _valid_id(snapshot_id)
    return _read_format_marker(folder) == VAULT_FORMAT


def _folder_report(path: Path) -> tuple[list[str], int]:
    """Return (relative file names, total bytes) so a manifest says what it holds."""
    names: list[str] = []
    total = 0
    for item in sorted(path.rglob("*")):
        if not item.is_file():
            continue
        names.append(item.relative_to(path).as_posix())
        try:
            total += item.stat().st_size
        except OSError:
            pass
    return names, total


def _is_empty(path: Path) -> bool:
    try:
        return not any(path.iterdir())
    except OSError:
        return True


def _guard_source(path: Path) -> Path:
    """Only ever copy or move a real folder that is outside the safety area."""
    source = Path(path)
    _check_ancestors(source)
    if not source.exists():
        raise ValueError("That folder does not exist.")
    if not source.is_dir():
        raise ValueError("Only a folder can be snapshotted.")
    resolved = source.resolve()
    safety = safety_root().resolve()
    if (
        resolved == safety
        or resolved.is_relative_to(safety)
        or safety.is_relative_to(resolved)
    ):
        raise ValueError(
            "That folder holds the app's own previous versions, so it cannot be copied there."
        )
    return source


def _parse_created(manifest: dict) -> datetime | None:
    raw = str(manifest.get("created_at") or "")
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def snapshot(
    path: str | Path,
    *,
    reason: str = "manual",
    now: datetime | None = None,
    purge_first: bool = True,
    encrypt: bool = False,
) -> dict | None:
    """Copy a pack folder into the snapshot area with a small JSON manifest.

    Returns ``None`` when there is nothing to protect (missing or empty folder),
    so callers can snapshot unconditionally before writing.
    """
    source = Path(path)
    _check_ancestors(source)
    if not source.exists() or not source.is_dir() or _is_empty(source):
        return None
    source = _guard_source(source)
    when = now or utcnow()
    folder = snapshots_root() / _new_id(when)
    folder.mkdir(parents=True, exist_ok=False)
    content = folder / CONTENT_DIR_NAME
    try:
        _copy_plain_tree(source, content)
        names, total = _folder_report(content)
        manifest = {
            "kind": "snapshot",
            "id": folder.name,
            "created_at": when.isoformat(),
            "reason": str(reason or "manual"),
            "source": str(source),
            "file_count": len(names),
            "byte_count": total,
            "files": names,
            "encrypted": bool(encrypt),
        }
        if encrypt:
            for item in content.rglob("*"):
                if item.is_file():
                    _encrypt_file_in_place(item)
        _write_manifest(folder, manifest, encrypt=encrypt)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    if purge_first:
        try:
            purge(now=when)
        except (OSError, ValueError):
            pass  # housekeeping must never fail a snapshot
    return manifest


def _entries(root: Path) -> list[dict]:
    entries: list[dict] = []
    if not root.exists():
        return entries
    for folder in root.iterdir():
        if not folder.is_dir():
            continue
        try:
            manifest = _read_manifest(folder)
        except (OSError, UnsafeSafetyPath):
            continue
        if manifest is None:
            continue
        manifest.setdefault("id", folder.name)
        entries.append(manifest)
    entries.sort(key=lambda item: str(item.get("created_at") or ""), reverse=True)
    return entries


def _normalise_target(value: object) -> str:
    """A path form that survives short names, symlinks and Windows case."""
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        return str(Path(text).resolve()).casefold()
    except (OSError, ValueError):
        return text.casefold()


def list_snapshots(target: str | Path | None = None) -> list[dict]:
    """Newest-first snapshot manifests, optionally only those of one folder."""
    entries = _entries(snapshots_root())
    if target is None:
        return entries
    wanted = _normalise_target(target)
    if not wanted:
        return []
    return [
        item
        for item in entries
        if _normalise_target(item.get("source")) == wanted
    ]


def list_trash() -> list[dict]:
    return _entries(trash_root())


def purge(
    retention_days: int | None = None, *, now: datetime | None = None
) -> list[str]:
    """Remove snapshots older than the retention window.

    Safe to call repeatedly and opportunistically.  The trash area is never
    purged here: setting a folder aside is a user's undo, not a cache.
    """
    if retention_days is None:
        from apps.engine.settings import get_snapshot_retention_days

        retention_days = get_snapshot_retention_days()
    days = int(retention_days)
    if days < 1:
        raise ValueError("Keep previous versions for at least one day.")
    cutoff = (now or utcnow()) - timedelta(days=days)
    removed: list[str] = []
    root = safety_root() / SNAPSHOTS_DIR_NAME
    _check_ancestors(root)
    if not root.exists():
        return removed
    for folder in sorted(root.iterdir()):
        if not folder.is_dir():
            continue
        try:
            manifest = _read_manifest(folder) or {}
        except (OSError, UnsafeSafetyPath):
            continue
        created = _parse_created(manifest)
        if created is None:
            try:
                created = datetime.fromtimestamp(folder.stat().st_mtime, tz=timezone.utc)
            except OSError:
                continue
        if created >= cutoff:
            continue
        try:
            shutil.rmtree(folder)
        except OSError:
            continue
        removed.append(folder.name)
    return removed


def daily_snapshot_done(*, now: datetime | None = None) -> bool:
    """True when the full packs-root snapshot for this day already exists."""
    today = (now or utcnow()).astimezone(timezone.utc).date()
    for item in list_snapshots():
        if str(item.get("reason") or "") != DAILY_REASON:
            continue
        created = _parse_created(item)
        if created is not None and created.astimezone(timezone.utc).date() == today:
            return True
    return False


def ensure_daily_snapshot(*, now: datetime | None = None) -> dict | None:
    """Snapshot the whole packs root at most once a day; ``None`` when already done."""
    if daily_snapshot_done(now=now):
        return None
    return snapshot(packs_root(), reason=DAILY_REASON, now=now)


def trash(
    path: str | Path,
    *,
    reason: str = "manual",
    now: datetime | None = None,
) -> dict:
    """Move a folder into the trash area, keeping a manifest of where it came from."""
    source = _guard_source(Path(path))
    if _is_empty(source):
        raise ValueError("That folder is empty, so there is nothing to set aside.")
    when = now or utcnow()
    names, total = _folder_report(source)
    folder = trash_root() / _new_id(when)
    folder.mkdir(parents=True, exist_ok=False)
    content = folder / CONTENT_DIR_NAME
    try:
        shutil.move(str(source), str(content))
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    manifest = {
        "kind": "trash",
        "id": folder.name,
        "created_at": when.isoformat(),
        "reason": str(reason or "manual"),
        "source": str(source),
        "file_count": len(names),
        "byte_count": total,
        "files": names,
    }
    try:
        _write_manifest(folder, manifest)
    except BaseException:
        try:
            shutil.move(str(content), str(source))
        except OSError:
            pass
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return manifest


def restore_from_trash(entry_id: str, *, now: datetime | None = None) -> dict:
    """Put a folder from the trash back where it came from."""
    ident = _valid_id(entry_id)
    folder = trash_root() / ident
    manifest = _read_manifest(folder)
    if manifest is None:
        raise ValueError("That folder is not in the trash.")
    content = folder / CONTENT_DIR_NAME
    if not content.is_dir():
        raise ValueError("That folder has already been put back.")
    target = Path(str(manifest.get("source") or ""))
    if not str(target):
        raise ValueError("The original location of that folder was not recorded.")
    if target.exists():
        if not target.is_dir() or not _is_empty(target):
            raise ValueError(
                f"{target.name} is back in place already, so this copy was left in the trash."
            )
        target.rmdir()
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(content), str(target))
    restored_at = (now or utcnow()).isoformat()
    manifest["restored_at"] = restored_at
    try:
        _write_manifest(folder, manifest)
    except OSError:
        pass
    return {
        "id": ident,
        "path": str(target),
        "restored_at": restored_at,
        "file_count": manifest.get("file_count"),
    }


def _restore_dir(target: Path) -> Path:
    key = hashlib.sha256(os.fsencode(os.path.normcase(target.name))).hexdigest()[:24]
    return target.parent / f".ca_unpacker_transaction_{key}"


def _cleanup_restore(work: Path) -> None:
    # Preserve the journal until old/staged data has been dealt with. A crash
    # during cleanup then cannot make a committed install look uncommitted.
    for path in (work / "previous", work / "staging"):
        if path.exists():
            shutil.rmtree(path)
    for name in ("committed", f"{MANIFEST_NAME}.tmp", MANIFEST_NAME):
        (work / name).unlink(missing_ok=True)
    work.rmdir()


def recover_interrupted_restore(target: str | Path) -> None:
    """Recover an interrupted swap without reopening a snapshot."""
    destination = Path(target)
    with _RESTORE_LOCK:
        _check_ancestors(destination)
        work = _restore_dir(destination)
        _check_ancestors(work)
        if not work.exists():
            return
        manifest = _read_manifest(work)
        if manifest != {"kind": "pack-restore-v1", "target": destination.name}:
            if work.is_dir() and not any(work.iterdir()):
                work.rmdir()
                return
            raise ValueError("An unrecognized restore folder was left in the export directory.")
        previous = work / "previous"
        staging = work / "staging"
        committed = work / "committed"
        for path in (previous, staging, committed):
            _check_ancestors(path)
        installed = False
        if committed.is_file():
            with committed.open("rb") as marker:
                installed = marker.read(10) == b"installed"
        if previous.exists():
            if destination.exists() and staging.exists():
                # A different writer repopulated the destination. Keep both copies.
                raise ValueError("An interrupted restore needs attention; both copies were kept.")
            if not installed:
                if destination.exists():
                    destination.rename(staging)
                previous.rename(destination)
            elif not destination.exists():
                raise ValueError("A restored pack is missing; the earlier copy was kept.")
        _cleanup_restore(work)


def _swap_in(content: Path, target: Path) -> None:
    """Stage before touching live data, and roll back by rename rather than copying."""
    recover_interrupted_restore(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    work = _restore_dir(target)
    work.mkdir()
    staging = work / "staging"
    previous = work / "previous"
    installed = False
    try:
        _write_manifest(work, {"kind": "pack-restore-v1", "target": target.name})
        _copy_plain_tree(content, staging)
        if target.exists():
            target.rename(previous)
        staging.rename(target)
        installed = True
        with (work / "committed").open("xb") as handle:
            handle.write(b"installed")
            handle.flush()
            os.fsync(handle.fileno())
    except BaseException:
        # Failed staging leaves the current data untouched. Never repeat the
        # same large copy under disk pressure or move an untouched pack to Trash.
        if installed:
            target.rename(staging)
        if previous.exists():
            if not target.exists():
                previous.rename(target)
            else:
                raise  # Preserve both copies for recovery/inspection.
        try:
            _cleanup_restore(work)
        except OSError:
            pass  # Leave the journal in place for a later retry.
        raise
    try:
        _cleanup_restore(work)
    except OSError:
        pass  # The committed swap is valid; recovery can retry housekeeping.


def restore_snapshot(
    snapshot_id: str,
    target: str | Path,
    *,
    now: datetime | None = None,
    protect_current: bool = True,
) -> dict:
    """Roll a pack folder back to a snapshot, transactionally.

    A snapshot of the live folder is taken first.  If the restore fails part way
    the live folder is returned to that pre-restore state and an error is
    raised, so the user always keeps whichever pack they had.

    ``protect_current=False`` is for callers that are undoing their own failed
    run: the live folder is then a half-written pack with nothing worth keeping.
    """
    ident = _valid_id(snapshot_id)
    folder = snapshots_root() / ident
    manifest = _read_manifest(folder)
    if manifest is None:
        raise ValueError("That version was not found.")
    content = folder / CONTENT_DIR_NAME
    if not content.is_dir():
        raise ValueError("That version is incomplete and cannot be restored.")
    destination = Path(target)
    encrypted = _read_format_marker(folder) == VAULT_FORMAT
    with _RESTORE_LOCK:
        recover_interrupted_restore(destination)
        previous = (
            # Don't expire the exact version the user picked during the swap.
            snapshot(destination, reason=f"before-restore:{ident}", now=now, purge_first=False)
            if protect_current
            else None
        )
        try:
            if encrypted:
                from apps.engine import private_staging, vault

                with private_staging.TemporaryDirectory("workbook") as tmp:
                    staging = Path(tmp) / "content"
                    staging.mkdir()
                    for item in content.rglob("*"):
                        if not item.is_file():
                            continue
                        out = staging / item.relative_to(content)
                        out.parent.mkdir(parents=True, exist_ok=True)
                        # Raises on a wrong key, corruption or a hash mismatch
                        # before anything is swapped into the live folder.
                        vault.decrypt_file(item, out)
                    _swap_in(staging, destination)
            else:
                _swap_in(content, destination)
        except UnsafeSafetyPath:
            raise
        except OSError as exc:
            raise ValueError(
                "That version could not be restored. Check the export folder and available disk space. "
                "Any earlier copies were kept for recovery."
            ) from exc
    return {
        "id": ident,
        "path": str(destination),
        "restored_at": (now or utcnow()).isoformat(),
        "pre_restore_snapshot_id": previous["id"] if previous else None,
        "encrypted": encrypted,
        "warning": (
            ""
            if encrypted
            else "This is an older unencrypted snapshot; it was stored before "
                 "encryption was added. It restores as it is."
        ),
    }


def _publish_dir(target: Path) -> Path:
    restore_dir = _restore_dir(target)
    return restore_dir.with_name(restore_dir.name + "_publish")


def begin_pack_publish(target: Path, generation: str) -> Path:
    with _RESTORE_LOCK:
        work = _publish_dir(target)
        _check_ancestors(work)
        work.mkdir()
        try:
            _write_manifest(work, {"kind": "pack-publish-v1", "target": target.name, "generation": generation})
            staging = work / "staging"
            staging.mkdir()
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise
        return staging


def seal_pack_publish(target: Path, staging: Path, names: set[str]) -> None:
    with _RESTORE_LOCK:
        work = _publish_dir(target)
        manifest = _read_manifest(work)
        if staging != work / "staging" or not manifest or manifest.get("kind") != "pack-publish-v1":
            raise ValueError("Pack publication journal is incomplete.")
        files = {}
        for path in staging.iterdir():
            info = _plain_stat(path)
            if not stat.S_ISREG(info.st_mode):
                raise ValueError("Pack staging contains an unexpected non-file entry.")
            if path.name not in names:
                path.unlink()  # Only unreferenced files from this new run.
                continue
            with path.open("r+b") as handle:
                os.fsync(handle.fileno())
            files[path.name] = info.st_size
        if set(files) != names or any(size <= 0 for size in files.values()):
            raise OSError("Pack staging did not contain every completed output.")
        _write_manifest(work, {**manifest, "files": files})


def recover_interrupted_publish(target: Path, expected_generation: str | None) -> None:
    """Finish only the directory swap authorized by the committed SQLite generation."""
    with _RESTORE_LOCK:
        work = _publish_dir(target)
        _check_ancestors(target)
        _check_ancestors(work)
        if not work.exists():
            return
        staging = work / "staging"
        previous = work / "previous"
        _check_ancestors(staging)
        _check_ancestors(previous)
        manifest = _read_manifest(work)
        if manifest is None and work.is_dir() and all(p.name == f"{MANIFEST_NAME}.tmp" for p in work.iterdir()):
            _cleanup_restore(work)
            return
        if (not manifest or manifest.get("kind") != "pack-publish-v1" or manifest.get("target") != target.name
                or not isinstance(manifest.get("generation"), str)):
            raise ValueError("Unrecognized pack publication journal; earlier copies were kept.")
        if manifest["generation"] != expected_generation:
            if previous.exists():
                if target.exists():
                    raise ValueError("Pack publication conflicts with the saved workspace; both copies were kept.")
                previous.rename(target)
            _cleanup_restore(work)
            return
        files = manifest.get("files")
        candidate = staging if staging.exists() else target
        if (not isinstance(files, dict) or "pack_summary.json" not in files or not candidate.is_dir()
                or {p.name for p in candidate.iterdir()} != set(files)):
            raise ValueError("The committed pack is incomplete; earlier copies were kept.")
        for path in candidate.iterdir():
            info = _plain_stat(path)
            if not stat.S_ISREG(info.st_mode) or files[path.name] != info.st_size:
                raise ValueError("The committed pack is incomplete; earlier copies were kept.")
        summary = json.loads((candidate / "pack_summary.json").read_text(encoding="utf-8"))
        if not isinstance(summary, dict) or summary.get("generation") != expected_generation:
            raise ValueError("The staged pack's generation did not match the database.")
        if staging.exists():
            if target.exists():
                if previous.exists():
                    raise ValueError("The export folder changed during publication; both copies were kept.")
                target.rename(previous)
            try:
                staging.rename(target)
            except OSError:
                if previous.exists() and not target.exists():
                    previous.rename(target)
                raise
        try:
            _cleanup_restore(work)
        except OSError:
            pass
