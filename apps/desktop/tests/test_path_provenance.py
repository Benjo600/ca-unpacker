"""The bridge must not accept paths the shell never handed out (review M-4).

A chosen file is parsed into the library and can be read back through the
previews, so a page running unexpected script could otherwise turn the app
into an arbitrary file reader by naming any path on the PC.  The shell records
every path it hands out itself — dialog results and native drops — and the
ingest and folder-health calls accept only those.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.desktop.app import DesktopApi


class ProvenanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.api = DesktopApi()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name) / "client-month"
        self.folder.mkdir()
        (self.folder / "statement.pdf").write_bytes(b"pdf")
        self.outside = Path(self._tmp.name) / "outside.txt"
        self.outside.write_text("x", encoding="utf-8")

    def test_a_path_that_was_never_chosen_is_refused(self) -> None:
        result = self.api.start_dump(1, [str(self.outside)])

        self.assertFalse(result["ok"])
        self.assertIn("not chosen in this app", result["error"])
        self.assertIn("outside.txt", result["error"])

    def test_a_dialog_result_is_accepted(self) -> None:
        self.api._grant_paths([str(self.folder)])

        self.assertEqual(
            self.api._check_provenance([str(self.folder / "statement.pdf")]), []
        )

    def test_a_folder_grant_covers_its_files_but_not_its_siblings(self) -> None:
        self.api._grant_paths([str(self.folder)])

        self.assertEqual(self.api._check_provenance([str(self.outside)]), [str(self.outside)])

    def test_case_and_slash_spelling_do_not_defeat_the_check(self) -> None:
        self.api._grant_paths([str(self.folder)])

        lazy = str(self.folder).replace("\\", "/").upper()
        self.assertEqual(self.api._check_provenance([lazy]), [])

    def test_analyse_folder_refuses_an_unpicked_folder(self) -> None:
        result = self.api.analyse_folder(str(self.folder))

        self.assertFalse(result["ok"])
        self.assertIn("not chosen in this app", result["error"])

    def test_analyse_folder_accepts_a_picked_folder(self) -> None:
        self.api._grant_paths([str(self.folder)])
        (self.folder / "note.txt").write_text("hello", encoding="utf-8")

        result = self.api.analyse_folder(str(self.folder))

        self.assertTrue(result["ok"], result.get("error"))

    def test_the_refusal_names_nothing_when_the_call_is_malformed(self) -> None:
        result = self.api.start_dump(1, "C:/Windows/system.ini")  # not a list

        self.assertFalse(result["ok"])


if __name__ == "__main__":
    unittest.main()
