"""Folder health over the desktop bridge: analyse a folder, remember the answers."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path


class DesktopFolderHealthApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def _invoice_folder(self) -> Path:
        from apps.engine.tests.test_office_documents import write_docx

        folder = Path(self._tmp.name) / "client folder"
        write_docx(
            folder / "invoice.docx",
            [
                "Tax Invoice",
                "Invoice No: INV-2026-0421",
                "Invoice Date: 02/07/2026",
                "Supplier GSTIN: 29AABCR9603R1ZM",
                "Place of Supply: Karnataka",
            ],
            [
                ["Description", "HS N", "Amount"],
                ["Consulting services", "998221", "2,500.00"],
            ],
        )
        return folder

    def test_analyse_folder_returns_a_report_with_a_summary(self) -> None:
        from apps.desktop.app import DesktopApi

        folder = self._invoice_folder()
        api = DesktopApi()
        api._grant_paths([str(folder)])

        result = api.analyse_folder(str(folder))

        self.assertTrue(result["ok"], result.get("error"))
        self.assertIn("summary", result["report"])
        self.assertGreaterEqual(result["report"]["summary"]["files"], 1)
        self.assertIn("# Folder health", result["text"])

    def test_missing_folder_is_reported_instead_of_raised(self) -> None:
        from apps.desktop.app import DesktopApi

        missing = Path(self._tmp.name) / "not here"
        api = DesktopApi()
        api._grant_paths([str(missing)])

        result = api.analyse_folder(str(missing))

        self.assertFalse(result["ok"])
        self.assertIn("folder", result["error"].lower())

    def test_answers_round_trip_and_keep_the_profile_extras(self) -> None:
        from apps.desktop.app import DesktopApi

        api = DesktopApi()
        created = api.create_client(
            "Sunrise Traders", "", {"notes": "Called on Monday."}
        )
        self.assertTrue(created["ok"], created.get("error"))
        client_id = created["client"]["id"]

        saved = api.save_folder_answers(
            client_id,
            {"scheme": "composition", "entity": "company", "cash": True},
            "micro_proprietor",
        )
        self.assertTrue(saved["ok"], saved.get("error"))

        loaded = api.get_folder_answers(client_id)
        self.assertTrue(loaded["ok"], loaded.get("error"))
        self.assertEqual(loaded["pack_key"], "micro_proprietor")
        self.assertEqual(loaded["answers"]["scheme"], "composition")
        self.assertEqual(loaded["answers"]["entity"], "company")
        self.assertIs(loaded["answers"]["cash"], True)

        desk = api.get_client_desk(client_id)
        self.assertEqual(desk["client"]["profile"]["notes"], "Called on Monday.")

    def test_unknown_client_is_reported(self) -> None:
        from apps.desktop.app import DesktopApi

        api = DesktopApi()

        self.assertFalse(api.get_folder_answers(99999)["ok"])
        self.assertFalse(api.save_folder_answers(99999, {"scheme": "regular"})["ok"])


if __name__ == "__main__":
    unittest.main()
