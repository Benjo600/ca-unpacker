from __future__ import annotations

import logging
from pathlib import Path

from apps.engine.db import (
    DataPack,
    ExtractedRow,
    Job,
    Period,
    StoredFile,
    get_session,
)
from apps.engine.dump import reparse_period
from apps.engine.library import resolve_storage_key, secure_unlink
from apps.engine.legacy_preview_cache import purge_previews
from apps.engine.periods import get_period
from apps.engine.pipeline import get_period_pack
from apps.engine.settings import isolated_period_output_dir

_log = logging.getLogger(__name__)

# A period that is mid-run must not be mutated underneath the parser.
_ACTIVE_JOB_STATUSES = ("queued", "routing", "parsing")


class FileRemovalError(ValueError):
    """Raised when one file cannot be removed without risking other data."""


def _snapshot(row: StoredFile) -> dict:
    """Capture every column so the row can be rebuilt if the rebuild fails."""
    return {column.name: getattr(row, column.name) for column in StoredFile.__table__.columns}


def _active_job(period_id: int) -> bool:
    session = get_session()
    try:
        return (
            session.query(Job)
            .filter(Job.period_id == period_id, Job.status.in_(_ACTIVE_JOB_STATUSES))
            .first()
            is not None
        )
    finally:
        session.close()


def _blob_path(snapshot: dict) -> Path | None:
    key = str(snapshot.get("storage_key") or "")
    if not key:
        return None
    try:
        return resolve_storage_key(key)
    except (OSError, ValueError):
        raise FileRemovalError("The stored source location is not valid. No files were removed.") from None


def _move_blob_aside(blob: Path | None) -> Path | None:
    """Park the stored copy next to itself so it can be put back on failure."""
    if blob is None or not blob.exists():
        return None
    backup = blob.with_name(blob.name + ".removing")
    try:
        backup.unlink(missing_ok=True)
        blob.replace(backup)
    except OSError as exc:
        raise FileRemovalError(
            "Could not remove this file because its stored copy is in use. "
            "Close it in Excel or another app and try again."
        ) from exc
    return backup


def _discard_backup(backup: Path | None) -> None:
    if backup is None:
        return
    try:
        secure_unlink(backup)
    except OSError:
        pass


def _restore_backup(blob: Path | None, backup: Path | None) -> None:
    if backup is None or blob is None:
        return
    try:
        if not blob.exists():
            backup.replace(blob)
    except OSError:
        pass


def _delete_rows(file_id: int, period_id: int) -> None:
    session = get_session()
    try:
        session.query(ExtractedRow).filter(ExtractedRow.file_id == file_id).delete()
        row = session.get(StoredFile, file_id)
        if row is not None:
            session.delete(row)
        session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
        raise
    finally:
        session.close()


def _restore_row(snapshot: dict) -> None:
    session = get_session()
    try:
        if session.get(StoredFile, snapshot["id"]) is None:
            session.add(StoredFile(**snapshot))
            session.commit()
    except Exception:
        try:
            session.rollback()
        except Exception:
            pass
    finally:
        session.close()


def _drop_pack_when_no_files_left(period_id: int) -> None:
    """A period with no files left has nothing to pack, so no pack should remain.

    The pre-flight gate leaves an existing pack untouched when it blocks, which is
    right for a bad run but wrong once the client's last file is removed.
    """
    session = get_session()
    try:
        remaining = (
            session.query(StoredFile).filter(StoredFile.period_id == period_id).count()
        )
        if remaining:
            return
        period = session.get(Period, period_id)
        session.query(DataPack).filter(DataPack.period_id == period_id).delete()
        session.commit()
    finally:
        session.close()
    if period is None:
        return
    folder = isolated_period_output_dir(period)
    if folder is None or not folder.exists():
        return
    for item in folder.iterdir():
        if item.is_file():
            try:
                secure_unlink(item)
            except OSError:
                pass


def _prune_stale_outputs(period_id: int, outputs: list[dict]) -> list[str]:
    """Drop Excels this period no longer produces, so removed rows cannot linger."""
    session = get_session()
    try:
        period = session.get(Period, period_id)
    finally:
        session.close()
    if period is None:
        return []
    dest_dir = isolated_period_output_dir(period)
    keep = {
        Path(str(item.get("path") or "")).resolve()
        for item in outputs
        if str(item.get("path") or "")
    }
    removed: list[str] = []
    for path in dest_dir.glob("*.xlsx"):
        if path.resolve() in keep:
            continue
        try:
            secure_unlink(path)
            removed.append(path.name)
        except OSError:
            pass
    return removed


