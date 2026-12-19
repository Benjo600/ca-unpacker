"""The bridge must not accept paths the shell never handed out (review M-4).

A chosen file is parsed into the library and can be read back through the
previews, so a page running unexpected script could otherwise turn the app
into an arbitrary file reader by naming any path on the PC.  The shell records
every path it hands out itself — dialog results and native drops — and the
ingest and folder-health calls accept only those.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.desktop.app import DesktopApi


def _make_junction(link: Path, target: Path) -> bool:
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        text=True,
        check=False,
    )
    return result.returncode == 0 and os.path.lexists(link)


def _remove_junction(link: Path) -> None:
    try:
        os.rmdir(link)
    except OSError:
        try:
            subprocess.run(
                ["cmd", "/c", "rmdir", str(link)],
                capture_output=True,
                check=False,
            )
        except OSError:
            pass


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

    def _junction_fixture(self) -> Path:
        outside_dir = Path(self._tmp.name) / "outside-secret"
        outside_dir.mkdir()
        (outside_dir / "secret_invoice.docx").write_bytes(b"secret")
        junction = self.folder / "linked_out"
        if not _make_junction(junction, outside_dir):
            self.skipTest("Windows junction creation is unavailable here")
        self.addCleanup(_remove_junction, junction)
        return junction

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

    def test_normal_granted_subfolder_and_file_still_work(self) -> None:
        sub = self.folder / "sub"
        sub.mkdir()
        nested = sub / "nested.pdf"
        nested.write_bytes(b"pdf")
        self.api._grant_paths([str(self.folder)])

        self.assertEqual(self.api._check_provenance([str(sub), str(nested)]), [])
        result = self.api.analyse_folder(str(sub))
        self.assertTrue(result["ok"], result.get("error"))

    def test_junction_root_inside_grant_is_refused_by_analyse_folder(self) -> None:
        junction = self._junction_fixture()
        self.api._grant_paths([str(self.folder)])

        # The parent folder is granted, but the junction root really points
        # outside it, so it must not be read.
        result = self.api.analyse_folder(str(junction))

        self.assertFalse(result["ok"])
        self.assertIn("not chosen in this app", result["error"])
        self.assertEqual(
            self.api._check_provenance([str(junction / "secret_invoice.docx")]),
            [str(junction / "secret_invoice.docx")],
        )
        self.assertEqual(
            self.api._check_provenance([str(junction) + r"\..\linked_out\secret_invoice.docx"]),
            [str(junction) + r"\..\linked_out\secret_invoice.docx"],
        )

    def test_junction_file_inside_grant_is_refused_by_start_dump(self) -> None:
        junction = self._junction_fixture()
        self.api._grant_paths([str(self.folder)])

        for target in (junction, junction / "secret_invoice.docx"):
            result = self.api.start_dump(1, [str(target)])
            self.assertFalse(result["ok"])
            self.assertIn("not chosen in this app", result["error"])

    def test_broken_junction_is_refused(self) -> None:
        target = Path(self._tmp.name) / "vanishing-target"
        target.mkdir()
        junction = self.folder / "broken_link"
        if not _make_junction(junction, target):
            self.skipTest("Windows junction creation is unavailable here")
        self.addCleanup(_remove_junction, junction)
        target.rmdir()
        self.api._grant_paths([str(self.folder)])

        self.assertEqual(self.api._check_provenance([str(junction)]), [str(junction)])
        result = self.api.analyse_folder(str(junction))
        self.assertFalse(result["ok"])

    def test_symlink_file_inside_grant_pointing_outside_is_refused(self) -> None:
        link = self.folder / "shortcut.txt"
        try:
            os.symlink(self.outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("Creating file symlinks is unavailable here")
        self.api._grant_paths([str(self.folder)])

        self.assertEqual(self.api._check_provenance([str(link)]), [str(link)])

    def test_granted_paths_are_stored_resolved(self) -> None:
        self.api._grant_paths([str(self.folder)])
        expected = os.path.normcase(os.path.realpath(str(self.folder)))
        self.assertEqual(self.api._granted_paths, [expected])


if __name__ == "__main__":
    unittest.main()
