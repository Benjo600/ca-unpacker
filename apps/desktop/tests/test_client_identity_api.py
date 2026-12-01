from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ClientIdentityApiTests(unittest.TestCase):
    """The bridge the Clients screen calls to correct a name or GSTIN."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()
        from apps.engine.clients import create_client
        from apps.engine.firm import save_firm

        save_firm("Test firm")
        self.client = create_client("Acme Traders", "27AAPFU0939F1ZV")

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def test_a_valid_edit_returns_the_client_and_the_list(self) -> None:
        from apps.desktop.app import DesktopApi

        result = DesktopApi().update_client_identity(
            self.client["id"], "Acme Traders Pvt Ltd", "29AABCR9603R1ZM"
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["client"]["name"], "Acme Traders Pvt Ltd")
        self.assertEqual(result["client"]["gstin"], "29AABCR9603R1ZM")
        self.assertEqual([row["name"] for row in result["clients"]], ["Acme Traders Pvt Ltd"])

    def test_a_blank_name_returns_the_error_shape(self) -> None:
        from apps.desktop.app import DesktopApi

        result = DesktopApi().update_client_identity(self.client["id"], "  ")

        self.assertFalse(result["ok"])
        self.assertTrue(result["error"])

    def test_a_bad_gstin_returns_the_error_shape(self) -> None:
        from apps.desktop.app import DesktopApi

        result = DesktopApi().update_client_identity(
            self.client["id"], "Acme Traders", "27AAPFU0939F1ZZ"
        )

        self.assertFalse(result["ok"])
        self.assertIn("check digit", result["error"])


if __name__ == "__main__":
    unittest.main()
