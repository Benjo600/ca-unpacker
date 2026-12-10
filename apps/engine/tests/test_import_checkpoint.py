"""Focused tests for the standalone SQLite import checkpoint proof."""
import hashlib
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from apps.engine.import_checkpoint import (
    ImportCheckpoint,
    ImportScope,
    MAX_CHECKPOINT_ITEMS,
    PublishedCopy,
    UsageIntent,
)


def copy(name="stored-a", data=b"same bytes", month="2026-12"):
    return PublishedCopy(hashlib.sha256(data).hexdigest(), name, month)


class ImportCheckpointTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = Path(self.folder.name) / "checkpoint.sqlite"
        self.scope = ImportScope("account", "org", "client", "period")

    def test_reopen_resumes_exact_next_item_and_preserves_receipt(self):
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch", ["a", "b", "c"])
            self.assertEqual(j.next_item(self.scope, "batch"), "a")
            first = j.finish_item(self.scope, "batch", "a", copy())
            self.assertEqual(first.status, "retained")
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch", ["a", "b", "c"])
            self.assertEqual(j.next_item(self.scope, "batch"), "b")
            self.assertEqual(j.finish_item(self.scope, "batch", "a", copy()), first)
            self.assertEqual(j.pending_usage(self.scope), [UsageIntent(first.receipt_id, "2026-12")])
            self.assertEqual(j.finish_item(self.scope, "batch", "b", None).status, "unavailable")
        with ImportCheckpoint(self.db) as j:
            self.assertEqual(j.next_item(self.scope, "batch"), "c")
            j.finish_item(self.scope, "batch", "c", copy("stored-c", b"different"))
            self.assertIsNone(j.next_item(self.scope, "batch"))
            self.assertEqual(len(j.pending_usage(self.scope)), 2)

    def test_duplicate_content_across_batches_links_existing_ref_without_usage(self):
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch-1", ["a"])
            first = j.finish_item(self.scope, "batch-1", "a", copy())
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch-2", ["b"])
            duplicate = j.finish_item(self.scope, "batch-2", "b", copy("extra-copy"))
            self.assertEqual((duplicate.status, duplicate.retained_ref), ("duplicate", "stored-a"))
            self.assertIsNone(duplicate.receipt_id)
            self.assertEqual(j.pending_usage(self.scope), [UsageIntent(first.receipt_id, "2026-12")])

    def test_each_scope_dimension_isolated(self):
        others = [
            ImportScope("other", "org", "client", "period"),
            ImportScope("account", "other", "client", "period"),
            ImportScope("account", "org", "other", "period"),
            ImportScope("account", "org", "client", "other"),
        ]
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch", ["a"])
            first = j.finish_item(self.scope, "batch", "a", copy())
            receipts = {first.receipt_id}
            for scope in others:
                with self.subTest(scope=scope):
                    with self.assertRaises(LookupError):
                        j.next_item(scope, "batch")
                    self.assertEqual(j.pending_usage(scope), [])
                    self.assertFalse(j.acknowledge_usage(scope, first.receipt_id))
                    j.create_batch(scope, "batch", ["a"])
                    current = j.finish_item(scope, "batch", "a", copy())
                    self.assertEqual(current.status, "retained")
                    self.assertNotIn(current.receipt_id, receipts)
                    receipts.add(current.receipt_id)

    def test_rollback_between_retained_index_and_receipt_then_restart(self):
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch", ["a"])
        # Abort the receipt write after the retained-index insert; the DB
        # should roll back both and leave the cursor on the same item.
        # `closing`, not `with connect()`, so Windows can delete the temp file.
        with closing(sqlite3.connect(self.db)) as db:
            db.execute(
                "CREATE TRIGGER fail_once BEFORE INSERT ON import_checkpoint_usage "
                "BEGIN SELECT RAISE(ABORT, 'test fault'); END"
            )
            db.commit()
        with ImportCheckpoint(self.db) as j:
            with self.assertRaisesRegex(sqlite3.IntegrityError, "test fault"):
                j.finish_item(self.scope, "batch", "a", copy())
            self.assertEqual(j.next_item(self.scope, "batch"), "a")
            self.assertEqual(j.pending_usage(self.scope), [])
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("DROP TRIGGER fail_once")
            db.commit()
        with ImportCheckpoint(self.db) as j:
            result = j.finish_item(self.scope, "batch", "a", copy())
            self.assertEqual(result.status, "retained")
            self.assertIsNone(j.next_item(self.scope, "batch"))
            self.assertEqual(len(j.pending_usage(self.scope)), 1)

    def test_forced_process_exit_rolls_back_copy_and_leaves_same_resume_cursor(self):
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch", ["a"])
        child = """
import os
import sys
from apps.engine.import_checkpoint import ImportCheckpoint, ImportScope, PublishedCopy
scope = ImportScope("account", "org", "client", "period")
with ImportCheckpoint(sys.argv[1]) as journal:
    journal._db.create_function("stop_process", 0, lambda: os._exit(42))
    journal._db.execute(
        "CREATE TEMP TRIGGER stop_now BEFORE INSERT ON import_checkpoint_usage "
        "BEGIN SELECT stop_process(); END"
    )
    journal.finish_item(scope, "batch", "a", PublishedCopy("a" * 64, "stored-a", "2026-12"))
"""
        result = subprocess.run([sys.executable, "-c", child, str(self.db)], timeout=10)
        self.assertEqual(result.returncode, 42)
        with ImportCheckpoint(self.db) as j:
            self.assertEqual(j.next_item(self.scope, "batch"), "a")
            self.assertEqual(j.pending_usage(self.scope), [])
            saved = j.finish_item(self.scope, "batch", "a", PublishedCopy("a" * 64, "stored-a", "2026-12"))
            self.assertEqual(saved.status, "retained")
            self.assertEqual(j.pending_usage(self.scope), [UsageIntent(saved.receipt_id, "2026-12")])

    def test_acknowledge_is_idempotent_and_does_not_allow_rebilling(self):
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch", ["a"])
            result = j.finish_item(self.scope, "batch", "a", copy())
        with ImportCheckpoint(self.db) as j:
            self.assertEqual(j.pending_usage(self.scope), [UsageIntent(result.receipt_id, "2026-12")])
            self.assertTrue(j.acknowledge_usage(self.scope, result.receipt_id))
            self.assertTrue(j.acknowledge_usage(self.scope, result.receipt_id))
        with ImportCheckpoint(self.db) as j:
            self.assertEqual(j.finish_item(self.scope, "batch", "a", copy()), result)
            self.assertEqual(j.pending_usage(self.scope), [])

    def test_rejects_replayed_input_changes_including_usage_month(self):
        with ImportCheckpoint(self.db) as j:
            j.create_batch(self.scope, "batch", ["a"])
            result = j.finish_item(self.scope, "batch", "a", copy())
            for altered in [copy("elsewhere"), copy(data=b"changed"), copy(month="2027-01"), None]:
                with self.subTest(altered=altered):
                    with self.assertRaisesRegex(ValueError, "immutable"):
                        j.finish_item(self.scope, "batch", "a", altered)
            self.assertEqual(j.pending_usage(self.scope), [UsageIntent(result.receipt_id, "2026-12")])

    def test_manifest_bounded_distinct_and_in_order(self):
        with ImportCheckpoint(self.db) as j:
            for keys in ([], ["x", "x"], [str(i) for i in range(MAX_CHECKPOINT_ITEMS + 1)]):
                with self.assertRaises(ValueError):
                    j.create_batch(self.scope, "bad", keys)
                with self.assertRaises(LookupError):
                    j.next_item(self.scope, "bad")
            keys = [str(i) for i in range(MAX_CHECKPOINT_ITEMS)]
            j.create_batch(self.scope, "batch", keys)
            with self.assertRaisesRegex(ValueError, "different items"):
                j.create_batch(self.scope, "batch", list(reversed(keys)))
            with self.assertRaisesRegex(ValueError, "current item"):
                j.finish_item(self.scope, "batch", "1", copy())
            self.assertEqual(j.next_item(self.scope, "batch"), "0")

    def test_pending_usage_scan_remains_bounded_as_batches_accumulate(self):
        with ImportCheckpoint(self.db) as j:
            keys = [str(i) for i in range(MAX_CHECKPOINT_ITEMS)]
            j.create_batch(self.scope, "first", keys)
            for key in keys:
                j.finish_item(self.scope, "first", key, copy(key, key.encode()))
            j.create_batch(self.scope, "next", ["more"])
            more = j.finish_item(self.scope, "next", "more", copy("more", b"more"))
            pending = j.pending_usage(self.scope)
            self.assertEqual(len(pending), MAX_CHECKPOINT_ITEMS)
            self.assertNotIn(more.receipt_id, {intent.receipt_id for intent in pending})
            self.assertTrue(j.acknowledge_usage(self.scope, pending[0].receipt_id))
            self.assertIn(more.receipt_id, {intent.receipt_id for intent in j.pending_usage(self.scope)})


if __name__ == "__main__":
    unittest.main()
