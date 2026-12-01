from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.tests.test_stage3_bank import write_hdfc


class RemoveDuplicateFilesTests(unittest.TestCase):
    """A period imported before duplicate detection shipped can hold a document twice."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

        from apps.engine.clients import create_client
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        self.client = create_client("Acme")
        self.period = create_period(self.client["id"], "Jul 2026")
        self.inbox = Path(self._tmp.name) / "inbox"
        self.inbox.mkdir()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _ingest(self, *paths: Path) -> dict:
        from apps.engine.dump import ingest_paths, start_job

        job = start_job(self.period["id"])
        return ingest_paths(job["id"], [str(path) for path in paths])

    def _add_second_copy(self, name: str) -> int:
        """Store the same bytes again, the way the old importer allowed.

        The copy is a real ``StoredFile`` row pointing at the same stored blob
        and carrying the same ``content_sha256``, so the parser reads the
        document twice exactly as the reported period did.
        """
        from apps.engine.db import StoredFile, get_session

        session = get_session()
        try:
            original = (
                session.query(StoredFile)
                .filter(StoredFile.period_id == self.period["id"])
                .order_by(StoredFile.id.asc())
                .first()
            )
            copy = StoredFile(
                job_id=original.job_id,
                period_id=original.period_id,
                original_name=name,
                mime=original.mime,
                size=original.size,
                storage_key=original.storage_key,
                detected_kind=original.detected_kind,
                confidence=original.confidence,
                classify_reason=original.classify_reason,
                content_sha256=original.content_sha256,
            )
            session.add(copy)
            session.commit()
            session.refresh(copy)
            return int(copy.id)
        finally:
            session.close()

    def test_duplicate_copies_are_removed_and_the_pack_rebuilt(self) -> None:
        from apps.engine.dump import list_period_files
        from apps.engine.pipeline import get_period_pack
        from apps.engine.removal import remove_duplicate_files

        self._ingest(write_hdfc(self.inbox))
        kept_id = list_period_files(self.period["id"])[0]["id"]
        copy_id = self._add_second_copy("HDFC_Statement_Jul2026 (2).pdf")

        result = remove_duplicate_files(self.period["id"])

        self.assertTrue(result["ok"])
        self.assertEqual(result["removed"], 1)
        self.assertEqual(result["names"], ["HDFC_Statement_Jul2026 (2).pdf"])

        remaining = list_period_files(self.period["id"])
        self.assertEqual([item["id"] for item in remaining], [kept_id])
        self.assertNotIn(copy_id, {item["id"] for item in remaining})

        pack = get_period_pack(self.period["id"])
        self.assertIsNotNone(pack)
        self.assertEqual(
            [item["filename"] for item in pack["files"]],
            ["HDFC_Statement_Jul2026.pdf"],
        )

    def test_a_period_without_duplicates_is_left_alone(self) -> None:
        from apps.engine.dump import list_period_files
        from apps.engine.removal import remove_duplicate_files

        self._ingest(write_hdfc(self.inbox))
        before = list_period_files(self.period["id"])

        result = remove_duplicate_files(self.period["id"])

        self.assertTrue(result["ok"])
        self.assertEqual(result["removed"], 0)
        self.assertEqual(result["names"], [])
        self.assertEqual(
            [item["id"] for item in before],
            [item["id"] for item in list_period_files(self.period["id"])],
        )


    def test_a_missing_period_is_reported_plainly(self) -> None:
        from apps.engine.removal import FileRemovalError, remove_duplicate_files

        with self.assertRaises(FileRemovalError):
            remove_duplicate_files(99999)


if __name__ == "__main__":
    unittest.main()
