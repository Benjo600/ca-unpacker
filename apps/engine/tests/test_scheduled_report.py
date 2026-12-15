"""Scheduled reporting: real slots, no invented numbers, recorded delivery.

The previous suite tested the synthetic-corpus report generator that this
replacement deliberately removed. These tests hold the properties that matter
now: IST timestamps, duplicate refusal, missed slots recorded rather than
fabricated, and a delivery log that matches the file on disk.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import scheduled_report  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))


class ScheduledReportTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self._previous = os.environ.get("CA_REPORT_DIR")
        os.environ["CA_REPORT_DIR"] = str(self.dir)

    def tearDown(self) -> None:
        if self._previous is None:
            os.environ.pop("CA_REPORT_DIR", None)
        else:
            os.environ["CA_REPORT_DIR"] = self._previous
        self._tmp.cleanup()

    def _at(self, hour: int, minute: int = 0) -> datetime:
        return datetime(2026, 12, 14, hour, minute, tzinfo=IST)

    def _files(self, pattern: str = "*.md") -> list[Path]:
        return sorted(self.dir.glob(pattern))

    def test_a_report_is_written_for_the_slot_in_ist(self) -> None:
        written = scheduled_report.run("midday", self._at(12, 0), catch_up=False)
        self.assertEqual(len(written), 1)
        text = written[0].read_text(encoding="utf-8")
        self.assertIn("Scheduled slot: 12:00 Asia/Kolkata", text)
        self.assertIn("+0530", text)
        self.assertIn("## Repository state", text)

    def test_no_test_number_is_invented_when_no_log_exists(self) -> None:
        original = scheduled_report.REPO
        try:
            scheduled_report.REPO = self.dir
            text = scheduled_report.build_report("morning", self._at(10, 45), False)
        finally:
            scheduled_report.REPO = original
        self.assertIn("No verification log is committed yet", text)
        self.assertNotIn("100.00%", text)
        self.assertNotIn("Accuracy", text)

    def test_a_second_run_for_the_same_slot_and_day_is_refused(self) -> None:
        scheduled_report.run("morning", self._at(10, 45), catch_up=False)
        again = scheduled_report.run("morning", self._at(11, 30), catch_up=False)
        self.assertEqual(again, [])
        self.assertEqual(len(self._files("scheduled-morning-20261214-*.md")), 1)

    def test_force_allows_a_deliberate_second_report(self) -> None:
        scheduled_report.run("morning", self._at(10, 45), catch_up=False)
        forced = scheduled_report.run("morning", self._at(11, 30), catch_up=False, force=True)
        self.assertEqual(len(forced), 1)
        self.assertEqual(len(self._files("scheduled-morning-20261214-*.md")), 2)

    def test_a_missed_slot_is_recorded_not_fabricated(self) -> None:
        scheduled_report.run("morning", self._at(12, 0), catch_up=True)
        missed = self._files("*MISSED.md")
        self.assertTrue(missed, "no missed record was written")
        text = missed[0].read_text(encoding="utf-8")
        self.assertIn("No historical report has been invented", text)
        self.assertNotIn("## Repository state", text)

    def test_the_running_slot_is_never_marked_missed(self) -> None:
        scheduled_report.run("midday", self._at(12, 0), catch_up=True)
        self.assertEqual(self._files("scheduled-midday-20261214-*-MISSED.md"), [])
        self.assertEqual(len(self._files("scheduled-midday-20261214-*.md")), 1)

    def test_every_delivery_is_logged_with_the_file_hash(self) -> None:
        written = scheduled_report.run("afternoon", self._at(14, 15), catch_up=False)
        log = self.dir / "DELIVERY-LOG.jsonl"
        self.assertTrue(log.is_file())
        entries = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(len(entries), len(written))
        report = written[0]
        record = next(e for e in entries if e["report"] == report.name)
        self.assertEqual(record["sha256"], hashlib.sha256(report.read_bytes()).hexdigest())
        self.assertEqual(record["slot"], "afternoon")
        self.assertIn("+05:30", record["delivered_at"])

    def test_latest_md_matches_the_last_report(self) -> None:
        written = scheduled_report.run("late", self._at(15, 45), catch_up=False)
        latest = self.dir / "LATEST.md"
        self.assertEqual(latest.read_text(encoding="utf-8"), written[0].read_text(encoding="utf-8"))

    def test_all_five_required_slots_exist(self) -> None:
        for slot in ("morning", "midday", "afternoon", "late", "final"):
            self.assertIn(slot, scheduled_report.SLOTS)
        self.assertEqual(scheduled_report.SLOTS["morning"], (10, 45))
        self.assertEqual(scheduled_report.SLOTS["midday"], (12, 0))
        self.assertEqual(scheduled_report.SLOTS["afternoon"], (14, 15))
        self.assertEqual(scheduled_report.SLOTS["late"], (15, 45))
        self.assertEqual(scheduled_report.SLOTS["final"], (1, 0))

    def test_completed_task_list_does_not_repeat_the_same_commit_and_label(self) -> None:
        original = scheduled_report.REPO
        try:
            scheduled_report.REPO = self.dir
            docs = self.dir / "docs"
            docs.mkdir()
            (docs / "TASK-QUEUE.json").write_text(
                json.dumps({
                    "completed": [{"commit": "abc123", "summary": "one task"}],
                    "pending": [{"status": "done", "commit": "abc123", "task": "one task"}],
                }),
                encoding="utf-8",
            )
            text = scheduled_report.completed_tasks()
        finally:
            scheduled_report.REPO = original
        self.assertEqual(text.count("one task"), 1)

    def test_report_contains_required_security_sections(self) -> None:
        original = scheduled_report.REPO
        try:
            scheduled_report.REPO = self.dir
            written = scheduled_report.run("morning", self._at(10, 45), catch_up=False)
        finally:
            scheduled_report.REPO = original
        text = written[0].read_text(encoding="utf-8")
        for heading in (
            "Completed security tasks",
            "Current active task",
            "Tests passed and failed",
            "Commit and push verification",
            "Outstanding security risks",
            "Human or Windows validation still required",
            "Next task and expected action",
        ):
            self.assertIn(f"## {heading}", text)
        self.assertIn("No cybersecurity task record is available", text)


if __name__ == "__main__":
    unittest.main()
