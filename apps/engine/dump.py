from __future__ import annotations

import hashlib
import inspect
import json
import logging
import mimetypes
import os
import re
import shutil
import stat
import threading
import time
import uuid
from contextlib import ExitStack, contextmanager
from threading import RLock
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from apps.engine import archives
from apps.engine.currency import currency_label, is_known
from apps.engine.db import (
    DataPack,
    ExtractedRow,
    Job,
    Period,
    StoredFile,
    get_session,
    utcnow,
)
from apps.engine.license import (
    _QUOTA_MESSAGE,
    assert_can_ingest,
    get_license_status,
    receipt_already_recorded,
    record_ingested,
)
from apps.engine.kinds import KIND_LABELS, KINDS
from apps.engine.library import files_root, get_library_path, resolve_storage_key
from apps.engine.outcomes import (
    derive_job_status,
    failed_file_outcome,
    pdf_review_outcome,
    persist_file_outcome,
)
from apps.engine.parse_budget import BudgetExceeded, ParseCancelled, parsing_budget
from apps.engine.pdf_passwords import redact_known_passwords
from apps.engine.periods import get_period
from apps.engine.preflight import load_report

if TYPE_CHECKING:  # the classifier is imported on first use, see classify_path
    from apps.engine.classifier import Classification

_log = logging.getLogger(__name__)

MAX_FILE_BYTES = 100 * 1024 * 1024
MAX_FOLDER_FILES = 400
MAX_SCAN_ENTRIES = 12_000
MAX_SCAN_DEPTH = 64
MAX_BATCH_BYTES = 1024 * 1024 * 1024
MAX_PERIOD_FILES = 2_000
MAX_PERIOD_BYTES = 2 * 1024 * 1024 * 1024
_SCAN_LIMIT = "This folder is too large to scan in one go. Choose smaller subfolders."
TRUNCATION_WARNING = "This folder had more than 400 files. Only the first 400 were imported."
INTERRUPTED_MESSAGE = (
    "This period was interrupted before it finished. Use Retry to process what "
    "is already here; add the files again only if some are still missing."
)
STALE_JOB_MINUTES = 30
_SKIP_NAMES = {"readme.md", "readme.txt", "thumbs.db", "desktop.ini"}
# A name on this list is never imported. Saying why, in the import outcome, is
# the difference between "where did my readme go?" and a run the CA trusts.
_SKIP_REASONS = {
    "readme.md": "this is a readme note, not an accounting document",
    "readme.txt": "this is a readme note, not an accounting document",
    "thumbs.db": "this is a Windows thumbnail cache, not a document",
    "desktop.ini": "this is a Windows folder setting, not a document",
}
_ACTIVE_JOB_STATUSES = ("queued", "routing", "parsing", "cancel_requested")
_FILE_OUTCOMES = ("processed", "needs_review", "failed", "unclassified")
_CANCEL_MESSAGE = "Processing was cancelled. Files already read were kept."


# The classifier and the parse pipeline are imported on first use. Between them
# they reach numpy, Pillow, openpyxl and the PDF engines — none of which a cold
# start needs, because startup only reconciles jobs, it never reads a document.
# The names stay at module scope because the ingestion tests replace them.


def classify_path(path: Path) -> Classification:
    from apps.engine.classifier import classify_path as run

    return run(path)


def parse_period_banks(period_id: int, job_id: int | None = None) -> dict | None:
    from apps.engine.pipeline import parse_period_banks as run

    return run(period_id, job_id)


class JobCancelled(Exception):
    """Raised inside a job when the user asked to cancel it."""


@dataclass(frozen=True)
class IntakePreflight:
    paths: list[Path]
    discovered_count: int
    accepted_count: int
    # One entry per archive that was opened: name, files inside, and every member
    # that was deliberately not taken (hidden, nested, oversized, encrypted).
    archives: list[dict] = field(default_factory=list)
    # Files intake recognises as "not a document" (a readme, a Windows cache
    # file) and never imports: name plus a one-line reason, so the import
    # summary can name them instead of leaving the CA to wonder.
    skipped: list[dict] = field(default_factory=list)


def _parse_id(value) -> int | None:
    """Return a positive integer id, or None for malformed/missing input."""
    if type(value) is int:
        return value if value > 0 else None
    if isinstance(value, str):
        text = value.strip()
        if text.isdigit():
            number = int(text)
            return number if number > 0 else None
    return None


def _file_dict(row: StoredFile) -> dict:
    kind = row.override_kind or row.detected_kind
    reason = row.classify_reason or ""
    reason_l = reason.lower()
    parse_outcome = getattr(row, "parse_outcome", "unclassified")
    try:
        parse_warnings = json.loads(getattr(row, "parse_warnings_json", "[]") or "[]")
    except (TypeError, ValueError):
        parse_warnings = []
    processed_at = getattr(row, "processed_at", None)
    try:
        currency_candidates = json.loads(
            getattr(row, "currency_candidates_json", "[]") or "[]"
        )
    except (TypeError, ValueError):
        currency_candidates = []
    currency_code = getattr(row, "currency_code", None)
    currency_status = getattr(row, "currency_status", None)
    currency_source = getattr(row, "currency_source", None)
    currency_confidence = getattr(row, "currency_confidence", None)
    currency_override = getattr(row, "currency_override", None)
    effective_code = currency_override or currency_code
    effective_status = "confirmed" if currency_override else currency_status
    effective_source = "manual_override" if currency_override else currency_source
    effective_confidence = 1.0 if currency_override else currency_confidence
    currency_info = {
        "currency_code": effective_code,
        "currency_status": effective_status,
        "currency_source": effective_source,
        "currency_confidence": effective_confidence,
        "currency_candidates": currency_candidates
        if isinstance(currency_candidates, list)
        else [],
        "currency_override": currency_override,
        "currency_detected_code": currency_code,
        "currency_detected_status": currency_status,
        "currency_ambiguous": effective_status == "ambiguous",
    }
    currency_info["currency_label"] = currency_label(currency_info)
    parse_failed = (
        parse_outcome == "failed"
        or getattr(row, "parse_reason_code", None) in {"parser_error", "no_rows"}
        or reason_l.startswith("could not parse")
        or "no rows extracted" in reason_l
        or "no line items" in reason_l
        or "unreadable" in reason_l
    )
    return {
        "id": row.id,
        "job_id": row.job_id,
        "period_id": row.period_id,
        "original_name": row.original_name,
        "size": row.size,
        "storage_key": row.storage_key,
        "content_sha256": getattr(row, "content_sha256", None),
        "detected_kind": row.detected_kind,
        "override_kind": row.override_kind,
        "kind": kind,
        "kind_label": KIND_LABELS.get(kind, kind),
        "confidence": row.confidence,
        "classify_reason": reason,
        "parse_outcome": parse_outcome,
        "parse_reason_code": getattr(row, "parse_reason_code", None),
        "parse_reason_message": getattr(row, "parse_reason_message", None),
        "parse_row_count": getattr(row, "parse_row_count", 0),
        "parse_warnings": parse_warnings if isinstance(parse_warnings, list) else [],
        "parser_id": getattr(row, "parser_id", None),
        "parser_version": getattr(row, "parser_version", None),
        "processed_at": processed_at.isoformat() if processed_at else None,
        **currency_info,
        "needs_review": parse_outcome == "needs_review"
        or parse_failed
        or (parse_outcome == "unclassified" and kind == "unknown")
        or (kind == "unknown" and row.override_kind is None),
        "needs_password": getattr(row, "parse_reason_code", None) == "password_required"
        or "password" in reason_l,
        "parse_failed": parse_failed,
        "duplicate_content": "duplicate content of" in reason_l,
    }


def _outcome_counts(rows: list[StoredFile]) -> dict[str, int]:
    """Return the complete, stable set of terminal file-outcome totals."""
    counts = {outcome: 0 for outcome in _FILE_OUTCOMES}
    for row in rows:
        outcome = getattr(row, "parse_outcome", "unclassified")
        counts[outcome if outcome in counts else "unclassified"] += 1
    return counts


def _warnings_from_files(file_dicts: list[dict], extra: list[str] | None = None) -> list[str]:
    warnings = [
        f"{item['original_name']}: {item['classify_reason']}"
        for item in file_dicts
        if item.get("parse_failed")
    ]
    if extra:
        for message in extra:
            if message and message not in warnings:
                warnings.append(message)
    return warnings


def list_period_files(period_id: int) -> list[dict]:
    key = _parse_id(period_id)
    if key is None:
        return []
    session = get_session()
    try:
        rows = (
            session.query(StoredFile)
            .filter(StoredFile.period_id == key)
            .order_by(StoredFile.created_at.asc())
            .all()
        )
        return [_file_dict(row) for row in rows]
    finally:
        session.close()


def get_job(job_id: int) -> dict | None:
    key = _parse_id(job_id)
    if key is None:
        return None
    session = get_session()
    try:
        job = session.get(Job, key)
        if job is None:
            return None
        files = (
            session.query(StoredFile)
            .filter(StoredFile.period_id == job.period_id)
            .order_by(StoredFile.id.asc())
            .all()
        )
        file_dicts = [_file_dict(row) for row in files]
        extra = []
        if (job.error_message or "") == TRUNCATION_WARNING:
            extra.append(TRUNCATION_WARNING)
        if (job.error_message or "").startswith("Archive review:"):
            extra.append(job.error_message)
        try:
            skipped_duplicates = json.loads(
                getattr(job, "intake_duplicate_names_json", "[]") or "[]"
            )
        except (TypeError, ValueError):
            skipped_duplicates = []
        if not isinstance(skipped_duplicates, list):
            skipped_duplicates = []
        # Separate from the duplicates on purpose: these files were never in
        # the period, they were recognised as "not a document" and left out.
        # Telling the CA which ones, and why, is what keeps the count honest.
        try:
            skipped_non_documents = json.loads(
                getattr(job, "intake_skipped_names_json", "[]") or "[]"
            )
        except (TypeError, ValueError):
            skipped_non_documents = []
        if not isinstance(skipped_non_documents, list):
            skipped_non_documents = []
        skipped_non_documents = [
            item for item in skipped_non_documents if isinstance(item, dict) and item.get("name")
        ]
        extra.extend(
            f"{item['name']}: {item.get('reason') or 'this is not a document'}, so it was not imported."
            for item in skipped_non_documents
        )
        report = load_report(job.period_id)
        # The parser rebuilds the period, including previous imports.
        # Count only outcomes recorded since this job began, not all
        # historical outcomes shown by outcome_counts or billed usage.
        # Files carry the job that imported them, so that is the run's own set:
        # a refused import has none, and a re-import of one file has one.
        job_files = [file for file in files if file.job_id == job.id]
        run_outcomes = _outcome_counts(job_files)
        # A re-parse job imports nothing but still reports the period; leave the
        # run counts out so that summary keeps its period totals.
        report_run_counts = bool(job_files) or bool(skipped_duplicates) or job.status in {"failed", "cancelled"}
        return {
            "api_version": 1,
            "summary_scope": "period",
            "id": job.id,
            "period_id": job.period_id,
            "status": job.status,
            "error_message": job.error_message,
            "intake_discovered_count": job.intake_discovered_count,
            "intake_accepted_count": job.intake_accepted_count,
            "progress_files_total": len(files),
            "progress_files_checked": sum(
                1 for file in files if file.processed_at is not None and
                file.processed_at.replace(tzinfo=None) >= job.created_at.replace(tzinfo=None)
            ),
            "intake_duplicate_count": job.intake_duplicate_count,
            "skipped_duplicates": skipped_duplicates,
            "skipped_non_documents": skipped_non_documents,
            "outcome_counts": _outcome_counts(files),
            # The run banner talks about this import, so a refused or cancelled
            # import must not repeat the whole period's numbers.
            **({"run_outcome_counts": run_outcomes} if report_run_counts else {}),
            "files": file_dicts,
            # Warnings belong to this run: another job's failed file in the
            # same period must not appear on an unrelated job's report.
            "warnings": _warnings_from_files(
                [_file_dict(row) for row in job_files], extra
            ),
            "preflight": report.to_dict() if report else None,
            "blocked": bool(report and report.blocked),
        }
    finally:
        session.close()


