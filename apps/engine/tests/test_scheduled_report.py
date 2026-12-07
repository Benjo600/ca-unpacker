"""The scheduled progress report must state the numbers it can prove.

The report runs unattended, so nothing in it is reviewed before it is read.
These tests pin the arithmetic that matters: generated is counted from the
shards actually on disk (not from a stale generation checkpoint), graded
includes result rows still waiting for a fold, and the backlog is a subtraction
of things that were counted, never a guess.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import scheduled_report  # noqa: E402


def _write(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8")


class ScheduledReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        for index in range(3):
            shard = self.root / "02_GENERATED_DOCUMENTS" / f"shard-{index:06d}"
            (shard / "docs").mkdir(parents=True)
            _write(shard / "_factory.json", json.dumps({"shard": f"shard-{index:06d}"}))
        # A staging folder must never be counted as generated work.
        (self.root / "02_GENERATED_DOCUMENTS" / ".shard-000009.staging-1").mkdir()
        _write(
            self.root / "12_CHECKPOINTS" / "state.json",
            json.dumps({"documents": 200, "shard_size": 100, "bytes": 1024, "updated": "2026-12-07T00:00:00Z"}),
        )
        _write(
            self.root / "08_REGRESSION" / "baseline.json",
            json.dumps(
                {
                    "documents": 100,
                    "pass": 100,
                    "fail": 0,
                    "accuracy": 1.0,
                    "by_family": [
                        {"family": "banks", "documents": 100, "pass": 100, "fail": 0, "accuracy": 1.0}
                    ],
                }
            ),
        )
        _write(self.root / "08_REGRESSION" / "shard-000000.csv", "path,result\ndoc.png,pass\n")
        # One finished-but-unfolded shard: graded, counted, not yet passed.
        header = "path,result\n" + "".join(f"doc{index}.png,pass\n" for index in range(100))
        _write(self.root / "07_RESULTS" / "shard-000001.csv", header)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _report(self) -> str:
        from datetime import datetime

        return scheduled_report.build(self.root, "midday", datetime.now().astimezone())

    def test_generated_counts_shards_on_disk_not_the_stale_checkpoint(self) -> None:
        report = self._report()
        self.assertIn("| Documents generated (on disk) | 300 |", report)
        self.assertIn("| Shards generated / graded | 3 / 2 |", report)

    def test_unfolded_results_count_as_graded_but_not_as_passed(self) -> None:
        report = self._report()
        self.assertIn("| Documents graded through the real application | 200 |", report)
        self.assertIn("| Passed | 100 |", report)
        self.assertIn("Result rows not yet folded into the baseline: 100", report)

    def test_backlog_and_coverage_follow_from_the_counts(self) -> None:
        report = self._report()
        self.assertIn("| Remaining grading backlog | 100 |", report)
        self.assertIn("| Corpus graded | 66.667% |", report)
        self.assertIn("- Next queued shard: shard-000002", report)

    def test_accuracy_is_never_claimed_for_ungraded_documents(self) -> None:
        report = self._report()
        self.assertIn("Accuracy is measured only over documents", report)
        self.assertIn("not counted as passes", report)


if __name__ == "__main__":
    unittest.main()
