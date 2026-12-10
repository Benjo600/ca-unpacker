"""Recent processing only lists runs that actually processed something.

A re-dropped folder or a refused batch finishes with "Completed with warnings ·
0 files · 0 / 0 Processed". That row cannot be acted on, so it is left out of
the dashboard's recent activity - but a run that failed *after* storing files
stays, because those files are what the CA has to look at.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class RecentActivityTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.clients import create_client
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        self.client = create_client("Acme")
        self.period = create_period(self.client["id"], "Jul 2026")

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def _job(self, status: str, files: int = 0, name: str = "Bank.pdf") -> int:
        from apps.engine.db import Job, StoredFile, get_session

        session = get_session()
        try:
            job = Job(
                client_id=self.client["id"],
                period_id=self.period["id"],
                status=status,
            )
            session.add(job)
            session.commit()
            session.refresh(job)
            for index in range(files):
                session.add(
                    StoredFile(
                        job_id=job.id,
                        period_id=self.period["id"],
                        original_name=f"{index}_{name}",
                        size=10,
                        storage_key=f"{self.period['id']}/{index}_{name}",
                        detected_kind="bank",
                        parse_outcome="processed",
                        parse_row_count=1,
                    )
                )
            session.commit()
            return job.id
        finally:
            session.close()

    def _recent(self) -> list[dict]:
        from apps.engine.dashboard import get_dashboard

        return get_dashboard()["recent_activity"]

    def test_a_run_that_processed_no_files_is_not_recent_activity(self) -> None:
        empty = self._job("done_with_warnings")
        real = self._job("done", files=2)

        activity = self._recent()

        self.assertEqual([row["job_id"] for row in activity], [real])
        self.assertEqual(activity[0]["files"], 2)
        self.assertNotIn(empty, [row["job_id"] for row in activity])

    def test_a_failed_run_that_stored_files_is_kept(self) -> None:
        failed = self._job("failed", files=1)
        self._job("done")  # A newer run with no files must not hide the failure.

        activity = self._recent()

        self.assertEqual([row["job_id"] for row in activity], [failed])
        self.assertEqual(activity[0]["status"], "failed")
        self.assertEqual(activity[0]["files"], 1)

    def test_real_runs_further_back_still_fill_the_panel(self) -> None:
        older = self._job("done", files=1)
        for _ in range(3):
            self._job("done_with_warnings")

        activity = self._recent()

        self.assertEqual([row["job_id"] for row in activity], [older])


if __name__ == "__main__":
    unittest.main()