class IntakeScanLimit(ValueError):
    pass


def _note_ignored(name: str, skipped: list[dict] | None) -> None:
    """Record a file that intake deliberately does not treat as a document."""
    if skipped is None:
        return
    entry = {"name": name, "reason": _SKIP_REASONS.get(name.lower(), "this is not a document")}
    if entry not in skipped:
        skipped.append(entry)


def _intake_candidates(raw_paths, *, allow_missing=False, check_cancel=None, skipped=None):
    """Walk directory entries lazily, with bounded work even in mostly empty trees."""
    visited = 0

    def tick():
        nonlocal visited
        visited += 1
        if visited > MAX_SCAN_ENTRIES:
            raise IntakeScanLimit(_SCAN_LIMIT)
        if check_cancel is not None and (visited == 1 or visited % 64 == 0):
            check_cancel()

    def walk(folder: Path, depth: int, *, root: bool = False):
        if depth > MAX_SCAN_DEPTH:
            raise IntakeScanLimit(_SCAN_LIMIT)
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    tick()
                    if entry.name.startswith(".") or entry.name.lower() in _SKIP_NAMES | {"__macosx"}:
                        if entry.name.lower() in _SKIP_NAMES:
                            _note_ignored(entry.name, skipped)
                        continue
                    try:
                        # Never follow directory links or Windows junctions.
                        if entry.is_symlink() or (os.name == "nt" and
                            getattr(entry.stat(follow_symlinks=False), "st_file_attributes", 0)
                            & stat.FILE_ATTRIBUTE_REPARSE_POINT
                        ):
                            continue
                        child = folder / entry.name
                        if entry.is_dir(follow_symlinks=False):
                            yield from walk(child, depth + 1)
                        elif entry.is_file(follow_symlinks=False):
                            yield child
                    except OSError:
                        if allow_missing:
                            yield folder / entry.name
                        else:
                            raise
        except FileNotFoundError:
            if allow_missing:
                yield folder
            elif root:
                raise ValueError("A selected folder no longer exists.") from None
        except OSError as exc:
            if allow_missing:
                yield folder
                return
            raise ValueError(
                f"Could not read the selected folder {folder.name!r}. Check its location and permissions."
            ) from exc

    for raw in raw_paths:
        tick()
        path = Path(raw)
        if path.name.startswith(".") or path.name.lower() in _SKIP_NAMES:
            if path.name.lower() in _SKIP_NAMES:
                _note_ignored(path.name, skipped)
            continue
        if any(part.lower() == "__macosx" for part in path.parts):
            continue
        try:
            info = path.stat()
        except FileNotFoundError:
            if not allow_missing:
                raise ValueError(f"Selected path no longer exists: {path}") from None
            yield path
            continue
        except OSError:
            if not allow_missing:
                raise
            yield path
            continue
        if stat.S_ISDIR(info.st_mode):
            yield from walk(path, 0, root=True)
        elif stat.S_ISREG(info.st_mode):
            yield path
        else:
            raise ValueError("The selection contains something that is not a regular file or folder.")


def _intake_key(path: Path) -> str:
    # normcase follows the host convention without confusing two Linux files
    # that differ only in case. Do not stat or resolve every candidate twice.
    return os.path.normcase(os.path.abspath(path))


def collect_inbox(raw_paths: list[str]) -> tuple[list[Path], bool]:
    collected: list[Path] = []
    seen: set[str] = set()
    try:
        for path in _intake_candidates(raw_paths, allow_missing=True):
            key = _intake_key(path)
            if key in seen or not path.is_file():
                continue
            if len(collected) >= MAX_FOLDER_FILES:
                return collected, True
            seen.add(key)
            collected.append(path)
    except IntakeScanLimit:
        return collected, True
    return collected, False


def preflight_paths(
    raw_paths: list[str], *, allow_missing: bool = False,
    check_cancel: Callable[[], None] | None = None, staging: ExitStack | None = None,
    zip_selections: dict | None = None,
) -> IntakePreflight:
    collected: list[Path] = []
    seen: set[str] = set()
    discovered_count = 0
    skipped: list[dict] = []
    for path in _intake_candidates(
        raw_paths, allow_missing=allow_missing, check_cancel=check_cancel, skipped=skipped
    ):
        discovered_count += 1
        key = _intake_key(path)
        if key in seen:
            continue
        if len(collected) >= MAX_FOLDER_FILES:
            raise ValueError(f"Choose at most {MAX_FOLDER_FILES} files at a time. No files were imported.")
        if not allow_missing and path.suffix.lower() == ".xls" and path.is_file():
            from apps.engine.parsers.office import anydoc_available

            if not anydoc_available():
                raise ValueError(
                    "Legacy .xls files need the office-document reader, which is not "
                    "installed. Export the file as .xlsx or .csv and try again."
                )
        seen.add(key)
        collected.append(path)

    collected, archive_reports = archives.expand_paths(
        collected, max_files=MAX_FOLDER_FILES, max_bytes=MAX_BATCH_BYTES,
        check_cancel=check_cancel, staging=staging, selections=zip_selections,
    )
    return IntakePreflight(
        paths=collected,
        discovered_count=max(discovered_count, len(collected)),
        accepted_count=len(collected),
        archives=archive_reports,
        skipped=skipped,
    )


def collect_paths(raw_paths: list[str]) -> list[Path]:
    return collect_inbox(raw_paths)[0]


def _user_job_error(exc: BaseException) -> str:
    if isinstance(exc, ValueError):
        text = str(exc).strip() or "Something went wrong with this dump."
    elif isinstance(exc, OSError):
        text = "Could not read or write a file for this dump."
    else:
        raw = str(exc).strip()
        if (not raw) or "traceback (most recent call last)" in raw.lower() or raw.count("\n") > 2:
            text = "Could not process these files."
        else:
            text = raw.splitlines()[0]
    return redact_known_passwords(text)[:500]


def fail_job(job_id: int, message: str) -> None:
    session = get_session()
    try:
        job = session.get(Job, job_id)
        if job is None or job.status in {"done", "done_with_warnings", "failed", "cancelled"}:
            return
        job.status = "failed"
        job.error_message = redact_known_passwords(message or "Could not process these files.")[:500]
        job.finished_at = utcnow()
        session.commit()
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        # A job left in "parsing" blocks its period for good, so never lose
        # this one without a trace.
        _log.warning("Could not mark job %s as failed (%s)", job_id, type(exc).__name__)
    finally:
        session.close()


def cancel_job(job_id: int) -> dict:
    """Ask a running job to stop at the next file boundary.

    Cancellation is cooperative: the ingest/parse loops check the flag between
    files, so a page already being parsed finishes and its results are kept.
    """
    key = _parse_id(job_id)
    if key is None:
        raise ValueError("Job was not found.")
    session = get_session()
    try:
        job = session.get(Job, key)
        if job is None:
            raise ValueError("Job was not found.")
        if job.status not in _ACTIVE_JOB_STATUSES:
            return {"id": job.id, "status": job.status, "cancelled": False}
        job.status = "cancel_requested"
        session.commit()
        return {"id": job.id, "status": job.status, "cancelled": True}
    finally:
        session.close()


def job_cancel_requested(job_id: int | None) -> bool:
    key = _parse_id(job_id)
    if key is None:
        return False
    session = get_session()
    try:
        job = session.get(Job, key)
        return bool(job is not None and job.status == "cancel_requested")
    except Exception:
        return False
    finally:
        session.close()


def finish_cancelled_job(job_id: int, *, usage_session=None) -> None:
    """Mark a cancelled job terminal, keeping files already processed."""
    key = _parse_id(job_id)
    if key is None:
        return
    session = get_session()
    try:
        job = session.get(Job, key)
        if job is None or job.status != "cancel_requested":
            return
        # Charge only the files already copied before the cancel, and record
        # the charge before the terminal "cancelled" status is committed.
        # The deterministic per-job receipt keeps a retry from charging twice.
        try:
            _charge_stored_rows(session, job.id, usage_session)
        except ValueError as exc:
            if not _is_quota_refusal(exc):
                raise
            # Concurrent imports consumed the allowance: do not keep or charge
            # files that would push the plan limit over; refuse this cancel.
            _discard_job_intake(session, job.id)
            job = session.get(Job, key) or job
            job.status = "failed"
            job.error_message = _QUOTA_MESSAGE
            job.finished_at = utcnow()
            session.commit()
            return
        if job.status != "cancel_requested":
            return
        session.query(StoredFile).filter(
            StoredFile.job_id == job.id,
            StoredFile.storage_key == "",
            StoredFile.processed_at.is_(None),
        ).delete(synchronize_session=False)
        job.status = "cancelled"
        job.error_message = _CANCEL_MESSAGE
        job.finished_at = utcnow()
        session.query(StoredFile).filter(StoredFile.job_id == job.id).update(
            {StoredFile.source_path: None, StoredFile.planned_sha256: None},
            synchronize_session=False,
        )
        session.commit()
        _delete_rollback_journal(job.id)
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        _log.warning("Could not mark job %s as cancelled (%s)", key, type(exc).__name__)
    finally:
        session.close()


def _as_naive_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def _mark_interrupted(session, job: Job) -> None:
    job.status = "failed"
    job.error_message = INTERRUPTED_MESSAGE
    job.finished_at = utcnow()

    # A restart frees the job, but its unregistered rows still appear in File
    # Review. Explain what happened without moving bytes, clearing copy intents,
    # or touching previously registered files or completed diagnoses.
    unregistered = session.query(StoredFile).filter(
        StoredFile.job_id == job.id,
        StoredFile.period_id == job.period_id,
        StoredFile.storage_key == "",
        StoredFile.processed_at.is_(None),
    )
    for row in unregistered:
        if row.pending_copy_key and row.pending_copy_sha256:
            message = "Import stopped before adding this file. Check for a local copy."
        else:
            message = "Import stopped before adding this file. Re-add the original if available."
        row.classify_reason = message
        persist_file_outcome(
            row,
            failed_file_outcome("interrupted_intake", message),
            processed_at=job.finished_at,
        )


_JOB_ADMISSION = RLock()
_RUNNING_JOBS: set[int] = set()
# Whether an external, unacknowledged output folder was already chosen when
# each active job was admitted. The bridge refuses that folder before starting
# a job, but a trusted direct-engine caller may still write there (the notice
# never blocks an engine pack). A folder switched to external/unacknowledged
# *after* admission must not be used silently by the already-running job.
_JOB_CONSENT_AT_ADMISSION: dict[int, bool] = {}


def _record_job_consent_at_admission(job_id: int) -> None:
    try:
        from apps.engine.settings import pack_export_warning_required

        required = bool(pack_export_warning_required())
    except Exception:  # noqa: BLE001 - admission must not fail on a settings read
        required = False
    with _JOB_ADMISSION:
        _JOB_CONSENT_AT_ADMISSION[int(job_id)] = required
        while len(_JOB_CONSENT_AT_ADMISSION) > 2000:
            oldest = next(iter(_JOB_CONSENT_AT_ADMISSION))
            _JOB_CONSENT_AT_ADMISSION.pop(oldest, None)


def _job_consent_required_at_admission(job_id) -> bool | None:
    key = _parse_id(job_id)
    if key is None:
        return None
    with _JOB_ADMISSION:
        return _JOB_CONSENT_AT_ADMISSION.get(key)


@contextmanager
def _claim_job(job_id: int):
    with _JOB_ADMISSION:
        with get_session() as session:
            job = session.get(Job, job_id)
            if job is None or job.status not in _ACTIVE_JOB_STATUSES:
                raise ValueError("This import is no longer active. Start a new import.")
        if job_id in _RUNNING_JOBS:
            raise ValueError("This import is already running.")
        _RUNNING_JOBS.add(job_id)
    try:
        yield
    finally:
        with _JOB_ADMISSION:
            _RUNNING_JOBS.discard(job_id)
            _JOB_CONSENT_AT_ADMISSION.pop(job_id, None)


