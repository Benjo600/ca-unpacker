"""Contract tests for the synthetic document factory.

These tests never touch the default factory root: every shard is built inside a
temporary directory, so running the suite cannot disturb a long generation run.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.docfactory.config import BY_KEY, CATEGORIES, PLANNED_TOTAL, SUPPORTED, SUPPORTED_TARGET
from tools.docfactory.generate import (
    NotEnoughSpace,
    _build,
    generate_shard,
    pool_result_action,
    worker_job,
    verify_shard,
)
from tools.docfactory.plan import ShardSpec, allocate, plan, shard_dir, split_counts
from tools.docfactory.state import FactoryBusy, FactoryLock, shard_marker


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class AllocationTests(unittest.TestCase):
    def test_full_target_matches_the_plan_and_leaves_unsupported_at_zero(self) -> None:
        counts = allocate(PLANNED_TOTAL)

        self.assertEqual(sum(counts.values()), SUPPORTED_TARGET)
        for category in CATEGORIES:
            if category.supported:
                self.assertEqual(counts[category.key], category.target)
            else:
                self.assertEqual(counts.get(category.key, 0), 0)

    def test_a_small_run_is_a_proportional_sample_not_an_even_split(self) -> None:
        counts = allocate(500)

        self.assertEqual(sum(counts.values()), 500)
        self.assertGreater(counts["bank_statements"], counts["registers"])
        self.assertNotIn("receipts_notes", counts)

    def test_variant_split_always_sums_to_the_document_count(self) -> None:
        for count in (1, 3, 7, 12, 100, 250, 999):
            for category in SUPPORTED:
                split = split_counts(count, category.variants)
                self.assertEqual(sum(part for _name, part in split), count, category.key)
                self.assertTrue(all(part > 0 for _name, part in split))


class PlanTests(unittest.TestCase):
    def test_plan_is_deterministic_and_bounded(self) -> None:
        first = plan(1000, shard_size=100)
        second = plan(1000, shard_size=100)

        self.assertEqual(first, second)
        self.assertTrue(all(shard.count <= 100 for shard in first))
        self.assertEqual(len({shard.seed for shard in first}), len(first))
        self.assertEqual(sum(shard.count for shard in first), 1000)
        self.assertEqual([shard.index for shard in first], list(range(len(first))))

    def test_shard_never_spans_two_categories(self) -> None:
        shards = plan(PLANNED_TOTAL, shard_size=1000)
        seen = []
        for shard in shards:
            if not seen or seen[-1] != shard.category:
                seen.append(shard.category)
        self.assertEqual(len(seen), len(set(seen)))


class GradeResumeTests(unittest.TestCase):
    def test_a_finished_report_counts_as_done(self) -> None:
        from tools.docfactory.__main__ import report_is_current

        with tempfile.TemporaryDirectory(prefix="docfactory-grade-") as tmp:
            destination = Path(tmp) / "shard-000000.csv"
            marker = Path(tmp) / "_factory.json"
            marker.write_text("{}", encoding="utf-8")
            self.assertFalse(report_is_current(destination, marker))

            destination.write_text("path,result\n", encoding="utf-8")
            os.utime(destination, (marker.stat().st_atime + 30, marker.stat().st_mtime + 30))
            self.assertTrue(report_is_current(destination, marker))

            # A shard rebuilt after the report is not covered by that report.
            os.utime(marker, (destination.stat().st_atime + 60, destination.stat().st_mtime + 60))
            self.assertFalse(report_is_current(destination, marker))


class GenerationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="docfactory-")
        self.root = Path(self._tmp.name) / "factory"
        self.root.mkdir()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _generate(self, spec: ShardSpec) -> dict:
        return generate_shard(self.root, spec, min_free_bytes=0)

    def test_shard_carries_documents_ids_and_hashes_outside_the_input_folder(self) -> None:
        spec = ShardSpec(index=0, category="bank_statements", count=12, seed=7)
        marker = self._generate(spec)
        directory = shard_dir(self.root, spec)

        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(marker["count"], 12)
        self.assertEqual(manifest["file_count"], 12)
        self.assertEqual(len({entry["doc_id"] for entry in manifest["files"]}), 12)
        self.assertFalse((directory / "docs" / "manifest.json").exists())
        self.assertFalse((directory / "docs" / "index.html").exists())
        for entry in manifest["files"]:
            self.assertTrue(entry["path"].startswith("docs/"))
            self.assertEqual(sha256(directory / entry["path"]), entry["sha256"])
            self.assertTrue(entry["doc_id"].startswith(spec.name))
        self.assertEqual(verify_shard(directory, hashes=True), [])

    def test_second_run_returns_the_same_completed_shard(self) -> None:
        spec = ShardSpec(index=0, category="vendor_statements", count=8, seed=3)
        first = self._generate(spec)
        second = self._generate(spec)

        self.assertEqual(first, second)
        self.assertEqual(shard_marker(shard_dir(self.root, spec)), first)

    def test_generation_stops_before_writing_when_the_disk_reserve_is_gone(self) -> None:
        spec = ShardSpec(index=0, category="bank_statements", count=4, seed=1)
        with self.assertRaises(NotEnoughSpace):
            generate_shard(self.root, spec, min_free_bytes=10**18)
        self.assertFalse(shard_dir(self.root, spec).exists())

    def test_a_worker_that_runs_out_of_disk_asks_the_pool_to_stop(self) -> None:
        # A full disk is not this shard's fault: if it were reported as a
        # failure, every queued shard would add one and the run would look
        # broken instead of simply stopped.
        spec = ShardSpec(index=0, category="bank_statements", count=4, seed=1)
        result = worker_job((str(self.root), spec, 10**18))

        self.assertFalse(result["ok"])
        self.assertTrue(result.get("space"))
        self.assertEqual(pool_result_action(result), "stop")
        self.assertFalse(shard_dir(self.root, spec).exists())

    def test_an_ordinary_shard_failure_does_not_stop_the_pool(self) -> None:
        self.assertEqual(pool_result_action({"ok": False, "shard": "s", "error": "boom"}), "failed")
        self.assertEqual(pool_result_action({"ok": True, "marker": {}}), "done")

    def test_a_second_writer_is_refused(self) -> None:
        with FactoryLock(self.root):
            with self.assertRaises(FactoryBusy):
                FactoryLock(self.root).acquire()

    def test_sap_pdf_variants_are_not_byte_identical(self) -> None:
        """Regression: SAP PDFs only varied by row count, so intake skipped them."""
        from build_corpus import Corpus

        category = replace(BY_KEY["sap_accounting"], variants=(("sap_pdf", 100),))
        docs = self.root / "sap-docs"
        corpus = Corpus(docs, seed=11, profile="test", write_gallery=False)
        _build(corpus, category, 6)

        hashes = {sha256(path) for path in (docs / "books").glob("*.pdf")}
        self.assertEqual(len(hashes), 6)

    def test_credit_notes_are_recognised_and_kept_out_of_invoice_rows(self) -> None:
        from apps.engine.classifier import classify_path
        from apps.engine.parsers.invoice import parse_invoice_file

        spec = ShardSpec(index=0, category="credit_debit_notes", count=6, seed=9)
        self._generate(spec)
        directory = shard_dir(self.root, spec)
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))

        for entry in manifest["files"]:
            path = directory / entry["path"]
            self.assertEqual(classify_path(path).kind, "invoice", entry["path"])
            parsed = parse_invoice_file(path)
            self.assertEqual(parsed["rows"], [], entry["path"])
            self.assertEqual(len(parsed["ignored_documents"]), 1, entry["path"])
            self.assertEqual(entry["rows"], 0)

    def test_supporting_documents_are_left_out_of_the_books(self) -> None:
        from apps.engine.classifier import classify_path

        spec = ShardSpec(index=0, category="supporting_documents", count=7, seed=11)
        self._generate(spec)
        directory = shard_dir(self.root, spec)
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))

        kinds = set()
        for entry in manifest["files"]:
            path = directory / entry["path"]
            classification = classify_path(path)
            self.assertEqual(classification.kind, "unknown", entry["path"])
            self.assertIn("on purpose", classification.reason, entry["path"])
            self.assertEqual(entry["kind"], "unknown", entry["path"])
            self.assertEqual(entry["outcome"], "unclassified", entry["path"])
            self.assertIsNone(entry["rows"], entry["path"])
            kinds.add(path.name.split("_")[0])
        # A shard mixes document types instead of repeating one layout.
        self.assertGreater(len(kinds), 1)

    def test_vendor_statement_truth_matches_the_parser(self) -> None:
        from apps.engine.parsers.vendor_statement import parse_vendor_statement_file

        spec = ShardSpec(index=0, category="vendor_statements", count=8, seed=5)
        self._generate(spec)
        directory = shard_dir(self.root, spec)
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))

        for entry in manifest["files"]:
            parsed = parse_vendor_statement_file(directory / entry["path"])
            self.assertEqual(len(parsed["rows"]), entry["rows"], entry["path"])
            debit = sum(float(row.get("debit") or 0) for row in parsed["rows"])
            credit = sum(float(row.get("credit") or 0) for row in parsed["rows"])
            self.assertAlmostEqual(debit, entry["totals"]["debit"], places=2)
            self.assertAlmostEqual(credit, entry["totals"]["credit"], places=2)


if __name__ == "__main__":
    unittest.main()
