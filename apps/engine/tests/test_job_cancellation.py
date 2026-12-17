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

from make_test_dump import pdf_with_text


def _bank_pdf(target: Path) -> None:
    target.write_bytes(
        pdf_with_text(
            [
                "HDFC Bank Statement",
                "Account Number 50100123456789",
                "IFSC HDFC0001234",
                "Opening Balance 1,000.00",
                "01/07/2026 UPI payment 100.00 1,100.00",
                "Closing Balance 1,100.00",
            ]
        )
    )


class CancelFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._env = patch.dict(os.environ, {"LOCALAPPDATA": self._tmp.name})
        self._env.start()
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.firm import save_firm
        from apps.engine.clients import create_client
        from apps.engine.periods import create_period

        save_firm("Test firm")
        client = create_client("Acme")
        self.period = create_period(client["id"], "Jul 2026")

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._env.stop()
        self._tmp.cleanup()

    def _mark_cancel_requested(self, job_id: int) -> None:
        from apps.engine.db import Job, get_session

        session = get_session()
        try:
            job = session.get(Job, job_id)
            job.status = "cancel_requested"
            session.commit()
        finally:
            session.close()

    def test_cancel_job_requests_and_finishes(self) -> None:
        from apps.engine.dump import cancel_job, finish_cancelled_job, job_cancel_requested, start_job

        job = start_job(self.period["id"])
        result = cancel_job(job["id"])
        self.assertTrue(result["cancelled"])
        self.assertEqual(result["status"], "cancel_requested")
        self.assertTrue(job_cancel_requested(job["id"]))

        finish_cancelled_job(job["id"])
        self.assertFalse(job_cancel_requested(job["id"]))

        # Cancelling a finished job is a no-op, not an error.
        again = cancel_job(job["id"])
        self.assertFalse(again["cancelled"])
        self.assertEqual(again["status"], "cancelled")

    def test_cancel_job_unknown_job_raises(self) -> None:
        from apps.engine.dump import cancel_job

        with self.assertRaises(ValueError):
            cancel_job(999999)

    def test_ingest_honours_cancel_request_and_keeps_processed_files(self) -> None:
        from apps.engine.dump import (
            JobCancelled,
            ingest_paths,
            list_period_files,
            start_job,
        )

        inbox = Path(self._tmp.name)
        first = inbox / "one.pdf"
        second = inbox / "two.pdf"
        _bank_pdf(first)
        _bank_pdf(second)

        job = start_job(self.period["id"])
        self._mark_cancel_requested(job["id"])

        with self.assertRaises(JobCancelled):
            ingest_paths(job["id"], [str(first), str(second)])

        from apps.engine.dump import get_job

        payload = get_job(job["id"])
        self.assertEqual(payload["status"], "cancelled")
        self.assertIn("cancelled", (payload["error_message"] or "").lower())
        # Nothing was copied or parsed after the cancel request.
        files = list_period_files(self.period["id"])
        self.assertEqual(len(files), 0)

    def test_resume_from_retained_copy_rebuilds_and_blocks_old_reports(self) -> None:
        from apps.engine.db import StoredFile, get_session
        from apps.engine.dump import ingest_paths, list_period_files, reparse_period, start_job
        from apps.engine.pipeline import get_period_pack, open_pack_folder, open_pack_path
        from apps.engine.reports import list_reports

        pid = self.period["id"]
        inbox = Path(self._tmp.name)
        first = inbox / "one.pdf"
        second = inbox / "two.csv"
        _bank_pdf(first)
        second.write_text("Date,Description,Debit,Credit,Balance\n2026-07-10,Deposit,,500.00,1500.00\n", encoding="utf-8")
        ingest_paths(start_job(pid)["id"], [str(first), str(second)])
        self.assertTrue(get_period_pack(pid)["exists"])
        second.unlink()  # Resume can only use the already retained copy.
        session = get_session()
        try:
            pending = session.query(StoredFile).filter_by(period_id=pid, original_name="two.csv").one()
            pending.detected_kind = "unknown"
            pending.classify_reason = ""
            pending.parse_outcome = "unclassified"
            pending.parse_reason_code = None
            pending.processed_at = None
            session.commit()
        finally:
            session.close()

        self.assertTrue(get_period_pack(pid)["retained_unread"])
        self.assertFalse(list_reports()["packs"][0]["outputs"])
        self.assertTrue(list_reports()["packs"][0]["retained_unread"])
        for action in (open_pack_path, open_pack_folder):
            with self.assertRaisesRegex(ValueError, "Rebuild"):
                action(pid)

        # The disposable fixture can use a local test wrapper on Linux.
        # Windows continues to exercise its real DPAPI-backed keyring.
        from contextlib import ExitStack
        from apps.engine import crypto
        with ExitStack() as stack:
            if sys.platform != "win32":
                stack.enter_context(patch.object(crypto, "_seal", side_effect=lambda value: value))
                stack.enter_context(patch.object(crypto, "_open", side_effect=lambda value: value))
            reparse_period(pid)
        files = {row["original_name"]: row for row in list_period_files(pid)}
        self.assertEqual(len(files), 2)
        self.assertEqual(files["two.csv"]["parse_outcome"], "processed")
        self.assertEqual(files["two.csv"]["parse_row_count"], 1)
        self.assertTrue(get_period_pack(pid)["exists"])
        self.assertFalse(list_reports()["packs"][0]["retained_unread"])

    def test_parse_period_honours_cancel_request(self) -> None:
        from apps.engine.dump import JobCancelled, start_job
        from apps.engine.pipeline import parse_period

        job = start_job(self.period["id"])
        self._mark_cancel_requested(job["id"])

        with self.assertRaises(JobCancelled):
            parse_period(self.period["id"], job["id"])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