def reconcile_interrupted_work(grace_minutes: int = 0) -> int:
    with _JOB_ADMISSION:
        count = _reconcile_interrupted_work_locked(grace_minutes)
        try:
            _recover_rollback_journals()
        except Exception as exc:  # noqa: BLE001 - recovery must not crash startup
            _log.warning("Could not recover pack rollback journals (%s)", type(exc).__name__)
        try:
            reconcile_unrecorded_usage()
        except Exception as exc:  # noqa: BLE001 - recovery must not crash startup
            _log.warning("Could not retry unrecorded usage (%s)", type(exc).__name__)
        return count


def _reconcile_interrupted_work_locked(grace_minutes: int) -> int:
    """Fail or settle jobs left running by a crash or a restart.

    Only one process may write the library, so at startup every active job is
    orphaned - its thread died with the previous process. Left alone, such a job
    blocks the period forever with "already being processed". A job whose
    persisted status is ``cancel_requested`` finishes as ``cancelled`` (keeping
    only files already copied) instead of being recovered and resumed.
    """
    session = get_session()
    if session is None:
        return 0
    failed = 0
    cancelled_ids: list[int] = []
    try:
        cutoff = _as_naive_utc(utcnow()) - timedelta(minutes=max(0, grace_minutes))
        active = (
            session.query(Job).filter(Job.status.in_(_ACTIVE_JOB_STATUSES)).all()
        )
        for job in active:
            if job.id in _RUNNING_JOBS:
                continue
            created = _as_naive_utc(job.created_at)
            if created is not None and created > cutoff:
                continue
            if job.status == "cancel_requested":
                # The user asked to cancel before the crash. Finish that
                # request; never turn it back into a resumable interruption.
                cancelled_ids.append(job.id)
                continue
            _mark_interrupted(session, job)
            failed += 1
        if failed:
            session.commit()
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        # Return 0 as before, but say why: a period can stay blocked by an
        # orphaned job and this is the only place that knows.
        _log.warning("Could not reconcile interrupted work (%s)", type(exc).__name__)
        return 0
    finally:
        session.close()
    settled = 0
    for job_id in cancelled_ids:
        try:
            finish_cancelled_job(job_id)
            settled += 1
        except Exception as exc:  # noqa: BLE001 - one bad job must not stop recovery
            _log.warning("Could not finish cancelled job %s (%s)", job_id, type(exc).__name__)
    return failed + settled


def _fail_stale_jobs(session, period_id: int) -> None:
    """Free a period whose active job is older than the stale threshold."""
    cutoff = _as_naive_utc(utcnow()) - timedelta(minutes=STALE_JOB_MINUTES)
    active = (
        session.query(Job)
        .filter(Job.period_id == period_id, Job.status.in_(_ACTIVE_JOB_STATUSES))
        .all()
    )
    changed = False
    cancelled_ids: list[int] = []
    for job in active:
        if job.id in _RUNNING_JOBS:
            continue
        created = _as_naive_utc(job.created_at)
        if created is not None and created > cutoff:
            continue
        if job.status == "cancel_requested":
            cancelled_ids.append(job.id)
            continue
        _mark_interrupted(session, job)
        changed = True
    if changed or cancelled_ids:
        session.commit()
    for job_id in cancelled_ids:
        finish_cancelled_job(job_id)


def start_job(period_id: int) -> dict:
    with _JOB_ADMISSION:
        return _start_job_locked(period_id)


def _start_job_locked(period_id: int) -> dict:
    period = get_period(period_id)
    if period is None:
        raise ValueError("Period was not found.")
    session = get_session()
    try:
        _fail_stale_jobs(session, period_id)
        active = (
            session.query(Job)
            .filter(Job.period_id == period_id, Job.status.in_(_ACTIVE_JOB_STATUSES))
            .first()
        )
        if active is not None:
            raise ValueError("This period is already being processed. Wait for it to finish.")
        job = Job(
            client_id=period["client_id"],
            period_id=period_id,
            status="queued",
        )
        session.add(job)
        session.commit()
        session.refresh(job)
        _record_job_consent_at_admission(job.id)
        return {"id": job.id, "period_id": job.period_id, "status": job.status}
    finally:
        session.close()


def _safe_name(name: str) -> str:
    cleaned = re.sub(r"[^\w.\-]+", "_", name, flags=re.A).strip("._")
    stem, suffix = os.path.splitext(cleaned)
    if suffix and len(suffix) <= 20:
        return f"{(stem or 'file')[:120 - len(suffix)]}{suffix}"
    return (cleaned or "file")[:120]


def _sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class InterruptedCopyCandidate:
    file_id: int
    artifact_key: str
    sha256: str


def latest_interrupted_copy_job(period_id: int) -> int | None:
    """Find the latest pending copy intent in one period without reading files."""
    period_key = _parse_id(period_id)
    if period_key is None:
        return None
    with get_session() as session:
        job = (
            session.query(Job.id)
            .join(Period, Period.id == Job.period_id)
            .join(StoredFile, StoredFile.job_id == Job.id)
            .filter(
                Job.period_id == period_key,
                Job.client_id == Period.client_id,
                Job.status == "failed",
                Job.error_message == INTERRUPTED_MESSAGE,
                StoredFile.period_id == period_id,
                StoredFile.storage_key == "",
                StoredFile.pending_copy_key.is_not(None),
                StoredFile.pending_copy_sha256.is_not(None),
            )
            .order_by(Job.id.desc())
            .first()
        )
        return job[0] if job else None


def verified_interrupted_copy_candidates(
    job_id: int, *, newest_only: bool = False
) -> list[InterruptedCopyCandidate]:
    """Identify verified bytes after restart without adopting or charging them.

    The key is local and workspace-relative. Never infer ownership from a
    directory scan, an unverified temporary file or a different period's job.
    A separate resume operation must handle usage and cataloging atomically.
    """
    key_id = _parse_id(job_id)
    if key_id is None:
        return []
    with _JOB_ADMISSION, get_session() as session:
        if key_id in _RUNNING_JOBS:
            return []
        job = session.get(Job, key_id)
        if job is None or job.status != "failed" or job.error_message != INTERRUPTED_MESSAGE:
            return []
        period = session.get(Period, job.period_id)
        if period is None or period.client_id != job.client_id:
            return []
        prefix = f"{period.client_id}/{period.id}/"
        rows_query = session.query(StoredFile).filter(
            StoredFile.job_id == job.id,
            StoredFile.period_id == period.id,
            StoredFile.storage_key == "",
            StoredFile.pending_copy_key.is_not(None),
        )
        # The UI checks only the latest candidate, so one explicit click never
        # has to hash every document from an interrupted batch.
        rows = (
            rows_query.order_by(StoredFile.id.desc()).limit(1).all()
            if newest_only else
            rows_query.order_by(StoredFile.id).limit(MAX_FOLDER_FILES).all()
        )
        candidates = []
        for row in rows:
            key, digest = row.pending_copy_key, row.pending_copy_sha256
            if not key or not key.startswith(prefix) or not re.fullmatch(
                r"[0-9a-f]{8}_[A-Za-z0-9_.-]{1,120}", key[len(prefix):]
            ):
                continue
            if not digest or not re.fullmatch(r"[0-9a-f]{64}", digest):
                continue
            if not 0 <= row.size <= MAX_FILE_BYTES:
                continue
            present = []
            for artifact_key in (key, key + ".incoming"):
                try:
                    artifact = resolve_storage_key(artifact_key)
                    if artifact.stat().st_size == row.size and _sha256_of(artifact) == digest:
                        present.append(artifact_key)
                except (OSError, ValueError):
                    continue
            if len(present) == 1:
                candidates.append(InterruptedCopyCandidate(row.id, present[0], digest))
        return candidates


def _clear_resume_plan_for_job(job_id: int) -> None:
    session = get_session()
    try:
        session.query(StoredFile).filter(StoredFile.job_id == job_id).update(
            {StoredFile.source_path: None, StoredFile.planned_sha256: None},
            synchronize_session=False,
        )
        session.commit()
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        _log.warning("Could not clear the resume plan for job %s (%s)", job_id, type(exc).__name__)
    finally:
        session.close()


def _valid_resume_identity(period, key, digest, size) -> bool:
    prefix = f"{period.client_id}/{period.id}/"
    return bool(
        key and key.startswith(prefix)
        and re.fullmatch(r"[0-9a-f]{8}_[A-Za-z0-9_.-]{1,120}", key[len(prefix):])
        and digest and re.fullmatch(r"[0-9a-f]{64}", digest)
        and isinstance(size, int) and 0 <= size <= MAX_FILE_BYTES
    )


def _reset_row_for_resume(row: StoredFile) -> None:
    row.detected_kind = "unknown"
    row.override_kind = None
    row.confidence = 0.0
    row.classify_reason = ""
    row.parse_outcome = "unclassified"
    row.parse_reason_code = None
    row.parse_reason_message = None
    row.parse_row_count = 0
    row.parse_warnings_json = "[]"
    row.parser_id = None
    row.parser_version = None
    row.processed_at = None


def _verified_period_duplicate(session, row: StoredFile, digest: str):
    if not digest or not re.fullmatch(r"[0-9a-f]{64}", digest):
        return None
    others = (
        session.query(StoredFile)
        .filter(
            StoredFile.period_id == row.period_id,
            StoredFile.id != row.id,
            StoredFile.storage_key != "",
            StoredFile.content_sha256 == digest,
        )
        .order_by(StoredFile.id.asc())
        .all()
    )
    for other in others:
        try:
            path = resolve_storage_key(other.storage_key)
            if path.is_file() and path.stat().st_size == other.size and _sha256_of(path) == digest:
                return other
        except (OSError, ValueError):
            continue
    return None


def _cleanup_resume_artifacts(period, row: StoredFile) -> None:
    key = row.pending_copy_key
    if not _valid_resume_identity(period, key, row.pending_copy_sha256, row.size):
        return
    for artifact_key in (key, key + ".incoming"):
        try:
            resolve_storage_key(artifact_key).unlink(missing_ok=True)
        except (OSError, ValueError):
            continue


def _adopt_pending_artifact(period, row: StoredFile) -> Path | None:
    key = row.pending_copy_key
    digest = row.pending_copy_sha256
    size = row.size
    if not _valid_resume_identity(period, key, digest, size):
        return None
    try:
        final = resolve_storage_key(key)
        incoming = resolve_storage_key(key + ".incoming")
    except ValueError:
        return None
    final_ok = False
    try:
        final_ok = final.is_file() and final.stat().st_size == size and _sha256_of(final) == digest
    except OSError:
        final_ok = False
    incoming_ok = False
    try:
        incoming_ok = incoming.is_file() and incoming.stat().st_size == size and _sha256_of(incoming) == digest
    except OSError:
        incoming_ok = False
    if final_ok:
        if incoming.exists():
            try:
                incoming.unlink()
            except OSError:
                pass
        row.storage_key = key
        row.content_sha256 = digest
        row.pending_copy_key = None
        row.pending_copy_sha256 = None
        return final
    if incoming_ok and not final.exists():
        try:
            incoming.replace(final)
        except OSError:
            return None
        row.storage_key = key
        row.content_sha256 = digest
        row.pending_copy_key = None
        row.pending_copy_sha256 = None
        return final
    if incoming.exists():
        try:
            incoming.unlink()
        except OSError:
            pass
    return None


