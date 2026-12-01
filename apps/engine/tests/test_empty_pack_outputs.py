from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.tests.test_stage3_bank import write_hdfc


class EmptyWorkbookTests(unittest.TestCase):
    """A workbook with no data rows must not be written or offered as a deliverable."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

        from apps.engine.clients import create_client
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        # A profile is what asks the pack for the treatment and file-review
        # workbooks; without one they are never considered at all.
        self.client = create_client(
            "Dr Mehta",
            "",
            {
                "profession_key": "doctor",
                "entity_type": "proprietorship",
                "gst_registered": False,
            },
        )
        self.period = create_period(self.client["id"], "Jul 2026")
        self.inbox = Path(self._tmp.name) / "inbox"
        self.inbox.mkdir()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _ingest(self) -> dict:
        from apps.engine.dump import ingest_paths, start_job

        statement = write_hdfc(self.inbox)
        job = start_job(self.period["id"])
        return ingest_paths(job["id"], [str(statement)])

    def _empty_evaluation(self, real):
        """Run the real evaluation, then drop its findings to nothing."""

        def run(**kwargs):
            result = real(**kwargs)
            result["flags"] = []
            result["counts"] = dict(result.get("counts") or {}, total=0)
            return result

        return run

    def test_zero_row_workbooks_are_not_written_or_listed(self) -> None:
        from apps.engine import pipeline
        from apps.engine.pipeline import get_period_pack
        from apps.engine.treatment import evaluate_treatment

        with patch.object(
            pipeline, "evaluate_treatment", self._empty_evaluation(evaluate_treatment)
        ):
            self._ingest()
            pack = get_period_pack(self.period["id"])

        self.assertIsNotNone(pack)
        keys = {item["key"] for item in pack["outputs"]}
        self.assertNotIn("treatment", keys)
        folder = Path(pack["path"])
        self.assertFalse((folder / "Treatment_Review.xlsx").exists())
        # The gate's own report is still written: "nothing to report" is its answer.
        self.assertIn("preflight", keys)
        # The real data workbook is untouched by the rule.
        self.assertIn("bank", keys)
        self.assertGreater(pack["row_count"], 0)

    def test_a_workbook_with_rows_is_still_written(self) -> None:
        """The rule only drops empty workbooks, not the month's real findings."""
        from apps.engine.pipeline import get_period_pack

        self._ingest()
        pack = get_period_pack(self.period["id"])

        outputs = {item["key"]: item for item in pack["outputs"]}
        self.assertIn("treatment", outputs)
        self.assertGreater(outputs["treatment"]["rows"], 0)
        self.assertTrue(Path(outputs["treatment"]["path"]).is_file())

    def test_a_previous_zero_row_workbook_is_cleared_from_the_folder(self) -> None:
        """The re-run overwrites the folder, so last run's empty sheet must go."""
        from openpyxl import Workbook

        from apps.engine import pipeline
        from apps.engine.pipeline import get_period_pack
        from apps.engine.treatment import evaluate_treatment

        folder = pipeline.period_output_dir("Dr Mehta", "Jul 2026")
        stale = folder / "Treatment_Review.xlsx"
        stale.parent.mkdir(parents=True, exist_ok=True)
        book = Workbook()
        book.save(stale)
        self.assertTrue(stale.exists())

        with patch.object(
            pipeline, "evaluate_treatment", self._empty_evaluation(evaluate_treatment)
        ):
            self._ingest()

        pack = get_period_pack(self.period["id"])
        self.assertIsNotNone(pack)
        self.assertFalse(stale.exists(), "an empty Treatment_Review was left in the pack folder")


if __name__ == "__main__":
    unittest.main()
