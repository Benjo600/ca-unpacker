"""Isolated checkpoint journal for bounded import batches.

Not called by the desktop intake. The caller must authenticate the scope,
own the library's writer lock, and verify any published copy before recording it.
This journal neither opens document paths nor sends usage to a service.
It only deduplicates copies committed to this journal, not existing library rows.
A caller must reconcile renames that precede a journal commit.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sqlite3
from uuid import NAMESPACE_URL, uuid5

MAX_CHECKPOINT_ITEMS = 100

_SCHEMA = """
CREATE TABLE IF NOT EXISTS import_checkpoint_batch (
    scope TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    cursor INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (scope, batch_id)
);
CREATE TABLE IF NOT EXISTS import_checkpoint_item (
    scope TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    item_key TEXT NOT NULL,
    status TEXT CHECK (status IN ('retained', 'duplicate', 'unavailable')),
    digest TEXT,
    requested_ref TEXT,
    retained_ref TEXT,
    month TEXT,
    receipt_id TEXT,
    PRIMARY KEY (scope, batch_id, position),
    UNIQUE (scope, batch_id, item_key),
    FOREIGN KEY (scope, batch_id) REFERENCES import_checkpoint_batch(scope, batch_id)
);
CREATE TABLE IF NOT EXISTS import_checkpoint_retained (
    scope TEXT NOT NULL,
    digest TEXT NOT NULL,
    storage_ref TEXT NOT NULL,
    PRIMARY KEY (scope, digest),
    UNIQUE (scope, storage_ref)
);
CREATE TABLE IF NOT EXISTS import_checkpoint_usage (
    scope TEXT NOT NULL,
    receipt_id TEXT NOT NULL,
    month TEXT NOT NULL,
    acknowledged INTEGER NOT NULL DEFAULT 0 CHECK (acknowledged IN (0, 1)),
    PRIMARY KEY (scope, receipt_id)
);
CREATE INDEX IF NOT EXISTS import_checkpoint_pending_usage
    ON import_checkpoint_usage (scope, acknowledged);
