from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class RemoveDuplicateFilesApiTests(unittest.TestCase):
    """The bridge the Files pane calls to clear duplicate copies in one month."""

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

    def test_a_clean_month_reports_nothing_removed(self) -> None:
        from apps.desktop.app import DesktopApi

        result = DesktopApi().remove_duplicate_files(self.period["id"])

        self.assertTrue(result["ok"])
        self.assertEqual(result["removed"], 0)
        self.assertEqual(result["names"], [])

    def test_a_missing_month_returns_the_error_shape(self) -> None:
        from apps.desktop.app import DesktopApi

        result = DesktopApi().remove_duplicate_files(99999)

        self.assertFalse(result["ok"])
        self.assertEqual(result["removed"], 0)
        self.assertEqual(result["names"], [])
        self.assertTrue(result["error"])


if __name__ == "__main__":
    unittest.main()
