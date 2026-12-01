from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _output(key: str, name: str) -> dict:
    return {"key": key, "label": name, "path": str(Path("packs") / name), "rows": 4}


class OpenPackPathTests(unittest.TestCase):
    """'Open in Excel' must land on the workbook the CA works from."""

    def _pack(self, outputs: list[dict]) -> dict:
        return {"outputs": outputs, "path": "packs"}

    def _open(self, outputs: list[dict], key: str | None = None) -> str:
        from apps.engine import pipeline

        with patch.object(pipeline, "get_period_pack", return_value=self._pack(outputs)):
            return pipeline.open_pack_path(1, key)

    def test_the_master_grid_wins_when_it_exists(self) -> None:
        opened = self._open(
            [
                _output("bank", "Bank_Statement_Cleaned.xlsx"),
                _output("master", "Master_Reconciliation_Grid.xlsx"),
            ]
        )
        self.assertTrue(opened.endswith("Master_Reconciliation_Grid.xlsx"))

    def test_the_bank_sheet_is_the_fallback(self) -> None:
        opened = self._open(
            [
                _output("purchase", "Purchase_Register_Extracted.xlsx"),
                _output("bank", "Bank_Statement_Cleaned.xlsx"),
            ]
        )
        self.assertTrue(opened.endswith("Bank_Statement_Cleaned.xlsx"))

    def test_the_first_workbook_is_the_last_resort(self) -> None:
        opened = self._open(
            [
                _output("gstr_2b", "GSTR_2B_Formatted.xlsx"),
                _output("purchase", "Purchase_Register_Extracted.xlsx"),
            ]
        )
        self.assertTrue(opened.endswith("GSTR_2B_Formatted.xlsx"))

    def test_an_explicit_key_still_opens_that_workbook(self) -> None:
        opened = self._open(
            [
                _output("master", "Master_Reconciliation_Grid.xlsx"),
                _output("bank", "Bank_Statement_Cleaned.xlsx"),
            ],
            "bank",
        )
        self.assertTrue(opened.endswith("Bank_Statement_Cleaned.xlsx"))

    def test_an_unknown_key_is_refused(self) -> None:
        with self.assertRaises(ValueError):
            self._open([_output("bank", "Bank_Statement_Cleaned.xlsx")], "master")


if __name__ == "__main__":
    unittest.main()
