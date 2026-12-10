"""SQLite-only receipt prototype. No UI, auth, usage sender, or production caller."""
from __future__ import annotations

import hashlib
import re
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from uuid import UUID, uuid4

from apps.engine.db import IntakeReceipt, Job, Period, StoredFile, get_session, utcnow
from apps.engine.dump import INTERRUPTED_MESSAGE, MAX_FILE_BYTES, _as_naive_utc
from apps.engine.library import resolve_storage_key

_SCOPE = "No matching intake receipt for this workspace and period."
_DUPLICATE = "This period already has a catalog copy or reservation for these bytes."


@dataclass(frozen=True)
class Scope:
    owner_id: str
    organization_id: str
    usage_month: str
    client_id: int
    period_id: int

    def __post_init__(self):
        try:
            if any(str(UUID(v)) != v for v in (self.owner_id, self.organization_id)):
                raise ValueError
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}", self.usage_month):
                raise ValueError
            date.fromisoformat(self.usage_month + "-01")
            if any(type(v) is not int or v <= 0 for v in (self.client_id, self.period_id)):
                raise ValueError
        except (TypeError, ValueError, AttributeError):
            raise ValueError("Invalid receipt scope.") from None


@contextmanager
def _write():
    with get_session() as session:
        session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise


def _record(session, scope, operation_id):
    return session.query(IntakeReceipt).filter_by(operation_id=operation_id, **vars(scope)).one_or_none()


def _file_and_job(session, scope, file_id):
    f = session.get(StoredFile, file_id)
    p = session.get(Period, scope.period_id)
    if f is None or p is None or f.period_id != p.id or p.client_id != scope.client_id:
        raise ValueError(_SCOPE)
    job = session.get(Job, f.job_id)
    if job is None or job.period_id != p.id or job.client_id != p.client_id:
        raise ValueError(_SCOPE)
    return f, job


def _check_month(scope, job):
    created = _as_naive_utc(job.created_at)
    if created is None or created.strftime("%Y-%m") != scope.usage_month or utcnow().strftime("%Y-%m") != scope.usage_month:
        raise ValueError("Original UTC usage month is closed or uncertain; leave this copy for reconciliation.")


def _valid_identity(scope, key, digest, size):
    prefix = f"{scope.client_id}/{scope.period_id}/"
    return (
        key and key.startswith(prefix) and re.fullmatch(r"[0-9a-f]{8}_[A-Za-z0-9_.-]{1,120}", key[len(prefix):])
        and digest and re.fullmatch(r"[0-9a-f]{64}", digest) and 0 <= size <= MAX_FILE_BYTES
    )


def _has_other(session, row, digest):
    return session.query(StoredFile.id).filter(
        StoredFile.period_id == row.period_id, StoredFile.id != row.id,
        StoredFile.storage_key != "", StoredFile.content_sha256 == digest,
    ).first() is not None


def reserve(scope: Scope, file_id: int) -> str:
    """Bind a nonpayable reservation during the original trusted intake.

    A future caller must derive scope from verified account, organization and
    month before interruption. This primitive never assigns a recovery scope
    to an unreserved legacy or abandoned copy.
    """
    with _write() as session:
        row, job = _file_and_job(session, scope, file_id)
        key, digest = row.pending_copy_key, row.pending_copy_sha256
        _check_month(scope, job)
        if job.status != "routing" or row.storage_key or not _valid_identity(scope, key, digest, row.size):
            raise ValueError("No verified copy is ready for this reservation.")
        existing = session.query(IntakeReceipt).filter_by(period_id=row.period_id, content_sha256=digest).one_or_none()
        if existing is not None:
            if (
                _record(session, scope, existing.operation_id) is None or existing.file_id != row.id
                or existing.job_id != job.id or existing.storage_key != key or existing.size != row.size
            ):
                raise ValueError(_DUPLICATE)
            return existing.operation_id
        if _has_other(session, row, digest):
            raise ValueError(_DUPLICATE)
        operation_id = str(uuid4())
        session.add(IntakeReceipt(
            operation_id=operation_id, **vars(scope), file_id=row.id, job_id=job.id,
            storage_key=key, content_sha256=digest, size=row.size,
        ))
        return operation_id


def _check_final(key, digest, size):
    try:
        local = resolve_storage_key(key)
        if local.stat().st_size != size:
            raise ValueError
        h = hashlib.sha256()
        remaining = size
        with local.open("rb") as reader:
            while remaining:
                chunk = reader.read(min(remaining, 1024 * 1024))
                if not chunk:
                    raise ValueError
                h.update(chunk)
                remaining -= len(chunk)
            if reader.read(1) or h.hexdigest() != digest:
                raise ValueError
    except (OSError, ValueError):
        raise ValueError("The verified final library copy is missing or changed.") from None


def activate(scope: Scope, operation_id: str) -> str:
    """Register the final copy and payable receipt together. Does not parse or send."""
    with _write() as session:
        intent = _record(session, scope, operation_id)
        if intent is None:
            raise ValueError(_SCOPE)
        row, job = _file_and_job(session, scope, intent.file_id)
        if job.id != intent.job_id:
            raise ValueError(_SCOPE)
        if intent.activated_at is not None:
            if row.storage_key != intent.storage_key or row.content_sha256 != intent.content_sha256:
                raise ValueError("The committed copy is no longer in the catalog.")
            return intent.operation_id
        _check_month(scope, job)
        key, digest, size = intent.storage_key, intent.content_sha256, intent.size
        if (
            job.status != "failed" or job.error_message != INTERRUPTED_MESSAGE or row.storage_key
            or (row.pending_copy_key, row.pending_copy_sha256, row.size) != (key, digest, size)
            or not _valid_identity(scope, key, digest, size)
        ):
            raise ValueError("The original interrupted copy is not ready for registration.")
        if _has_other(session, row, digest):
            raise ValueError(_DUPLICATE)
        _check_final(key, digest, size)
        row.storage_key, row.content_sha256 = key, digest
        row.pending_copy_key = row.pending_copy_sha256 = None
        intent.activated_at = utcnow()
        session.flush()
        return intent.operation_id


def pending(scope: Scope) -> list[str]:
    """Operation identities, each representing one file; no local path metadata."""
    with get_session() as session:
        rows = session.query(IntakeReceipt.operation_id).filter_by(**vars(scope)).filter(
            IntakeReceipt.activated_at.is_not(None), IntakeReceipt.acknowledged_at.is_(None)
        ).order_by(IntakeReceipt.activated_at, IntakeReceipt.operation_id).limit(400).all()
        return [row[0] for row in rows]


def acknowledge(scope: Scope, operation_id: str) -> bool:
    """Store a confirmed receipt. Caller must authenticate confirmation first."""
    with _write() as session:
        row = _record(session, scope, operation_id)
        if row is None or row.activated_at is None:
            return False
        if row.acknowledged_at is None:
            row.acknowledged_at = utcnow()
        return True
