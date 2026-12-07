"""Tests for the daily factory report script (daily_report.py).

Every test builds its own minimal factory root (12_CHECKPOINTS/state.json, baseline.json,
one per-shard CSV) inside a temporary directory, so the suite never touches
the real %LOCALAPPDATA% factory.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import daily_report

NOW = datetime(2026, 12, 3, 15, 30)

STATE = {
    "documents": 500,
    "bytes": 1_234_567,
    "shards_done": 2,
    "shards_failed": 1,
    "target": 500,
    "seed": 2026,
    "shard_size": 250,
}

BASELINE = {
    "graded_at": "2026-12-03T10:00:00+00:00",
    "documents": 400,
    "pass": 380,
    "fail": 12,
    "warn": 4,
    "skip": 4,
    "accuracy": 0.95,
    "by_family": [
        {"family": "banks", "documents": 200, "pass": 200, "fail": 0, "warn": 0, "skip": 0, "accuracy": 1.0},
        {"family": "books", "documents": 200, "pass": 180, "fail": 12, "warn": 4, "skip": 4, "accuracy": 0.9},
    ],
    "failure_reasons": [
        {"reason": "gstin mismatch", "count": 7},
        {"reason": "hsn missing", "count": 5},
    ],
}


def make_factory(tmp: Path, *, with_state: bool = True, with_baseline: bool = True) -> Path:
    """A tiny fake factory root with the files the report reads."""
    tmp.mkdir(parents=True, exist_ok=True)
    if with_state:
        checkpoint = tmp / "12_CHECKPOINTS"
        checkpoint.mkdir(parents=True, exist_ok=True)
        (checkpoint / "state.json").write_text(json.dumps(STATE), encoding="utf-8")
    if with_baseline:
        regression = tmp / "08_REGRESSION"
        regression.mkdir(exist_ok=True)
        (regression / "baseline.json").write_text(json.dumps(BASELINE), encoding="utf-8")
        (regression / "shard-000000.csv").write_text(
            "path,file,family,expected_kind,result,detail\n", encoding="utf-8"
        )
    (tmp / "11_REPORTS").mkdir(exist_ok=True)
    return tmp


def run_main(tmp: Path, out_name: str = "report.md", **kwargs) -> tuple[int, Path]:
    out = tmp / out_name
    argv = [
        "--factory-root",
        str(tmp / "factory"),
        "--out",
        str(out),
        "--git-days",
        "1",
    ]
    code = daily_report.main(argv)
    return code, out


class DailyReportTests(unittest.TestCase):
    def test_report_file_is_created_with_the_headline_numbers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_factory(Path(tmp) / "factory")
            code, out = run_main(Path(tmp))
            self.assertEqual(code, 0)
            self.assertTrue(out.is_file())
            text = out.read_text(encoding="utf-8")
            self.assertIn("Documents generated: 500", text)
            self.assertIn("Shards done: 2", text)
            self.assertIn("Shard failures: 1", text)
            self.assertIn("1.2 MB", text)
            self.assertIn("Storage per document: 2.4 KB", text)
            self.assertIn("Documents successfully processed (graded): 400", text)
            self.assertIn("Pass: 380", text)
            self.assertIn("Fail: 12", text)
            self.assertIn("Overall accuracy: 95.00%", text)
            self.assertIn("gstin mismatch", text)
            self.assertIn("2026-12-03T10:00:00+00:00", text)
            self.assertIn("| banks | 200 | 200 | 0 | 0 | 0 | 100.00% |", text)

    def test_missing_state_exits_non_zero(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_factory(Path(tmp) / "factory", with_state=False)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "daily_report.py"),
                 "--factory-root", str(Path(tmp) / "factory"),
                 "--out", str(Path(tmp) / "never.md")],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                timeout=120,
            )
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("no factory state", proc.stderr)
            self.assertFalse((Path(tmp) / "never.md").exists())

    def test_missing_baseline_still_renders_with_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            make_factory(Path(tmp) / "factory", with_baseline=False)
            code, out = run_main(Path(tmp))
            self.assertEqual(code, 0)
            self.assertTrue(out.is_file())
            text = out.read_text(encoding="utf-8")
            self.assertIn("unknown", text)
            self.assertIn("Documents successfully processed (graded): unknown", text)
            self.assertNotIn("Overall accuracy:", text)
            self.assertIn("None recorded in the baseline.", text)

    def test_a_checkpoint_target_smaller_than_the_documents_is_stale(self) -> None:        # The first short run left target 2,000 behind; reports quoting it
        # described a 24-shard plan for a machine with 11,000+ shards on disk.
        with tempfile.TemporaryDirectory() as tmp:
            root = make_factory(Path(tmp) / "factory")
            state_path = root / "12_CHECKPOINTS" / "state.json"
            stale = dict(STATE, documents=2_500, target=2_000)
            state_path.write_text(json.dumps(stale), encoding="utf-8")

            code, out = run_main(Path(tmp))
            self.assertEqual(code, 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("Run target: 20,000,000", text)
            self.assertIn("predates this run", text)
            self.assertIn("predates the current run", text)
            self.assertIn("Planned grand total: 20,000,000 documents", text)

    def test_a_target_that_still_fits_the_documents_is_used_as_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_factory(Path(tmp) / "factory")
            state_path = root / "12_CHECKPOINTS" / "state.json"
            state_path.write_text(json.dumps(STATE), encoding="utf-8")  # 500/500

            code, out = run_main(Path(tmp))
            self.assertEqual(code, 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("Run target: 500", text)
            self.assertNotIn("predates this run", text)

    def test_storage_per_document_is_reported_or_admitted_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_factory(Path(tmp) / "factory")
            state_path = root / "12_CHECKPOINTS" / "state.json"
            state_path.write_text(
                json.dumps(dict(STATE, documents=0, bytes=0)), encoding="utf-8"
            )

            code, out = run_main(Path(tmp))
            self.assertEqual(code, 0)
            text = out.read_text(encoding="utf-8")
            self.assertIn("Storage per document: unknown", text)

    def test_generated_vs_processed_wording_is_present(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_factory(Path(tmp) / "factory")
            text = daily_report.build_report(root, git_days=1, now=NOW)
            lowered = text.lower()
            self.assertIn("documents generated", lowered)
            self.assertIn("successfully processed (graded)", lowered)
            self.assertIn("never be conflated", lowered)

    def test_plan_import_guard_works_outside_the_repo(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = make_factory(Path(tmp) / "factory")
            plain = daily_report.build_report(root, git_days=1, now=NOW)
            self.assertIn("Planned vs supported allocation", plain)
            # Drop every cached piece of the tools package, then poison the
            # top entry so any tools.* import raises ImportError.
            saved = {name: sys.modules.pop(name, None) for name in ("tools", "tools.docfactory", "tools.docfactory.plan")}
            sys.modules["tools"] = None
            try:
                guarded = daily_report.build_report(root, git_days=1, now=NOW)
            finally:
                sys.modules.pop("tools", None)
                for name, module in saved.items():
                    if module is not None:
                        sys.modules[name] = module
            self.assertIn("Planned vs supported allocation", guarded)
            self.assertIn("not available here", guarded)
            self.assertIn("Documents successfully processed (graded): 400", guarded)


if __name__ == "__main__":
    unittest.main()