def _copy_resumed_source(
    session, row: StoredFile, period, dest_root: Path, check_cancel
) -> Path | None:
    source_text, planned = row.source_path, row.planned_sha256
    if not source_text or not planned or not re.fullmatch(r"[0-9a-f]{64}", planned):
        return None
    source = Path(source_text)
    try:
        info = source.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
            raise OSError
    except OSError:
        row.classify_reason = "The source moved or is unavailable. Add it again."
        persist_file_outcome(row, failed_file_outcome("source_missing", row.classify_reason))
        return None
    check_cancel()
    try:
        actual = _sha256_of(source)
    except OSError:
        actual = None
    if actual != planned:
        row.classify_reason = "The source changed after import started. Add it again."
        persist_file_outcome(row, failed_file_outcome("source_changed", row.classify_reason))
        return None
    key_name = f"{uuid.uuid4().hex[:8]}_{_safe_name(source.name)}"
    dest = dest_root / key_name
    partial = dest.with_suffix(dest.suffix + ".incoming")
    key = f"{period.client_id}/{period.id}/{key_name}"
    row.size = info.st_size
    row.pending_copy_key = key
    row.pending_copy_sha256 = planned
    session.commit()
    sha256, copy_error = copy_verified(source, partial)
    if copy_error or sha256 is None or sha256 != planned:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass
        row.pending_copy_key = None
        row.pending_copy_sha256 = None
        row.classify_reason = (
            copy_error or "The source changed after import started. Add it again."
        )
        persist_file_outcome(
            row,
            failed_file_outcome(
                "copy_failed" if copy_error else "source_changed",
                "The file could not be copied into the library.",
            ),
        )
        return None
    try:
        copied_size = partial.stat().st_size
    except OSError:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass
        row.pending_copy_key = None
        row.pending_copy_sha256 = None
        row.classify_reason = "Could not access the verified library copy."
        persist_file_outcome(
            row, failed_file_outcome("copy_failed", row.classify_reason)
        )
        return None
    row.size = copied_size
    session.commit()
    try:
        partial.replace(dest)
    except OSError:
        try:
            partial.unlink(missing_ok=True)
        except OSError:
            pass
        row.pending_copy_key = None
        row.pending_copy_sha256 = None
        row.classify_reason = "Could not publish the verified library copy."
        persist_file_outcome(
            row, failed_file_outcome("copy_failed", row.classify_reason)
        )
        return None
    try:
        from apps.engine import vault_migrate

        if os.environ.get("CA_UNPACKER_ENCRYPT_IMPORTS", "").strip().lower() in {
            "1", "on", "true", "yes",
        }:
            vault_migrate.migrate_file(dest, files_root().parent)
    except Exception:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
        row.pending_copy_key = None
        row.pending_copy_sha256 = None
        row.classify_reason = "The file could not be encrypted before it was stored."
        persist_file_outcome(
            row, failed_file_outcome("copy_failed", row.classify_reason)
        )
        return None
    row.storage_key = key
    row.content_sha256 = sha256
    row.pending_copy_key = None
    row.pending_copy_sha256 = None
    return dest


def _classify_resumed_row(session, row: StoredFile, job_id: int, path: Path) -> None:
    if path.suffix.lower() == ".xls":
        from apps.engine.parsers.office import anydoc_available

        if not anydoc_available():
            row.classify_reason = "Legacy .xls reader unavailable. Convert this file to .xlsx or .csv."
            persist_file_outcome(
                row, failed_file_outcome("classification_failed", row.classify_reason)
            )
            session.commit()
            return
    try:
        with parsing_budget(lambda: job_cancel_requested(job_id)):
            result = classify_path(path)
    except ParseCancelled:
        raise JobCancelled() from None
    except BudgetExceeded:
        row.classify_reason = "This document exceeded the parsing limit."
        persist_file_outcome(row, failed_file_outcome("parser_budget", row.classify_reason))
        session.commit()
        return
    except Exception as exc:
        _log.warning("File classification failed (%s)", type(exc).__name__)
        row.classify_reason = "Could not identify this document. Review the file type and retry."
        persist_file_outcome(
            row, failed_file_outcome("classification_failed", row.classify_reason)
        )
        session.commit()
        return
    _store_classification(row, result)
    session.commit()


def _store_classification(row: StoredFile, result: Classification) -> None:
    row.detected_kind = result.kind
    row.confidence = result.confidence
    row.classify_reason = result.reason
    review = pdf_review_outcome(getattr(result, "review_code", None))
    if review is not None:
        persist_file_outcome(row, review)


def _counts_toward_allowance(row: StoredFile) -> bool:
    """Do not debit files we can identify as unreadable or unsupported.

    Recognized documents can still require manual review (for example a
    bank balance discrepancy). Retained files awaiting classification keep
    their existing cancellation/recovery semantics.
    """
    if row.parse_reason_code in {"pdf_unreadable", "pdf_no_readable_text"}:
        return False
    if row.parse_reason_code in {"classification_failed", "parser_budget"}:
        return True  # These failures do not establish that the format is unsupported.
    reason = (row.classify_reason or "").strip().lower()
    if row.detected_kind == "unknown" and reason:
        return row.parse_reason_code == "password_required" or reason.startswith("password-protected pdf")
    return True


_USAGE_PENDING_JOBS = "usage_pending_job_ids"
_USAGE_PENDING_MARKER = "usage-pending-jobs.json"
_PENDING_USAGE_LOCK = threading.RLock()


def _is_quota_refusal(exc: BaseException) -> bool:
    return isinstance(exc, ValueError) and str(exc).strip() == _QUOTA_MESSAGE.strip()


def _is_export_consent_refusal(exc: BaseException) -> bool:
    try:
        from apps.engine.settings import ExportConsentRequired

        return isinstance(exc, ExportConsentRequired)
    except Exception:  # noqa: BLE001 - fall through to ordinary failure handling
        return False


def _job_usage_receipt_id(job_id: int) -> str:
    # One stable receipt for the whole job, shared by the normal completion
    # path, cancellation and crash recovery, so a replay never charges twice.
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ca-unpacker-resume-job:{int(job_id)}"))


def _accepts_keyword(function, keyword: str) -> bool:
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return True
    return keyword in signature.parameters or any(
        parameter.kind == inspect.Parameter.VAR_KEYWORD
        for parameter in signature.parameters.values()
    )


def _record_job_usage_count(count: int, receipt_id: str, usage_session) -> None:
    from apps.engine import auth

    if usage_session is None:
        if _accepts_keyword(record_ingested, "enforce_quota"):
            record_ingested(
                count, receipt_id=receipt_id, enforce_quota=True
            )
        elif _accepts_keyword(record_ingested, "receipt_id"):
            record_ingested(count, receipt_id=receipt_id)
        else:
            record_ingested(count)
    elif _accepts_keyword(auth.record_usage, "enforce_quota"):
        kwargs = {"import_session": usage_session}
        if _accepts_keyword(auth.record_usage, "receipt_id"):
            kwargs["receipt_id"] = receipt_id
        auth.record_usage(count, enforce_quota=True, **kwargs)
    elif _accepts_keyword(auth.record_usage, "receipt_id"):
        auth.record_usage(count, import_session=usage_session, receipt_id=receipt_id)
    else:
        auth.record_usage(count, import_session=usage_session)


def _usage_pending_marker_path() -> Path:
    return get_library_path() / _USAGE_PENDING_MARKER


def _read_usage_pending_marker() -> list[int]:
    path = _usage_pending_marker_path()
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError, TypeError):
        return []
    if isinstance(data, dict):
        data = data.get("jobs")
    if not isinstance(data, list):
        return []
    return [value for value in data if type(value) is int and value > 0]


