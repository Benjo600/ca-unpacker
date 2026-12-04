from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class ClientIdentityEditTests(unittest.TestCase):
    """A typo in the legal name or GSTIN must be correctable without deleting."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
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

    def test_name_and_gstin_are_corrected_in_place(self) -> None:
        from apps.engine.clients import get_client, list_clients, update_client_identity

        updated = update_client_identity(
            self.client["id"], "  Acme Traders Pvt Ltd  ", "29aabcr9603r1zm"
        )

        self.assertEqual(updated["name"], "Acme Traders Pvt Ltd")
        self.assertEqual(updated["gstin"], "29AABCR9603R1ZM")
        self.assertEqual(updated["id"], self.client["id"])
        self.assertEqual(get_client(self.client["id"])["name"], "Acme Traders Pvt Ltd")
        self.assertEqual([row["name"] for row in list_clients()], ["Acme Traders Pvt Ltd"])

    def test_clearing_the_gstin_is_allowed(self) -> None:
        from apps.engine.clients import update_client_identity

        updated = update_client_identity(self.client["id"], "Acme Traders", "")

        self.assertIsNone(updated["gstin"])

    def test_blank_name_is_refused(self) -> None:
        from apps.engine.clients import get_client, update_client_identity

        with self.assertRaises(ValueError) as caught:
            update_client_identity(self.client["id"], "   ", "27AAPFU0939F1ZV")
        self.assertIn("name", str(caught.exception).lower())
        self.assertEqual(get_client(self.client["id"])["name"], "Acme Traders")

    def test_bad_gstin_is_refused(self) -> None:
        from apps.engine.clients import get_client, update_client_identity

        with self.assertRaises(ValueError):
            update_client_identity(self.client["id"], "Acme Traders", "27ABC")

        # Right shape, wrong check digit: only the checksum catches this typo.
        with self.assertRaises(ValueError) as caught:
            update_client_identity(self.client["id"], "Acme Traders", "27AAPFU0939F1ZZ")
        self.assertIn("check digit", str(caught.exception))

        self.assertEqual(get_client(self.client["id"])["gstin"], "27AAPFU0939F1ZV")

    def test_renaming_onto_an_existing_client_is_refused(self) -> None:
        from apps.engine.clients import create_client, update_client_identity

        create_client("Bharat Steel")

        with self.assertRaises(ValueError):
            update_client_identity(self.client["id"], "Bharat Steel")

    def test_unknown_client_is_reported(self) -> None:
        from apps.engine.clients import update_client_identity

        with self.assertRaises(ValueError):
            update_client_identity(99999, "Acme Traders")


if __name__ == "__main__":
    unittest.main()
