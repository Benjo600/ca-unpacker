from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.pipeline import _PACK_OUTPUT_NAMES


class OpenPackPathTests(unittest.TestCase):
    """'Open in Excel' must land on the workbook the CA works from."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name) / "packs"
        self.folder.mkdir(parents=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _output(self, key: str) -> dict:
        # The pack only opens files the app itself wrote into its own folder,
        # so the fixture has to be a real file with the recorded name.
        filename = _PACK_OUTPUT_NAMES[key]
        path = self.folder / filename
        path.write_bytes(b"xlsx")
        return {"key": key, "label": filename, "path": str(path), "rows": 4}

    def _open(self, keys: list[str], key: str | None = None) -> str:
        from apps.engine import pipeline

        pack = {"outputs": [self._output(name) for name in keys], "path": str(self.folder)}
        with (
            patch.object(pipeline, "get_period_pack", return_value=pack),
            patch.object(pipeline, "_period_output_folder", return_value=self.folder),
        ):
            return pipeline.open_pack_path(1, key)

    def test_the_master_grid_wins_when_it_exists(self) -> None:
        opened = self._open(["bank", "master"])
        self.assertTrue(opened.endswith("Master_Reconciliation_Grid.xlsx"))

    def test_the_bank_sheet_is_the_fallback(self) -> None:
        opened = self._open(["purchase", "bank"])
        self.assertTrue(opened.endswith("Bank_Statement_Cleaned.xlsx"))

    def test_the_first_workbook_is_the_last_resort(self) -> None:
        opened = self._open(["gstr_2b", "purchase"])
        self.assertTrue(opened.endswith(_PACK_OUTPUT_NAMES["gstr_2b"]))

    def test_an_explicit_key_still_opens_that_workbook(self) -> None:
        opened = self._open(["master", "bank"], "bank")
        self.assertTrue(opened.endswith("Bank_Statement_Cleaned.xlsx"))

    def test_an_unknown_key_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            self._open(["bank"], "master")


if __name__ == "__main__":
    unittest.main()
