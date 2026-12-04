from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _FakeWindow:
    """Records the folder each dialog was opened at, like the OS dialog would."""

    def __init__(self) -> None:
        self.starts: list[str] = []

    def create_file_dialog(self, dialog_type, directory: str = "", **options):
        self.starts.append(directory)
        return []


class PickerStartFolderTests(unittest.TestCase):
    """The picker must not reopen wherever Windows last remembered."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.desktop import app as app_module

        self.app = app_module
        self._original_window = app_module._WINDOW
        self.window = _FakeWindow()
        app_module._WINDOW = self.window
        self.root = Path(self._tmp.name) / "work"
        self.root.mkdir()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        self.app._WINDOW = self._original_window
        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def _api(self):
        return self.app.DesktopApi()

    def test_the_output_root_is_the_first_choice(self) -> None:
        from apps.engine.settings import set_last_import_folder, set_output_root

        output = Path(self._tmp.name) / "packs"
        output.mkdir()
        set_output_root(str(output))
        set_last_import_folder(self.root)

        self.assertTrue(self._api().pick_folder()["ok"])
        self.assertTrue(self._api().pick_files()["ok"])

        self.assertEqual(
            [Path(start) for start in self.window.starts], [output, output]
        )

    def test_the_last_import_folder_is_used_when_no_output_root_exists(self) -> None:
        from apps.engine.settings import set_last_import_folder

        set_last_import_folder(self.root)

        self.assertTrue(self._api().pick_files()["ok"])

        self.assertEqual(Path(self.window.starts[0]), self.root)

    def test_the_users_home_is_the_last_resort(self) -> None:
        self.assertTrue(self._api().pick_folder()["ok"])

        self.assertEqual(Path(self.window.starts[0]), Path.home())

    def test_an_import_remembers_its_folder(self) -> None:
        from apps.engine.settings import get_last_import_folder

        first = self.root / "a.pdf"
        second = self.root / "b.pdf"
        first.write_bytes(b"one")
        second.write_bytes(b"two")

        self.app._remember_import_folder([str(first), str(second)])

        self.assertEqual(get_last_import_folder(), self.root)

    def test_the_paths_are_returned_unchanged(self) -> None:
        picked = str(self.root / "statement.pdf")

        def dialog(dialog_type, directory: str = "", **options):
            return [picked]

        self.window.create_file_dialog = dialog

        self.assertEqual(self._api().pick_files()["paths"], [picked])


if __name__ == "__main__":
    unittest.main()