"""


def _opaque(value: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 128:
        raise ValueError("Expected a nonempty opaque identifier of at most 128 characters")
    return value


@dataclass(frozen=True)
class ImportScope:
    account_id: str
    organization_id: str
    client_id: str
    period_id: str

    def key(self) -> str:
        return json.dumps([_opaque(self.account_id), _opaque(self.organization_id),
                           _opaque(self.client_id), _opaque(self.period_id)])


@dataclass(frozen=True)
class PublishedCopy:
    sha256: str
    storage_ref: str  # opaque reference, never opened or treated as a path here
    usage_month: str  # normalized YYYY-MM; fixed when the verified copy is committed

    def validate(self) -> None:
        if not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ValueError("Expected a verified lowercase SHA-256 digest")
        if not re.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])", self.usage_month):
            raise ValueError("Expected a fixed usage month as YYYY-MM")
        _opaque(self.storage_ref)


@dataclass(frozen=True)
class Outcome:
    status: str
    retained_ref: str | None
    receipt_id: str | None


@dataclass(frozen=True)
class UsageIntent:
    receipt_id: str
    month: str
    # One verified, first-retained item. No charging is performed in the journal.


class ImportCheckpoint:
    """A single connection to a private SQLite journal, with explicit lifetimes."""

    def __init__(self, journal_path: Path | str):
        self._db = sqlite3.connect(journal_path, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        try:
            self._db.execute("PRAGMA foreign_keys = ON")
            self._db.executescript(_SCHEMA)
        except BaseException:
            self._db.close()
            raise

    def __enter__(self) -> ImportCheckpoint:
        return self

    def __exit__(self, *_exc) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self):
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.commit()
        except BaseException:
            self._db.rollback()
            raise

    def create_batch(self, scope: ImportScope, batch_id: str, items: list[str]) -> None:
        """Persist the bounded immutable order; same ID + same input is a retry."""
        batch_key = (scope.key(), _opaque(batch_id))
        if not 1 <= len(items) <= MAX_CHECKPOINT_ITEMS:
            raise ValueError("Batch must have 1 to 100 items")
        keys = [_opaque(item) for item in items]
        if len(set(keys)) != len(keys):
            raise ValueError("Batch items must have distinct keys")
        with self._transaction():
            existing = self._db.execute(
                "SELECT item_key FROM import_checkpoint_item WHERE scope=? AND batch_id=? "
                "ORDER BY position", batch_key,
            ).fetchall()
            if existing:
                if [row["item_key"] for row in existing] != keys:
                    raise ValueError("Batch ID already belongs to different items or order")
                return
            self._db.execute(
                "INSERT INTO import_checkpoint_batch (scope, batch_id) VALUES (?, ?)", batch_key
            )
            self._db.executemany(
                "INSERT INTO import_checkpoint_item (scope, batch_id, position, item_key)"
                " VALUES (?, ?, ?, ?)",
                ((*batch_key, index, item) for index, item in enumerate(keys)),
            )

    def _cursor(self, key: tuple[str, str]) -> int:
        row = self._db.execute(
            "SELECT cursor FROM import_checkpoint_batch WHERE scope=? AND batch_id=?", key
        ).fetchone()
        if row is None:
            raise LookupError("Batch not found in this scope")
        return row["cursor"]

    def next_item(self, scope: ImportScope, batch_id: str) -> str | None:
        key = (scope.key(), _opaque(batch_id))
        cursor = self._cursor(key)
        row = self._db.execute(
            "SELECT item_key FROM import_checkpoint_item"
            " WHERE scope=? AND batch_id=? AND position=?", (*key, cursor)
        ).fetchone()
        return None if row is None else row["item_key"]

    def finish_item(self, scope: ImportScope, batch_id: str, item_key: str,
                    copy: PublishedCopy | None) -> Outcome:
        """Commit a verified copy or unavailable item and advance exactly one position."""
        key = (scope.key(), _opaque(batch_id))
        if copy is not None:
            copy.validate()
        digest, requested_ref, month = (
            (copy.sha256, copy.storage_ref, copy.usage_month)
            if copy is not None else (None, None, None)
        )
        with self._transaction():
            cursor = self._cursor(key)
            row = self._db.execute(
                "SELECT * FROM import_checkpoint_item WHERE scope=? AND batch_id=? AND item_key=?",
                (*key, _opaque(item_key)),
            ).fetchone()
            if row is None:
                raise LookupError("Item not found in this batch")
            if row["status"] is not None:
                if (digest, requested_ref, month) != (row["digest"], row["requested_ref"], row["month"]):
                    raise ValueError("Completed item does not match the immutable input")
                return Outcome(row["status"], row["retained_ref"], row["receipt_id"])
            if row["position"] != cursor:
                raise ValueError("Finish the current item before later items")

            status, retained_ref, receipt_id = "unavailable", None, None
            if copy is not None:
                previous = self._db.execute(
                    "SELECT storage_ref FROM import_checkpoint_retained WHERE scope=? AND digest=?",
                    (key[0], digest),
                ).fetchone()
                if previous is None:
                    status, retained_ref = "retained", requested_ref
                    receipt_id = str(uuid5(NAMESPACE_URL, "ca-import-checkpoint:" + json.dumps(
                        [key[0], key[1], item_key]
                    )))
                    self._db.execute(
                        "INSERT INTO import_checkpoint_retained VALUES (?, ?, ?)",
                        (key[0], digest, retained_ref),
                    )
                    self._db.execute(
                        "INSERT INTO import_checkpoint_usage (scope, receipt_id, month)"
                        " VALUES (?, ?, ?)", (key[0], receipt_id, month)
                    )
                else:
                    status, retained_ref = "duplicate", previous["storage_ref"]

            self._db.execute(
                "UPDATE import_checkpoint_item SET status=?, digest=?, requested_ref=?,"
                " retained_ref=?, month=?, receipt_id=? WHERE scope=? AND batch_id=? AND position=?",
                (status, digest, requested_ref, retained_ref, month, receipt_id, *key, cursor),
            )
            self._db.execute(
                "UPDATE import_checkpoint_batch SET cursor=? WHERE scope=? AND batch_id=?",
                (cursor + 1, *key),
            )
            return Outcome(status, retained_ref, receipt_id)

    def pending_usage(self, scope: ImportScope) -> list[UsageIntent]:
        rows = self._db.execute(
            "SELECT receipt_id, month FROM import_checkpoint_usage"
            " WHERE scope=? AND acknowledged=0 ORDER BY rowid LIMIT ?",
            (scope.key(), MAX_CHECKPOINT_ITEMS),
        )
        return [UsageIntent(row["receipt_id"], row["month"]) for row in rows]

    def acknowledge_usage(self, scope: ImportScope, receipt_id: str) -> bool:
        """Acknowledge only after the caller receives confirmation, never on send."""
        with self._transaction():
            result = self._db.execute(
                "UPDATE import_checkpoint_usage SET acknowledged=1 WHERE scope=? AND receipt_id=?",
                (scope.key(), _opaque(receipt_id)),
            )
            return result.rowcount == 1