def _blob_is_shared(snapshot: dict) -> bool:
    """True when another stored row still points at the same physical copy.

    Two rows can share one storage key (an old import stored the same bytes
    twice under one key). Parking that blob would break the file that stays.
    """
    key = str(snapshot.get("storage_key") or "")
    if not key:
        return False
    try:
        with get_session() as session:
            return (
                session.query(StoredFile.id)
                .filter(StoredFile.storage_key == key, StoredFile.id != int(snapshot["id"]))
                .first()
                is not None
            )
    except Exception:
        return False


def remove_period_file(file_id: int) -> dict:
    """Remove exactly one file from its period and rebuild that period's pack.

    Only the selected file's row, extracted rows, stored copy, crops and the
    period's regenerated Excels are touched. Every other file and its data stay
    as they were. The pack is rebuilt from the remaining files, so no removed
    rows survive in the database or in the generated workbook.
    """
    session = get_session()
    try:
        row = session.get(StoredFile, int(file_id))
        if row is None:
            raise FileRemovalError("File was not found. It may already be removed.")
        snapshot = _snapshot(row)
    finally:
        session.close()

    period_id = int(snapshot["period_id"])
    if get_period(period_id) is None:
        raise FileRemovalError("Period was not found.")
    if _active_job(period_id):
        raise FileRemovalError(
            "This period is still being processed. Wait for it to finish, then remove the file."
        )

    blob = _blob_path(snapshot)
    # A duplicate copy may reference the same stored bytes as the file that
    # stays; in that case the blob must not be parked or the survivor breaks.
    backup = None if _blob_is_shared(snapshot) else _move_blob_aside(blob)

    try:
        _delete_rows(int(snapshot["id"]), period_id)
        job = reparse_period(period_id)
        if job.get("blocked"):
            with get_session() as session:
                remaining = session.query(StoredFile.id).filter_by(period_id=period_id).first()
            if remaining or any(
                item.get("code") != "no_usable_rows"
                for item in ((job.get("preflight") or {}).get("blocking") or [])
            ):
                raise FileRemovalError(
                    "The pack could not be rebuilt without this file. The file was restored."
                )
    except Exception as exc:
        # Put the file back before reporting the failure.
        _restore_backup(blob, backup)
        _restore_row(snapshot)
        try:
            reparse_period(period_id)
        except Exception as reparse_exc:
            # The file is back but the packs are stale; the user is told only
            # "nothing was changed", so keep the real cause in the log.
            _log.warning(
                "Could not rebuild period %s after a failed removal (%s)",
                period_id,
                type(reparse_exc).__name__,
            )
        if isinstance(exc, FileRemovalError):
            raise
        raise FileRemovalError(
            "Could not remove this file. Nothing was changed."
        ) from exc

    _discard_backup(backup)
    purge_previews((int(snapshot["id"]),))

    _drop_pack_when_no_files_left(period_id)

    pack = get_period_pack(period_id)
    pruned = _prune_stale_outputs(period_id, (pack or {}).get("outputs") or [])

    return {
        "file_id": int(snapshot["id"]),
        "period_id": period_id,
        "original_name": snapshot.get("original_name"),
        "job": job,
        "pruned_outputs": pruned,
    }


def remove_duplicate_files(period_id: int) -> dict:
    """Delete the extra copies of documents stored twice in one period.

    Duplicate detection only stops a *new* import from adding the same bytes
    twice. Periods imported before it shipped still hold two copies, and the
    reconciliation then counts every record twice — it reports duplicates and
    matches nothing. Keep the earliest file (the copy the period was built
    around) and remove the rest through the normal removal path, so the rows,
    the stored copies and the rebuilt packs all stay in step.
    """
    period_key = int(period_id)
    if get_period(period_key) is None:
        raise FileRemovalError("Period was not found.")
    if _active_job(period_key):
        raise FileRemovalError(
            "This period is still being processed. Wait for it to finish, "
            "then remove the duplicates."
        )

    session = get_session()
    try:
        rows = (
            session.query(StoredFile)
            .filter(StoredFile.period_id == period_key)
            .order_by(StoredFile.id.asc())
            .all()
        )
        # Ascending id is the order the documents arrived, so the first file of
        # a group is the copy the period was originally built around.
        fingerprint = [
            (row.id, row.original_name, (row.content_sha256 or "").strip())
            for row in rows
        ]
    finally:
        session.close()

    seen: set[str] = set()
    extras: list[int] = []
    for file_id, _name, digest in fingerprint:
        if not digest:
            # Files imported before hashing shipped have no fingerprint; two of
            # those cannot be proven identical, so they are left alone.
            continue
        if digest in seen:
            extras.append(file_id)
        else:
            seen.add(digest)

    names: list[str] = []
    for file_id in extras:
        removed = remove_period_file(file_id)
        names.append(str(removed.get("original_name") or ""))

    return {"ok": True, "removed": len(names), "names": names}
