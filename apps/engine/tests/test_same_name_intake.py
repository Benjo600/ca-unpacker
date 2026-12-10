"""Same file name, different content: both documents survive intake.

Byte-identical copies are one document.  Two *different* files that only
share a name are two documents: both are stored (each under its own unique
storage key), neither is skipped as a duplicate, and each is parsed on its
own content.
"""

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


class SameNameDifferentContentTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._env = patch.dict(os.environ, {"LOCALAPPDATA": self._tmp.name})
        self._env.start()
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._env.stop()
        self._tmp.cleanup()

    def _period(self):
        from apps.engine.clients import create_client
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        client = create_client("Acme")
        return create_period(client["id"], "Jul 2026")

    def _two_statements(self) -> tuple[Path, Path]:
        """Two documents that share a name and must both survive intake."""
        inbox = Path(self._tmp.name)
        first_dir = inbox / "client-a"
        second_dir = inbox / "client-b"
        first_dir.mkdir()
        second_dir.mkdir()

        first = first_dir / "statement.pdf"
        second = second_dir / "statement.pdf"
        first.write_bytes(
            pdf_with_text(
                [
                    "HDFC Bank Statement",
                    "Account Number 50100123456789",
                    "IFSC HDFC0001234",
                    "Opening Balance 1,000.00",
                    "01/07/2026 UPI 100.00 1,100.00",
                    "02/07/2026 NEFT 200.00 1,300.00",
                    "Closing Balance 1,300.00",
                ]
            )
        )
        second.write_bytes(
            pdf_with_text(
                [
                    "HDFC Bank Statement",
                    "Account Number 50100987654321",
                    "IFSC HDFC0004321",
                    "Opening Balance 5,000.00",
                    "03/07/2026 Rent 12,000.00 17,000.00",
                    "04/07/2026 Salary 40,000.00 57,000.00",
                    "05/07/2026 Fuel 2,000.00 55,000.00",
                    "Closing Balance 55,000.00",
                ]
            )
        )
        return first, second

    def test_two_different_statements_with_one_name_are_both_stored(self) -> None:
        from apps.engine.dump import get_job, ingest_paths, list_period_files, start_job

        period = self._period()
        first, second = self._two_statements()

        job = start_job(period["id"])
        ingest_paths(job["id"], [str(first), str(second)])

        files = list_period_files(period["id"])
        statements = [row for row in files if row["original_name"] == "statement.pdf"]
        self.assertEqual(len(statements), 2, files)
        self.assertNotEqual(statements[0]["id"], statements[1]["id"])
        row_counts = sorted(row["parse_row_count"] or 0 for row in statements)
        # Each file is parsed on its own content: the two statement bodies
        # carry different transactions, so the counts differ.
        self.assertEqual(row_counts, [2, 3], row_counts)

        report = get_job(job["id"]) or {}
        self.assertEqual(report.get("skipped_duplicates") or [], [])

    def test_two_same_named_preview_sections_are_numbered_in_file_order(self) -> None:
        from apps.engine.dump import ingest_paths, list_period_files, start_job
        from apps.engine.pipeline import get_period_preview

        period = self._period()
        first, second = self._two_statements()
        unique = Path(self._tmp.name) / "HDFC_Statement_June.pdf"
        unique.write_bytes(
            pdf_with_text(
                [
                    "HDFC Bank Statement",
                    "Account Number 50100111000222",
                    "IFSC HDFC0009999",
                    "Opening Balance 900.00",
                    "06/07/2026 Fees 100.00 800.00",
                    "Closing Balance 800.00",
                ]
            )
        )

        job = start_job(period["id"])
        ingest_paths(job["id"], [str(first), str(second), str(unique)])

        groups = get_period_preview(period["id"], 5)["files"]
        # Both headings used to read "statement.pdf", so the CA saw two
        # identical sections and had to compare row counts to tell them apart.
        shared = [group for group in groups if group["filename"] == "statement.pdf"]
        self.assertEqual(len(shared), 2, groups)
        self.assertEqual(
            [group["display_name"] for group in shared],
            ["statement.pdf (1 of 2)", "statement.pdf (2 of 2)"],
        )
        # The number follows the file id, so it does not move between rebuilds.
        self.assertEqual(
            [group["file_id"] for group in shared],
            sorted(group["file_id"] for group in shared),
        )
        # A unique name keeps exactly the name the document was imported with,
        # and the raw name stays available to every existing reader.
        alone = next(group for group in groups if group["filename"].startswith("HDFC_Statement"))
        self.assertEqual(alone["display_name"], alone["filename"])
        stored_ids = {row["id"] for row in list_period_files(period["id"])}
        self.assertEqual({group["file_id"] for group in groups}, stored_ids)


if __name__ == "__main__":
    unittest.main()