def _update_usage_pending_marker(mutate) -> None:
    """Atomically update the sidecar marker, independent of settings.json."""
    with _PENDING_USAGE_LOCK:
        current = _read_usage_pending_marker()
        updated = mutate(list(current))
        if updated == current:
            return
        path = _usage_pending_marker_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(
            f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
        )
        try:
            with temp.open("w", encoding="utf-8") as handle:
                json.dump(updated, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            for attempt in range(20):
                try:
                    os.replace(temp, path)
                    break
                except PermissionError:
                    if attempt == 19:
                        raise
                    time.sleep(0.01)
        finally:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass


def _pending_usage_job_ids() -> list[int]:
    ids = _read_usage_pending_marker()
    try:
        from apps.engine.settings import load_settings

        raw = load_settings().get(_USAGE_PENDING_JOBS)
    except Exception:  # noqa: BLE001 - a broken settings read has no pending list
        raw = []
    if isinstance(raw, list):
        for value in raw:
            if type(value) is int and value > 0 and value not in ids:
                ids.append(value)
    return ids


def _remember_pending_usage_job(job_id: int) -> None:
    """Persist a job whose charge failed so startup reconciliation can retry.

    The sidecar file is written first and does not depend on settings.json, so
    even a persistent settings-store outage cannot lose the retry marker.
    """
    try:
        def add(current: list[int]) -> list[int]:
            ids = [value for value in current if value != job_id]
            ids.append(job_id)
            return ids[-2000:]

        _update_usage_pending_marker(add)
    except Exception as exc:  # noqa: BLE001 - try the settings copy as fallback
        _log.warning("Could not write the pending usage marker (%s)", type(exc).__name__)
    try:
        from apps.engine.settings import mutate_settings

        def add(current: dict) -> dict:
            raw = current.get(_USAGE_PENDING_JOBS)
            ids = [v for v in raw if type(v) is int] if isinstance(raw, list) else []
            if job_id not in ids:
                ids.append(job_id)
            current[_USAGE_PENDING_JOBS] = ids[-2000:]
            return current

        mutate_settings(add)
    except Exception as exc:  # noqa: BLE001 - the import itself still stands
        _log.warning("Could not note an unrecorded usage charge (%s)", type(exc).__name__)


def _forget_pending_usage_job(job_id: int) -> None:
    try:
        def remove(current: list[int]) -> list[int]:
            return [value for value in current if value != job_id]

        _update_usage_pending_marker(remove)
    except Exception as exc:  # noqa: BLE001 - keep settings cleanup as fallback
        _log.warning("Could not clear the pending usage marker (%s)", type(exc).__name__)
    try:
        from apps.engine.settings import mutate_settings

        def remove(current: dict) -> dict | None:
            raw = current.get(_USAGE_PENDING_JOBS)
            if not isinstance(raw, list):
                return None
            ids = [v for v in raw if type(v) is int and v != job_id]
            if ids == raw:
                return None
            current[_USAGE_PENDING_JOBS] = ids
            return current

        mutate_settings(remove)
    except Exception as exc:  # noqa: BLE001 - only housekeeping
        _log.warning("Could not clear an unrecorded usage note (%s)", type(exc).__name__)


def _charge_stored_rows(session, job_id: int, usage_session=None) -> int | None:
    """Charge this job's copied, eligible, not-yet-charged files.

    Returns the number charged, 0 when nothing was chargeable, or None when
    recording failed (in which case the job id is kept in settings for a
    durable retry). Marks the rows in the same step so a later resume or
    reconciliation never charges them again.
    """
    rows = (
        session.query(StoredFile)
        .filter(
            StoredFile.job_id == job_id,
            StoredFile.storage_key != "",
            StoredFile.usage_recorded_at.is_(None),
        )
        .order_by(StoredFile.id.asc())
        .all()
    )
    eligible = [row for row in rows if _counts_toward_allowance(row)]
    if not eligible:
        return 0
    count = len(eligible)
    receipt_id = _job_usage_receipt_id(job_id)
    try:
        _record_job_usage_count(count, receipt_id, usage_session)
    except ValueError as exc:
        if _is_quota_refusal(exc):
            # The allowance was consumed since admission: the caller must
            # refuse/discard these rows rather than retain uncharged overflow.
            raise
        _log.warning("Usage for this import could not be recorded yet.")
        _remember_pending_usage_job(job_id)
        return None
    except Exception:  # noqa: BLE001 - the import stands; retry durably later
        _log.warning("Usage for this import could not be recorded yet.")
        _remember_pending_usage_job(job_id)
        return None
    now = utcnow()
    for row in eligible:
        row.usage_recorded_at = now
    session.commit()
    _forget_pending_usage_job(job_id)
    return count


def reconcile_unrecorded_usage() -> int:
    """Retry charges whose recording failed before a job became terminal.

    Only jobs explicitly noted as pending are retried, never old rows from a
    previous version of the app (which never set ``usage_recorded_at``), so an
    upgrade cannot charge the whole existing library a second time.
    """
    from apps.engine import auth

    pending = _pending_usage_job_ids()
    if not pending:
        return 0
    charged = 0
    for job_id in pending:
        if job_id in _RUNNING_JOBS:
            continue
        session = get_session()
        try:
            job = session.get(Job, job_id)
            if job is None:
                _forget_pending_usage_job(job_id)
                continue
            if job.status in _ACTIVE_JOB_STATUSES:
                continue
            if job.status == "failed" and job.error_message == INTERRUPTED_MESSAGE:
                # The resume path will finalize classification and charge the
                # eligible rows itself; retrying here could bill a file that
                # turns out to be unreadable.
                continue
            result = _charge_stored_rows(session, job_id, auth.get_session())
            if result is None:
                continue
            charged += result
            if result == 0:
                _forget_pending_usage_job(job_id)
        except Exception as exc:  # noqa: BLE001 - one job must not stop others
            try:
                session.rollback()
            except Exception:
                pass
            _log.warning("Could not retry usage for job %s (%s)", job_id, type(exc).__name__)
        finally:
            session.close()
    return charged


def _resume_job_claimed(job_id: int) -> dict:
    from apps.engine import auth

    session = get_session()
    usage_session = auth.get_session()
    charge_blocked = False
    try:
        job = session.get(Job, job_id)
        if job is None:
            raise ValueError("Job was not found.")
        period = session.get(Period, job.period_id)
        if period is None or period.client_id != job.client_id:
            raise ValueError("Period was not found.")

        def check_cancel():
            if job_cancel_requested(job_id):
                raise JobCancelled()

        dest_root = files_root() / str(period.client_id) / str(period.id)
        dest_root.mkdir(parents=True, exist_ok=True)
        rows = (
            session.query(StoredFile)
            .filter(StoredFile.job_id == job_id, StoredFile.period_id == period.id)
            .order_by(StoredFile.id.asc())
            .all()
        )
        for row in rows:
            check_cancel()
            if row.storage_key:
                try:
                    retained = resolve_storage_key(row.storage_key)
                    valid = bool(
                        row.content_sha256
                        and re.fullmatch(r"[0-9a-f]{64}", row.content_sha256)
                        and 0 <= row.size <= MAX_FILE_BYTES
                        and retained.is_file()
                        and retained.stat().st_size == row.size
                        and _sha256_of(retained) == row.content_sha256
                    )
                except (OSError, ValueError):
                    valid = False
                if valid:
                    if (
                        row.processed_at is None
                        and row.parse_outcome == "unclassified"
                        and row.detected_kind == "unknown"
                    ):
                        _classify_resumed_row(session, row, job_id, retained)
                    continue
                _reset_row_for_resume(row)
                row.classify_reason = "The retained library copy is missing or changed. Add the original again."
                persist_file_outcome(
                    row, failed_file_outcome("source_missing", row.classify_reason)
                )
                session.commit()
                continue

            candidate_digest = row.planned_sha256 or row.pending_copy_sha256
            duplicate = _verified_period_duplicate(session, row, candidate_digest)
            if duplicate is not None:
                _cleanup_resume_artifacts(period, row)
                prior_name = duplicate.original_name
                try:
                    names = json.loads(job.intake_duplicate_names_json or "[]")
                except (TypeError, ValueError):
                    names = []
                if not isinstance(names, list):
                    names = []
                names.append({"name": row.original_name, "of": prior_name})
                job.intake_duplicate_names_json = json.dumps(names[:50])
                job.intake_duplicate_count = (job.intake_duplicate_count or 0) + 1
                job.intake_accepted_count = max(0, (job.intake_accepted_count or 0) - 1)
                session.delete(row)
                session.commit()
                continue

            path = _adopt_pending_artifact(period, row)
            if path is None:
                path = _copy_resumed_source(session, row, period, dest_root, check_cancel)
            if path is None:
                if row.processed_at is None:
                    _reset_row_for_resume(row)
                    if not row.classify_reason:
                        row.classify_reason = "The source moved or is unavailable. Add it again."
                    if row.pending_copy_sha256:
                        persist_file_outcome(
                            row,
                            failed_file_outcome("copy_failed", row.classify_reason),
                        )
                    else:
                        persist_file_outcome(
                            row,
                            failed_file_outcome("source_missing", row.classify_reason),
                        )
                row.pending_copy_key = None
                row.pending_copy_sha256 = None
                session.commit()
                continue
            _reset_row_for_resume(row)
            session.commit()
            _classify_resumed_row(session, row, job_id, path)

        stored_rows = (
            session.query(StoredFile)
            .filter(
                StoredFile.job_id == job_id,
                StoredFile.period_id == period.id,
                StoredFile.storage_key != "",
            )
            .all()
        )
        uncharged = [
            row for row in stored_rows
            if row.usage_recorded_at is None and _counts_toward_allowance(row)
        ]
        charge_blocked = False
        if uncharged:
            try:
                if not receipt_already_recorded(_job_usage_receipt_id(job_id)):
                    assert_can_ingest(len(uncharged))
                _charge_stored_rows(session, job_id, usage_session)
            except ValueError as exc:
                # Do not silently charge past the allowance on a recovered
                # batch; discard the overflow rows and fail this recovery.
                if _is_quota_refusal(exc):
                    charge_blocked = True
                    _discard_job_intake(session, job_id)
                raise

        session.expire_all()
        job = session.get(Job, job_id)
        if job is not None:
            job.status = "parsing"
            session.commit()
        period_id = period.id
        try:
            pack_result = parse_period_banks(period_id, job_id)
        except JobCancelled:
            finish_cancelled_job(job_id, usage_session=usage_session)
            raise
        job = session.get(Job, job_id)
        if job is not None:
            job.status = _period_job_status(session, period_id)
            job.error_message = _job_error_message(pack_result, job.status)
            job.finished_at = utcnow()
            session.query(StoredFile).filter(StoredFile.job_id == job_id).update(
                {StoredFile.source_path: None, StoredFile.planned_sha256: None},
                synchronize_session=False,
            )
            session.commit()
            _delete_rollback_journal(job_id)
        return get_job(job_id) or {"id": job_id, "status": "done", "files": []}
    except JobCancelled:
        try:
            session.rollback()
        except Exception:
            pass
        finish_cancelled_job(job_id, usage_session=usage_session)
        raise
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        if not charge_blocked:
            try:
                _charge_stored_rows(session, job_id, usage_session)
            except ValueError as charge_exc:
                if _is_quota_refusal(charge_exc):
                    _discard_job_intake(session, job_id)
                else:
                    _log.warning("Usage for this resumed import could not be recorded yet.")
        try:
            if _is_export_consent_refusal(exc):
                # Nothing was written to the pack folder; keep any earlier
                # pack untouched and drop the now-unneeded rollback backup.
                _delete_rollback_journal(job_id)
            else:
                _restore_pack_rollback(session, period.id, job_id)
        except Exception:  # noqa: BLE001 - startup recovery can retry the journal
            pass
        _mark_unfinished_files_failed(session, job_id)
        fail_job(job_id, _user_job_error(exc))
        _clear_resume_plan_for_job(job_id)
        raise
    finally:
        session.close()


def _resume_export_consent_blocked() -> bool:
    """True when resuming would write a pack outside the library without consent.

    Startup auto-resume runs from a fresh process after a crash, where the
    output folder may have been switched to an external location after the
    import was admitted. It must obey the same pre-write export gate as a new
    import; otherwise plaintext workbooks land outside the library without the
    sharing notice ever being acknowledged.
    """
    try:
        from apps.engine.settings import pack_export_warning_required

        return bool(pack_export_warning_required())
    except Exception:  # noqa: BLE001 - fail closed if settings cannot be read
        return True


def resume_interrupted_job(job_id: int) -> bool:
    """Finish one interrupted import automatically if a durable plan exists."""
    key = _parse_id(job_id)
    if key is None:
        return False
    with _JOB_ADMISSION:
        session = get_session()
        try:
            job = session.get(Job, key)
            if (
                job is None
                or job.status != "failed"
                or job.error_message != INTERRUPTED_MESSAGE
            ):
                return False
            resumable = (
                session.query(StoredFile.id)
                .filter(
                    StoredFile.job_id == job.id,
                    (
                        (StoredFile.storage_key != "")
                        | StoredFile.pending_copy_key.is_not(None)
                        | StoredFile.source_path.is_not(None)
                    ),
                )
                .first()
            )
            if resumable is None:
                return False
            if _resume_export_consent_blocked():
                # Leave the job exactly as interrupted/pending so it resumes
                # after the CA acknowledges the external export warning (or
                # switches back to an in-library folder).
                return False
            job.status = "routing"
            job.error_message = None
            job.finished_at = None
            session.commit()
        finally:
            session.close()
        with _claim_job(key):
            _resume_job_claimed(key)
        return True


def pending_resume_job_ids() -> list[int]:
    """Interrupted jobs that have a durable copy or source plan to continue."""
    session = get_session()
    try:
        return [
            row[0]
            for row in session.query(Job.id)
            .filter(
                Job.status == "failed",
                Job.error_message == INTERRUPTED_MESSAGE,
                session.query(StoredFile.id)
                .filter(
                    StoredFile.job_id == Job.id,
                    (
                        (StoredFile.storage_key != "")
                        | StoredFile.pending_copy_key.is_not(None)
                        | StoredFile.source_path.is_not(None)
                    ),
                )
                .exists(),
            )
            .order_by(Job.id.asc())
            .all()
        ]
    finally:
        session.close()


def resume_interrupted_imports() -> list[int]:
    """Resume every interrupted import that still has enough local state."""
    resumed: list[int] = []
    if _resume_export_consent_blocked():
        return resumed
    try:
        _recover_rollback_journals()
    except Exception as exc:  # noqa: BLE001 - one bad journal must not stop resume
        _log.warning("Could not recover pack rollback journals (%s)", type(exc).__name__)
    for job_id in pending_resume_job_ids():
        if _resume_export_consent_blocked():
            break
        try:
            if resume_interrupted_job(job_id):
                resumed.append(job_id)
        except Exception as exc:
            _log.warning("Could not resume interrupted import %s (%s)", job_id, type(exc).__name__)
    return resumed


def _split_already_present(session, period_id: int, sources, check_cancel):
    """Hash at most one batch; fetch only those matching hashes from SQLite."""
    candidates = []
    for source in sources:
        check_cancel()
        digest = None
        try:
            if source.stat().st_size <= MAX_FILE_BYTES:
                digest = _sha256_of(source)
        except OSError:
            pass  # Preserve the per-file warning path.
        candidates.append((source, digest))
    digests = {digest for _, digest in candidates if digest}
    present: dict[str, str] = {}
    matches = session.query(StoredFile).filter(
        StoredFile.period_id == period_id, StoredFile.content_sha256.in_(digests)
    ).all() if digests else []
    for row in matches:
        check_cancel()
        if row.content_sha256 in present or not row.storage_key:
            continue
        try:
            stored = resolve_storage_key(row.storage_key)
            if (
                stored.is_file() and stored.stat().st_size == row.size <= MAX_FILE_BYTES
                and _sha256_of(stored) == row.content_sha256
            ):
                present[row.content_sha256] = row.original_name
        except (OSError, ValueError):
            continue
    unique = []
    skipped = []
    for source, digest in candidates:
        if digest and digest in present:
            skipped.append({"name": source.name, "of": present[digest]})
        else:
            # Equal sources in a single batch are only redundant after the first
            # candidate has actually been copied and verified.
            unique.append((source, digest))
    return unique, skipped, present


def copy_verified(source: Path, dest: Path) -> tuple[str | None, str | None]:
    """Hash the library copy only if the source stayed observably unchanged."""

    changed = "The source changed during copying. Add it again once it has finished saving."

    def fail(message: str) -> tuple[None, str]:
        try:
            dest.unlink(missing_ok=True)
        except OSError:
            pass
        return None, message

    try:
        before = source.stat()
        if not stat.S_ISREG(before.st_mode):
            return None, "The source is not a readable regular file."
        if before.st_size > MAX_FILE_BYTES:
            return None, "The source is larger than 100 MB."
        shutil.copy2(source, dest)
    except FileNotFoundError:
        return fail("File moved or became unavailable during copying. Add it again if available.")
    except OSError:
        return fail("Could not copy the file into the library. Check access and free disk space.")

    try:
        after = source.stat()
    except FileNotFoundError:
        return fail("File moved or became unavailable during copying. Add it again if available.")
    except OSError:
        return fail("Could not verify the source after copying.")

    # Same-size updates are common with auto-saving exports. Check both identity
    # and metadata, not just the final destination byte count. This is a
    # consistency check, not a guarantee against concurrent writers.
    if (
        not os.path.samestat(before, after)
        or before.st_size != after.st_size
        or before.st_mtime_ns != after.st_mtime_ns
        or before.st_ctime_ns != after.st_ctime_ns
    ):
        return fail(changed)

    try:
        if dest.stat().st_size != before.st_size:
            return fail("The library copy was incomplete. Add the source again.")
        return _sha256_of(dest), None
    except OSError:
        return fail("Could not verify the copied file.")



def ingest_paths(job_id: int, paths: list[str], *, zip_selections: dict | None = None) -> dict:
    key = _parse_id(job_id)
    if key is None:
        raise ValueError("Job was not found.")
    with _claim_job(key):
        return _ingest_paths_claimed(key, paths, zip_selections)


def _discard_job_intake(
    session,
    job_id: int,
    *,
    rollback_state: dict | None = None,
    period_id: int | None = None,
) -> None:
    """Remove rows, copies and derivatives created by a refused import.

    Extracted rows and preview cache files belong to the stored file rows, so
    they are removed in the same step; otherwise a crash during refusal cleanup
    leaves orphan extracted_rows that reference deleted files. If the refused
    job had already parsed a pack, its durable rollback journal restores the
    period's prior pack/preflight/DataPack record (or removes the new one when
    no prior pack existed).
    """
    rows = session.query(StoredFile).filter(StoredFile.job_id == job_id).all()
    row_ids = [row.id for row in rows]
    if row_ids:
        try:
            from apps.engine.legacy_preview_cache import purge_previews

            purge_previews(row_ids)
        except Exception:  # noqa: BLE001 - preview cache is optional cleanup
            pass
        try:
            session.query(ExtractedRow).filter(
                ExtractedRow.file_id.in_(row_ids)
            ).delete(synchronize_session=False)
        except Exception:  # noqa: BLE001 - cleanup still removes rows and copies
            pass
    for row in rows:
        keys = [row.storage_key] if row.storage_key else []
        if row.pending_copy_key:
            keys.extend([row.pending_copy_key, row.pending_copy_key + ".incoming"])
        for key in keys:
            try:
                resolve_storage_key(key).unlink(missing_ok=True)
            except (OSError, ValueError):
                continue
        session.delete(row)
    session.commit()
    state = rollback_state
    if state is None:
        state = _load_rollback_journal(job_id)
    if state is not None:
        restore_period = int(period_id or state.get("period_id") or 0)
        if restore_period:
            _restore_pack_rollback(session, restore_period, job_id, state)


def _discard_refused_job(
    session,
    job: Job,
    job_id: int,
    *,
    rollback_state: dict | None = None,
    period_id: int | None = None,
) -> None:
    """Remove a refused job's copies/rows and reset its intake counters."""
    _discard_job_intake(
        session, job_id, rollback_state=rollback_state, period_id=period_id
    )
    try:
        session.expire(job)
        session.refresh(job)
    except Exception:  # noqa: BLE001 - job row still exists after delete commit
        pass
    job.intake_accepted_count = 0
    job.intake_duplicate_count = 0
    job.intake_duplicate_names_json = "[]"
    job.intake_skipped_names_json = "[]"
    session.commit()


def _summary_artifact_names(folder: Path) -> set[str]:
    names: set[str] = set()
    try:
        data = json.loads((folder / "pack_summary.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return names
    if isinstance(data, dict):
        for item in data.get("outputs") or []:
            if isinstance(item, dict):
                path = str(item.get("path") or "").strip()
                if path:
                    names.add(Path(path).name)
    return names


def _clear_app_pack_files(folder: Path, extra_names: set[str]) -> None:
    from apps.engine.pack.names import ARTEFACT_NAMES

    if not folder.is_dir():
        return
    try:
        entries = list(folder.iterdir())
    except OSError:
        return
    for entry in entries:
        if not entry.is_file():
            continue
        if entry.name in ARTEFACT_NAMES or entry.name in extra_names:
            try:
                entry.unlink()
            except OSError:
                pass


_ROLLBACK_JOURNAL_ROOT = ".intake-rollback-v1"


def _rollback_journal_root() -> Path:
    return get_library_path() / _ROLLBACK_JOURNAL_ROOT


def _rollback_journal_dir(job_id: int) -> Path:
    return _rollback_journal_root() / f"job-{int(job_id)}"


def _rollback_json_default(value):
    if isinstance(value, datetime):
        return {"__datetime__": value.isoformat()}
    return str(value)


def _rollback_json_object_hook(value):
    if isinstance(value, dict) and set(value) == {"__datetime__"}:
        try:
            return datetime.fromisoformat(value["__datetime__"])
        except (TypeError, ValueError):
            return value["__datetime__"]
    return value


def _persist_rollback_journal(state: dict) -> str | None:
    """Write the prior pack/preflight/DataPack backup durably before parsing.

    A hard kill during post-parse refusal cleanup would otherwise lose the
    in-memory backup held by the import process, leaving the refused job's
    pack workbook, summary, preflight report and DataPack row on disk. The
    journal is only trusted once ``journal.json`` exists next to the copied
    files, and is deleted only after a restore or a normal terminal outcome.
    """
    try:
        job_id = int(state["job_id"])
        period_id = int(state["period_id"])
    except (KeyError, TypeError, ValueError):
        return None
    folder = _rollback_journal_dir(job_id)
    try:
        if folder.exists():
            shutil.rmtree(folder)
        folder.mkdir(parents=True, exist_ok=True)
        backup_rel = None
        backup_dir = state.get("backup_dir")
        if backup_dir is not None:
            source = Path(backup_dir)
            if source.is_dir():
                destination = folder / "pack"
                destination.mkdir(parents=True, exist_ok=True)
                copied = False
                for item in source.iterdir():
                    if item.is_file():
                        shutil.copy2(item, destination / item.name)
                        copied = True
                if copied:
                    backup_rel = "pack"
                    state["backup_dir"] = str(destination)
        report_rel = None
        report_bytes = state.get("report_bytes")
        if report_bytes is not None:
            (folder / "preflight.bin").write_bytes(report_bytes)
            report_rel = "preflight.bin"
        meta = {
            "version": 1,
            "job_id": job_id,
            "period_id": period_id,
            "output_dir": str(state["output_dir"]) if state.get("output_dir") is not None else None,
            "backup_rel": backup_rel,
            "prior_names": sorted(str(name) for name in (state.get("prior_names") or ())),
            "report_path": str(state.get("report_path") or ""),
            "report_rel": report_rel,
            "datapacks": list(state.get("datapacks") or []),
        }
        temp = folder / "journal.json.tmp"
        with temp.open("w", encoding="utf-8") as handle:
            json.dump(meta, handle, default=_rollback_json_default)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, folder / "journal.json")
        state["journal_dir"] = str(folder)
        return str(folder)
    except (OSError, TypeError, ValueError) as exc:
        _log.warning("Could not write the pack rollback journal (%s)", type(exc).__name__)
        return None


def _load_rollback_journal(job_id: int) -> dict | None:
    key = _parse_id(job_id)
    if key is None:
        return None
    folder = _rollback_journal_dir(key)
    try:
        meta = json.loads(
            (folder / "journal.json").read_text(encoding="utf-8"),
            object_hook=_rollback_json_object_hook,
        )
    except (OSError, ValueError, TypeError):
        return None
    if not isinstance(meta, dict) or meta.get("version") != 1:
        return None
    try:
        if int(meta.get("job_id") or 0) != key:
            return None
        period_id = int(meta.get("period_id") or 0)
    except (TypeError, ValueError):
        return None
    if period_id <= 0:
        return None
    report_bytes = None
    report_rel = meta.get("report_rel")
    if report_rel:
        try:
            report_bytes = (folder / str(report_rel)).read_bytes()
        except OSError:
            return None
    backup_rel = meta.get("backup_rel")
    backup_dir = str(folder / str(backup_rel)) if backup_rel else None
    return {
        "job_id": key,
        "period_id": period_id,
        "output_dir": meta.get("output_dir"),
        "backup_dir": backup_dir,
        "prior_names": {str(name) for name in (meta.get("prior_names") or [])},
        "report_path": str(meta.get("report_path") or ""),
        "report_bytes": report_bytes,
        "datapacks": list(meta.get("datapacks") or []),
        "journal_dir": str(folder),
    }


def _delete_rollback_journal(job_id: int) -> None:
    key = _parse_id(job_id)
    if key is None:
        return
    folder = _rollback_journal_dir(key)
    try:
        if folder.exists():
            shutil.rmtree(folder)
    except OSError:
        return
    try:
        _rollback_journal_root().rmdir()
    except OSError:
        pass


def _capture_pack_rollback(
    session, period: Period, staging: ExitStack, job_id: int | None = None
) -> dict:
    """Remember the period's prior pack so a post-parse refusal can restore it.

    Real parsing publishes a pack, summary, pre-flight report and DataPack row
    before the final quota check runs. If that check refuses the job, these
    must not remain as stale derivatives of the discarded files. The backup is
    also journaled under the library so crash recovery can finish the restore.
    """
    from apps.engine import preflight
    from apps.engine.settings import isolated_period_output_dir

    state: dict = {
        "job_id": int(job_id) if job_id is not None else None,
        "period_id": int(period.id),
        "output_dir": None,
        "backup_dir": None,
        "prior_names": set(),
        "report_path": preflight.report_path(period.id),
        "report_bytes": None,
        "datapacks": [],
        "journal_dir": None,
    }
    try:
        report_path = Path(state["report_path"])
        if report_path.is_file():
            state["report_bytes"] = report_path.read_bytes()
    except OSError:
        pass
    try:
        rows = (
            session.query(DataPack)
            .filter(DataPack.period_id == period.id)
            .order_by(DataPack.id.asc())
            .all()
        )
        state["datapacks"] = [
            {column.name: getattr(row, column.name) for column in DataPack.__table__.columns}
            for row in rows
        ]
    except Exception:  # noqa: BLE001 - cleanup still removes fresh outputs
        state["datapacks"] = []
    try:
        folder = isolated_period_output_dir(period)
    except (OSError, ValueError):
        folder = None
    state["output_dir"] = folder
    if folder is not None and folder.is_dir():
        try:
            names = sorted(entry.name for entry in folder.iterdir() if entry.is_file())
        except OSError:
            names = []
        if names:
            try:
                from apps.engine import private_staging

                temp = private_staging.TemporaryDirectory("parse")
                staging.callback(temp.cleanup)
                backup = Path(temp.name) / "pack"
                backup.mkdir(parents=True, exist_ok=True)
                copied: set[str] = set()
                for name in names:
                    try:
                        shutil.copy2(folder / name, backup / name)
                        copied.add(name)
                    except OSError:
                        continue
                if copied:
                    state["backup_dir"] = backup
                    state["prior_names"] = copied
            except OSError:
                pass
    if job_id is not None:
        _persist_rollback_journal(state)
    return state


def _rollback_write_consent_blocked(state: dict) -> bool:
    """Never restore a pack into an external folder without export consent."""
    folder = state.get("output_dir")
    if folder is None:
        return False
    try:
        from apps.engine.settings import (
            _strip_windows_extended_prefix,
            is_export_warning_acknowledged,
        )

        library = _strip_windows_extended_prefix(get_library_path()).resolve()
        target = _strip_windows_extended_prefix(folder).resolve()
        outside = target != library and library not in target.parents
        return outside and not is_export_warning_acknowledged()
    except Exception:  # noqa: BLE001 - fail closed rather than leak externally
        return True


def _restore_pack_rollback(
    session, period_id: int, job_id: int, state: dict | None = None
) -> bool:
    """Remove derivatives written by a refused parsed job or restore the prior pack.

    Reads the durable journal when no in-memory state is supplied, and keeps
    the journal until every file and DataPack row has been restored so a kill
    part-way through can be retried safely.
    """
    from apps.engine import preflight

    if state is None:
        state = _load_rollback_journal(job_id)
    if state is None:
        return False
    if _rollback_write_consent_blocked(state):
        return False
    files_ok = True
    folder = state.get("output_dir")
    report_path = Path(state.get("report_path") or preflight.report_path(period_id))
    try:
        if folder is not None:
            folder = Path(folder)
            current_extra = _summary_artifact_names(folder)
            backup = state.get("backup_dir")
            if backup is not None:
                _clear_app_pack_files(
                    folder, current_extra | set(state.get("prior_names") or ())
                )
                try:
                    folder.mkdir(parents=True, exist_ok=True)
                    backup = Path(backup)
                    if not backup.is_dir():
                        raise OSError("The rollback journal backup is missing.")
                    for item in backup.iterdir():
                        if item.is_file():
                            shutil.copy2(item, folder / item.name)
                except OSError:
                    files_ok = False
            else:
                _clear_app_pack_files(folder, current_extra)
                try:
                    if folder.is_dir() and not any(folder.iterdir()):
                        folder.rmdir()
                except OSError:
                    pass
        report_bytes = state.get("report_bytes")
        if report_bytes is not None:
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_bytes(report_bytes)
        else:
            report_path.unlink(missing_ok=True)
    except OSError:
        files_ok = False
    db_ok = True
    try:
        session.query(DataPack).filter(DataPack.period_id == period_id).delete(
            synchronize_session=False
        )
        for values in state.get("datapacks") or []:
            item = dict(values)
            if item.get("id") is not None and session.get(DataPack, item["id"]) is not None:
                item.pop("id", None)
            session.add(DataPack(**item))
        session.commit()
    except Exception:  # noqa: BLE001 - cleanup must not hide the quota refusal
        db_ok = False
        try:
            session.rollback()
        except Exception:
            pass
    if files_ok and db_ok:
        _delete_rollback_journal(job_id)
        return True
    return False


def _discard_refused_parsed_job(
    session,
    job: Job,
    job_id: int,
    period_id: int,
    rollback_state: dict | None,
) -> None:
    """Undo a refused job's rows/copies/derivatives and its just-written pack."""
    _discard_refused_job(
        session,
        job,
        job_id,
        rollback_state=rollback_state,
        period_id=period_id,
    )


def _rollback_job_resumable(session, job_id: int) -> bool:
    return (
        session.query(StoredFile.id)
        .filter(
            StoredFile.job_id == job_id,
            (
                (StoredFile.storage_key != "")
                | StoredFile.pending_copy_key.is_not(None)
                | StoredFile.source_path.is_not(None)
            ),
        )
        .first()
        is not None
    )


def _recover_rollback_journals() -> int:
    """Finish or clean pack rollback journals left by a hard kill."""
    root = _rollback_journal_root()
    try:
        entries = list(root.iterdir())
    except OSError:
        return 0
    restored = 0
    for entry in entries:
        name = entry.name
        if not name.startswith("job-") or not name[4:].isdigit():
            continue
        job_id = int(name[4:])
        if job_id in _RUNNING_JOBS:
            continue
        state = _load_rollback_journal(job_id)
        if state is None:
            # A crash before journal.json was complete happened before parsing
            # started, so there is nothing to restore; drop the partial folder.
            try:
                shutil.rmtree(entry)
            except OSError:
                pass
            continue
        session = get_session()
        try:
            job = session.get(Job, job_id)
            if job is not None and job.status in _ACTIVE_JOB_STATUSES:
                continue
            if job is not None and job.status in {"done", "done_with_warnings", "cancelled"}:
                _delete_rollback_journal(job_id)
                continue
            if (
                job is not None
                and job.status == "failed"
                and job.error_message == INTERRUPTED_MESSAGE
                and _rollback_job_resumable(session, job_id)
            ):
                # Interrupted mid-parse with resumable rows: keep the backup
                # until auto-resume finishes or is refused.
                continue
            period_id = int(state.get("period_id") or (job.period_id if job else 0))
            if period_id and _restore_pack_rollback(session, period_id, job_id, state):
                restored += 1
        except Exception as exc:  # noqa: BLE001 - one journal must not stop recovery
            _log.warning("Could not recover rollback journal for job %s (%s)", job_id, type(exc).__name__)
        finally:
            session.close()
    return restored


def _archive_review_message(reports: list[dict]) -> str:
    """One specific, truthful warning line for archives that need attention."""
    parts: list[str] = []
    for report in reports:
        name = str(report.get("archive") or "archive")
        error = str(report.get("error") or "").strip()
        skipped = [str(item).strip() for item in (report.get("skipped") or []) if str(item).strip()]
        if error:
            if report.get("retained"):
                parts.append(
                    f"{name} could not be opened as an archive ({error}), so it was kept "
                    "as an ordinary file for review"
                )
            elif skipped:
                parts.append(f"{name} could not be opened ({error}); {'; '.join(skipped[:3])}")
            else:
                parts.append(f"{name} could not be opened ({error})")
            continue
        if skipped:
            shown = "; ".join(skipped[:3])
            if len(skipped) > 3:
                shown += f"; and {len(skipped) - 3} more"
            parts.append(f"{name}: {shown}")
            continue
        if not report.get("files"):
            if report.get("empty_kind") == "folders":
                parts.append(f"{name} contains only folders, so no files were imported")
            else:
                parts.append(f"{name} is empty, so no files were imported")
    if not parts:
        return ""
    message = "Archive review: " + "; ".join(parts) + "."
    return redact_known_passwords(message)[:500]


def _ingest_paths_claimed(job_id: int, paths: list[str], zip_selections: dict | None = None) -> dict:
    from sqlalchemy import case, func
    from apps.engine import auth

    usage_session = auth.get_session()
    session = get_session()
    staging = ExitStack()
    copied_count = 0
    quota_deferred = False
    remaining_hint: int | None = None
    pack_rollback: dict | None = None
    period_id: int | None = None
    try:
        job = session.get(Job, job_id)
        if job is None:
            raise ValueError("Job was not found.")
        period = session.get(Period, job.period_id)
        if period is None:
            raise ValueError("Period was not found.")
        period_id = int(period.id)

        def check_cancel():
            if job_cancel_requested(job_id):
                raise JobCancelled()

        preflight = preflight_paths(paths, allow_missing=True, check_cancel=check_cancel, staging=staging, zip_selections=zip_selections)
        to_copy, already_present, verified_present = _split_already_present(
            session, period.id, preflight.paths, check_cancel
        )
        accepted_count = max(0, preflight.accepted_count - len(already_present))
        count, size = (
            session.query(
                func.coalesce(func.sum(case((StoredFile.storage_key != "", 1), else_=0)), 0),
                func.coalesce(func.sum(case((StoredFile.storage_key != "", StoredFile.size), else_=0)), 0),
            )
            .filter(StoredFile.period_id == period.id)
            .one()
        )
        incoming_bytes = 0
        for source, _ in to_copy:
            try:
                size_bytes = source.stat().st_size
                if size_bytes <= MAX_FILE_BYTES:
                    incoming_bytes += size_bytes
            except OSError:
                continue
        if count + accepted_count > MAX_PERIOD_FILES or size + incoming_bytes > MAX_PERIOD_BYTES:
            raise ValueError(
                "This period would exceed 2,000 documents or 2 GiB. "
                "Split the work into smaller periods. No files were imported."
            )
        try:
            assert_can_ingest(accepted_count)
        except ValueError as exc:
            # Only a plain quota refusal is re-checked after classification:
            # junk/unreadable files are never charged, so a batch whose
            # chargeable files fit must not be refused for including them.
            # Sign-in, suspension, offline and other refusals still stop here
            # before anything is copied.
            if str(exc).strip() != _QUOTA_MESSAGE.strip():
                raise
            quota_deferred = True
            try:
                status = get_license_status()
                raw_remaining = status.get("files_remaining")
                remaining_hint = (
                    max(0, int(raw_remaining))
                    if raw_remaining is not None
                    else accepted_count
                )
            except Exception:  # noqa: BLE001 - fall back to re-checking at the end
                remaining_hint = accepted_count
        # Re-read the row: a cancel request committed after this job started
        # must not be overwritten by the routine queued→routing transition.
        session.expire(job)
        session.refresh(job)
        if job.status == "cancel_requested":
            raise JobCancelled()
        job.status = "routing"
        job.intake_discovered_count = preflight.discovered_count
        job.intake_accepted_count = accepted_count
        job.intake_duplicate_count = len(already_present)
        job.intake_duplicate_names_json = json.dumps(already_present[:50])
        job.intake_skipped_names_json = json.dumps(preflight.skipped[:50])
        manifest = []
        for source, digest in to_copy:
            mime, _ = mimetypes.guess_type(source.name)
            row = StoredFile(
                job_id=job.id,
                period_id=period.id,
                original_name=source.name,
                mime=mime,
                size=0,
                storage_key="",
                detected_kind="unknown",
                confidence=0.0,
                classify_reason="",
                source_path=os.path.abspath(str(source)),
                planned_sha256=digest,
            )
            session.add(row)
            manifest.append((source, digest, row))
        session.commit()
        dest_root = files_root() / str(period.client_id) / str(period.id)
        dest_root.mkdir(parents=True, exist_ok=True)

        def record_duplicate(row, prior_name):
            already_present.append({"name": row.original_name, "of": prior_name})
            job.intake_accepted_count -= 1
            job.intake_duplicate_count = len(already_present)
            job.intake_duplicate_names_json = json.dumps(already_present[:50])
            session.delete(row)
            session.commit()

        for source, digest, row in manifest:
            check_cancel()
            if digest and digest in verified_present:
                record_duplicate(row, verified_present[digest])
                continue
            try:
                source_info = source.stat()
                if not stat.S_ISREG(source_info.st_mode):
                    raise OSError("not a readable regular file")
                size = source_info.st_size
            except OSError:
                row.classify_reason = "File moved or could not be read. Add it again if available."
                persist_file_outcome(
                    row,
                    failed_file_outcome(
                        "source_missing", "The source file could not be read."
                    ),
                )
                session.commit()
                continue

            row.size = size
            if size > MAX_FILE_BYTES:
                row.classify_reason = "file is larger than 100 MB"
                persist_file_outcome(
                    row,
                    failed_file_outcome(
                        "copy_failed", "The file could not be copied into the library."
                    ),
                )
                session.commit()
                continue

            key_name = f"{uuid.uuid4().hex[:8]}_{_safe_name(source.name)}"
            dest = dest_root / key_name
            partial = dest.with_suffix(dest.suffix + ".incoming")
            sha256, copy_error = copy_verified(source, partial)
            key = f"{period.client_id}/{period.id}/{key_name}"
            if not copy_error and sha256 is not None:
                try:
                    copied_size = partial.stat().st_size
                except OSError:
                    copy_error = "Could not access the verified library copy."
                else:
                    if sha256 in verified_present:
                        # Source bytes can change after preflight. Discard only
                        # this attempt's temporary copy, not the prior managed file.
                        partial.unlink(missing_ok=True)
                        record_duplicate(row, verified_present[sha256])
                        continue
                    row.size = copied_size
                    row.pending_copy_key = key
                    row.pending_copy_sha256 = sha256
                    session.commit()
                    try:
                        partial.replace(dest)
                    except OSError:
                        copy_error = "Could not publish the verified library copy."
                    if not copy_error:
                        # Optional import-time encryption. The copy is verified
                        # first; encryption verifies its own output before the
                        # plaintext is replaced, and a refusal fails this file
                        # rather than storing unverified bytes.
                        try:
                            from apps.engine import vault_migrate

                            if os.environ.get(
                                "CA_UNPACKER_ENCRYPT_IMPORTS", ""
                            ).strip().lower() in {"1", "on", "true", "yes"}:
                                vault_migrate.migrate_file(dest, files_root().parent)
                        except Exception:
                            copy_error = (
                                "The file could not be encrypted before it was stored."
                            )
                            # A failed encryption must not leave the plaintext
                            # library copy behind as if it were stored.
                            try:
                                dest.unlink(missing_ok=True)
                            except OSError:
                                pass
            if copy_error or sha256 is None:
                try:
                    partial.unlink(missing_ok=True)
                except OSError:
                    pass
                row.pending_copy_key = None
                row.pending_copy_sha256 = None
                row.classify_reason = copy_error or "could not copy file into the library"
                persist_file_outcome(
                    row,
                    failed_file_outcome("copy_failed", "The file could not be copied into the library."),
                )
                session.commit()
                continue
            row.storage_key = key
            row.content_sha256 = sha256
            row.pending_copy_key = None
            row.pending_copy_sha256 = None
            verified_present[sha256] = row.original_name
            # The bytes are already published in the library, so record the row
            # now. If the user cancels during classification, the files copied
            # so far stay in the period instead of vanishing with the rollback.
            session.commit()
            copied_count += 1

            if source.suffix.lower() == ".xls":
                from apps.engine.parsers.office import anydoc_available
                if not anydoc_available():
                    row.classify_reason = "Legacy .xls reader unavailable. Convert this file to .xlsx or .csv."
                    persist_file_outcome(row, failed_file_outcome("classification_failed", row.classify_reason))
                    session.commit()
                    continue
            try:
                # Classification must read the original document bytes. When
                # import encryption is enabled the library copy is ciphertext
                # by this point, so classify a short-lived decrypted copy in
                # app-private staging (a plaintext copy is passed through).
                from apps.engine import vault_access

                with vault_access.readable(dest) as classify_path_source:
                    with parsing_budget(lambda: job_cancel_requested(job_id)):
                        result = classify_path(classify_path_source)
            except ParseCancelled:
                raise JobCancelled() from None
            except BudgetExceeded:
                row.classify_reason = "This document exceeded the parsing limit."
                persist_file_outcome(row, failed_file_outcome("parser_budget", row.classify_reason))
                session.commit()
                continue
            except Exception as exc:
                _log.warning("File classification failed (%s)", type(exc).__name__)
                row.classify_reason = "Could not identify this document. Review the file type and retry."
                persist_file_outcome(
                    row, failed_file_outcome("classification_failed", row.classify_reason)
                )
                session.commit()
                continue
            _store_classification(row, result)
            session.commit()
            if not _counts_toward_allowance(row):
                copied_count -= 1

        session.expire(job)
        session.refresh(job)
        if job.status == "cancel_requested":
            raise JobCancelled()
        if quota_deferred:
            try:
                if copied_count == 0:
                    # Keep conservative admission for a batch with no
                    # chargeable files at all (the pinned unknown-only-at-cap
                    # rule): the operator still sees the allowance message.
                    raise ValueError(_QUOTA_MESSAGE)
                assert_can_ingest(copied_count)
            except ValueError:
                # The chargeable files do not fit after all: remove every
                # copy/row from this refused job so it stays "No files were
                # imported" and nothing is charged.
                _discard_refused_job(session, job, job_id)
                raise
        job.status = "parsing"
        session.commit()
        period_id = period.id
        try:
            reuse = False
            if already_present and not to_copy:
                from apps.engine.pipeline import duplicate_intake_has_current_pack

                reuse = duplicate_intake_has_current_pack(period_id, job_id=job_id)
            check_cancel()
            if reuse:
                pack_result = None
            else:
                pack_rollback = _capture_pack_rollback(session, period, staging, job_id)
                pack_result = parse_period_banks(period_id, job_id)
        except JobCancelled:
            finish_cancelled_job(job_id, usage_session=usage_session)
            raise
        job = session.get(Job, job_id)
        if job is not None:
            # Record the charge before the terminal status becomes visible.
            try:
                _charge_stored_rows(session, job_id, usage_session)
            except ValueError:
                # A concurrent import consumed the remaining allowance after
                # this job was admitted. Refuse cleanly instead of retaining
                # uncharged overflow rows or exceeding the plan limit.
                _discard_refused_parsed_job(
                    session, job, job_id, period_id, pack_rollback
                )
                raise
            job = session.get(Job, job_id) or job
            job.status = _period_job_status(session, period_id)
            job.error_message = _job_error_message(pack_result, job.status)
            review_message = _archive_review_message(preflight.archives)
            if review_message:
                # Keep the archive-specific reason even when pre-flight already
                # supplied a generic blocking message (for example "no usable
                # rows"): it is the only explanation of what happened to the
                # archive or its oversized/linked members.
                existing_message = (job.error_message or "").strip()
                if existing_message and review_message not in existing_message:
                    job.error_message = redact_known_passwords(
                        f"{review_message} {existing_message}"
                    )[:500]
                elif not existing_message:
                    job.error_message = review_message
                else:
                    job.error_message = existing_message
                if job.status == "done":
                    job.status = "done_with_warnings"
            job.finished_at = utcnow()
            session.query(StoredFile).filter(StoredFile.job_id == job_id).update(
                {StoredFile.source_path: None, StoredFile.planned_sha256: None},
                synchronize_session=False,
            )
            session.commit()
            _delete_rollback_journal(job_id)
        return get_job(job_id) or {"id": job_id, "status": "done", "files": []}
    except JobCancelled:
        try:
            session.rollback()
        except Exception:
            pass
        if quota_deferred and remaining_hint is not None and copied_count > remaining_hint:
            # A deferred batch cancelled after copying more chargeable files
            # than the allowance has left must not retain or charge them.
            _discard_job_intake(session, job_id)
            fail_job(job_id, _QUOTA_MESSAGE)
            _clear_resume_plan_for_job(job_id)
            raise ValueError(_QUOTA_MESSAGE) from None
        finish_cancelled_job(job_id, usage_session=usage_session)
        raise
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        try:
            _charge_stored_rows(session, job_id, usage_session)
        except ValueError as charge_exc:
            if _is_quota_refusal(charge_exc):
                if period_id is not None:
                    _discard_refused_parsed_job(
                        session, job, job_id, period_id, pack_rollback
                    )
                else:
                    _discard_job_intake(session, job_id)
            else:
                _log.warning("Usage for this import could not be recorded yet.")
        if period_id is not None:
            try:
                if _is_export_consent_refusal(exc):
                    # The parser refused before writing any pack output, so
                    # the prior pack is already intact; only the backup journal
                    # needs dropping (including an external backup that must
                    # not be restored without consent).
                    _delete_rollback_journal(job_id)
                else:
                    _restore_pack_rollback(session, period_id, job_id)
            except Exception:  # noqa: BLE001 - recovery can retry the journal
                pass
        _mark_unfinished_files_failed(session, job_id)
        fail_job(job_id, _user_job_error(exc))
        _clear_resume_plan_for_job(job_id)
        raise
    finally:
        session.close()
        try:
            staging.close()
        except OSError:
            _log.warning("Temporary archive cleanup could not complete.")


def override_kind(file_id: int, kind: str) -> dict:
    if kind not in KINDS:
        raise ValueError("That is not a known file type.")
    key = _parse_id(file_id)
    if key is None:
        raise ValueError("File was not found.")
    session = get_session()
    try:
        row = session.get(StoredFile, key)
        if row is None:
            raise ValueError("File was not found.")
        row.override_kind = None if kind == row.detected_kind else kind
        if kind != "unknown":
            row.classify_reason = f"manually set to {KIND_LABELS[kind]}"
        session.commit()
        session.refresh(row)
        return _file_dict(row)
    finally:
        session.close()


def set_file_currency(file_id: int, code: str | None) -> dict:
    """Set or clear a manual currency override for one source file.

    A statement with confirmed, explicit currency evidence cannot be relabelled
    to a different currency.  Ambiguous, unknown, or weakly inferred statements
    can be corrected by the user.  Amounts are never converted.
    """
    chosen = (code or "").strip().upper() or None
    if chosen is not None and not is_known(chosen):
        raise ValueError("That is not a known ISO currency code.")
    key = _parse_id(file_id)
    if key is None:
        raise ValueError("File was not found.")
    session = get_session()
    try:
        row = session.get(StoredFile, key)
        if row is None:
            raise ValueError("File was not found.")
        detected_code = (getattr(row, "currency_code", None) or "").upper() or None
        detected_status = getattr(row, "currency_status", None)
        if (
            chosen is not None
            and detected_status == "confirmed"
            and detected_code is not None
            and chosen != detected_code
        ):
            raise ValueError(
                f"This statement clearly shows {detected_code}. "
                f"A manual override to {chosen} would contradict the source file."
            )
        row.currency_override = chosen
        session.commit()
        session.refresh(row)
        return _file_dict(row)
    finally:
        session.close()


def reparse_period(period_id: int, job_id: int | None = None) -> dict:
    pid = _parse_id(period_id)
    if pid is None:
        raise ValueError("Period was not found.")
    if job_id is None:
        job_id = start_job(pid)["id"]
    key = _parse_id(job_id)
    if key is None:
        raise ValueError("Job was not found.")
    with _claim_job(key):
        return _reparse_period_claimed(pid, key)


def _reparse_period_claimed(period_id: int, job_id: int) -> dict:
    session = get_session()
    try:
        job = session.get(Job, job_id)
        if job is None or job.period_id != period_id:
            raise ValueError("This job does not belong to the selected period.")
        session.expire(job)
        session.refresh(job)
        if job.status == "cancel_requested":
            finish_cancelled_job(job_id)
            raise JobCancelled()
        job.status = "parsing"
        session.commit()
        try:
            pack_result = parse_period_banks(period_id, job_id)
        except JobCancelled:
            finish_cancelled_job(job_id)
            raise
        job = session.get(Job, job_id)
        if job is not None:
            job.status = _period_job_status(session, period_id)
            job.error_message = _job_error_message(pack_result, job.status)
            job.finished_at = utcnow()
            session.commit()
        return get_job(job_id) or {
            "id": job_id,
            "period_id": period_id,
            "status": "done_with_warnings",
            "files": [],
        }
    except JobCancelled:
        try:
            session.rollback()
        except Exception:
            pass
        finish_cancelled_job(job_id)
        raise
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        _mark_unfinished_files_failed(session, job_id)
        fail_job(job_id, _user_job_error(exc))
        raise
    finally:
        session.close()


def _period_job_status(session, period_id: int) -> str:
    session.expire_all()
    outcomes = [
        row.parse_outcome
        for row in session.query(StoredFile).filter(StoredFile.period_id == period_id)
    ]
    return derive_job_status(outcomes)


def _job_error_message(pack_result: dict | None, status: str) -> str | None:
    """A blocking pre-flight finding becomes the job's own message.

    The job status itself still comes from the per-file outcomes, so the
    existing job path (and the UI that reads it) does not change shape.
    """
    blocking = ((pack_result or {}).get("preflight") or {}).get("blocking") or []
    messages = [
        str(item.get("message") or "").strip()
        for item in blocking
        if isinstance(item, dict)
    ]
    messages = [message for message in messages if message]
    if messages:
        return redact_known_passwords(" ".join(messages))[:500]
    return "No files could be processed." if status == "failed" else None


def _mark_unfinished_files_failed(session, job_id: int) -> None:
    try:
        session.expire_all()
        job = session.get(Job, job_id)
        if job is None:
            return
        rows = (
            session.query(StoredFile)
            .filter(
                StoredFile.job_id == job.id,
                StoredFile.processed_at.is_(None),
            )
            .all()
        )
        for row in rows:
            persist_file_outcome(
                row,
                failed_file_outcome(
                    "infrastructure_error",
                    "Processing could not finish because an internal service failed.",
                ),
            )
        session.commit()
    except Exception as exc:
        try:
            session.rollback()
        except Exception:
            pass
        # Files that stay "processing" are never retried, so a failure here
        # hides itself from both the user and the log unless we say so.
        _log.warning(
            "Could not mark unfinished files of job %s as failed: %s", job_id, exc
        )
