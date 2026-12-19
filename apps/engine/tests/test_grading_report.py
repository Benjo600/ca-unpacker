"""Grading progress reports and queue runner safety helpers."""

from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import grading_report  # noqa: E402
import grade_queue  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


def _write_rows(path: Path, results: list[tuple[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "result", "detail"])
        writer.writeheader()
        for index, (result, detail) in enumerate(results):
            writer.writerow({"path": f"docs/x{index}.pdf", "result": result, "detail": detail})


class GradingReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.root = self.base / "factory"
        self.reports = self.base / "reports"
        generated = self.root / "02_GENERATED_DOCUMENTS"
        for index in range(3):
            shard = generated / f"shard-{index:06d}"
            shard.mkdir(parents=True)
            (shard / "_factory.json").write_text("{}", encoding="utf-8")
        _write_rows(
            self.root / "08_REGRESSION" / "shard-000000.csv",
            [("pass", ""), ("pass", ""), ("fail", "balance 'mismatch' != 'match'")],
        )
        _write_rows(
            self.root / "07_RESULTS" / "shard-000001.csv",
            [("pass", "")],
        )
        checkpoints = self.root / "12_CHECKPOINTS"
        checkpoints.mkdir(parents=True)
        (checkpoints / "GRADING-RUNNER.json").write_text(
            json.dumps({
                "pid": 999999,
                "stage": "grading",
                "heartbeat_at": datetime.now(IST).isoformat(timespec="seconds"),
                "workers": 2,
                "batch_size": 12,
                "current_shards": ["shard-000002"],
                "last_batch": {
                    "batch": 7,
                    "documents": 1200,
                    "pass": 1196,
                    "fail": 4,
                    "seconds": 1100,
                    "docs_per_hour": 3927,
                    "shards_graded": ["shard-000000", "shard-000001"],
                    "failed_shards": [],
                },
            }),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_report_has_every_required_measure_and_honest_numbers(self) -> None:
        now = datetime(2026, 12, 18, 12, 0, tzinfo=IST)
        path = grading_report.write_for_slot(
            "midday", now, root=self.root, directory=self.reports
        )
        self.assertIsNotNone(path)
        text = path.read_text(encoding="utf-8")
        for heading in (
            "Total generated documents",
            "Unique documents graded",
            "Passed",
            "Failed",
            "Remaining backlog",
            "Grading percentage",
            "Latest completed shard",
            "Next shard",
            "Grading speed",
            "Worker status",
            "Memory and disk",
            "Failures and investigation status",
            "Latest saved checkpoint",
        ):
            self.assertIn(heading, text)
        self.assertIn("300", text)  # 3 shards x 100 generated
        self.assertIn("| Unique documents graded | 4 |", text)
        self.assertIn("| Passed | 3 |", text)
        self.assertIn("| Failed | 1 |", text)
        self.assertIn("`shard-000001`", text)
        self.assertIn("`shard-000002`", text)
        self.assertIn("3,927 docs/hour", text)
        self.assertIn("balance 'mismatch' != 'match'", text)
        self.assertIn("2 / 12", text)
        log = self.reports / "GRADING-REPORT-LOG.jsonl"
        entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["report"], path.name)

    def test_second_call_same_slot_is_not_duplicated(self) -> None:
        now = datetime(2026, 12, 18, 12, 0, tzinfo=IST)
        first = grading_report.write_for_slot("midday", now, root=self.root, directory=self.reports)
        again = grading_report.write_for_slot("midday", now, root=self.root, directory=self.reports)
        self.assertEqual(first, again)
        files = list(self.reports.glob("grading-progress-midday-20261218-*.md"))
        self.assertEqual(len(files), 1)

    def test_missing_speed_is_reported_as_unknown_not_invented(self) -> None:
        (self.root / "12_CHECKPOINTS" / "GRADING-RUNNER.json").unlink()
        now = datetime(2026, 12, 18, 12, 0, tzinfo=IST)
        path = grading_report.write_for_slot("midday", now, root=self.root, directory=self.reports)
        text = path.read_text(encoding="utf-8")
        self.assertIn("not yet measured", text)
        self.assertIn("alive: **no**", text)

    def test_scheduled_report_hook_writes_grading_report(self) -> None:
        import scheduled_report

        previous = os.environ.get("CA_REPORT_DIR")
        os.environ["CA_REPORT_DIR"] = str(self.reports)
        calls = []
        original = grading_report.write_for_slot

        def fake_write(slot, now, *, force=False, **kwargs):
            calls.append((slot, now))
            return original(slot, now, root=self.root, directory=self.reports, force=force)

        try:
            with mock.patch.object(grading_report, "write_for_slot", side_effect=fake_write):
                code = scheduled_report.main(
                    ["--slot", "midday", "--now", "2026-12-18T12:00:00+05:30"]
                )
        finally:
            if previous is None:
                os.environ.pop("CA_REPORT_DIR", None)
            else:
                os.environ["CA_REPORT_DIR"] = previous
        self.assertEqual(code, 0)
        self.assertEqual(len(calls), 1)
        self.assertTrue(list(self.reports.glob("grading-progress-midday-20261218-1200.md")))


class QueueRunnerSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / "12_CHECKPOINTS").mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_one_runner_owns_the_lock_and_release_frees_it(self) -> None:
        runner = grade_queue.Runner(self.root)
        self.assertTrue(runner.acquire())
        second = grade_queue.Runner(self.root)
        self.assertFalse(second.acquire())
        runner.release()
        self.assertTrue(second.acquire())
        second.release()

    def test_a_dead_runners_lock_is_moved_aside_not_deleted(self) -> None:
        lock = self.root / "12_CHECKPOINTS" / grade_queue.LOCK_NAME
        lock.write_text(json.dumps({"pid": 999999, "started_at": "2026-01-01T00:00:00+05:30"}), encoding="utf-8")
        runner = grade_queue.Runner(self.root)
        self.assertTrue(runner.acquire())
        stale = list((self.root / "12_CHECKPOINTS").glob(grade_queue.LOCK_NAME + ".stale-*"))
        self.assertEqual(len(stale), 1)
        runner.release()

    def test_invalid_result_file_is_quarantined_never_silently_folded(self) -> None:
        results = self.root / "07_RESULTS"
        results.mkdir()
        (results / "shard-000001.csv").write_text("path,result\nonly,pass\n", encoding="utf-8")
        runner = grade_queue.Runner(self.root)
        ok, rows, passed, failed = runner._validate_csv("shard-000001")
        self.assertFalse(ok)
        self.assertEqual((rows, passed, failed), (0, 0, 0))
        self.assertFalse((results / "shard-000001.csv").exists())
        quarantined = list((self.root / "12_CHECKPOINTS" / "quarantine").glob("shard-000001-invalid-*.csv"))
        self.assertEqual(len(quarantined), 1)

    def test_valid_result_file_is_counted(self) -> None:
        results = self.root / "07_RESULTS"
        results.mkdir()
        _write_rows(results / "shard-000002.csv", [("pass", "")] * 98 + [("fail", "x")] * 2)
        runner = grade_queue.Runner(self.root)
        ok, rows, passed, failed = runner._validate_csv("shard-000002")
        self.assertTrue(ok)
        self.assertEqual((rows, passed, failed), (100, 98, 2))

    def test_resource_snapshot_reports_memory_and_disk(self) -> None:
        memory = grade_queue.memory_stats()
        disk = grade_queue.disk_stats(self.root)
        self.assertIn("available_mb", memory)
        self.assertIn("free_gb", disk)


if __name__ == "__main__":
    unittest.main()
