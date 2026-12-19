"""Export notice: shown once for external plaintext packs, never blocks a pack."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from apps.engine import export_notice
from apps.engine.db import reset_engine
from apps.engine.library import get_library_path
from apps.engine.settings import load_settings


class ExportNoticeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        reset_engine()
        self.library = get_library_path()
        self.library.mkdir(parents=True, exist_ok=True)
        self.external = Path(self._tmp.name) / "exports"

    def tearDown(self) -> None:
        reset_engine()
        self._tmp.cleanup()

    def test_no_pending_notice_before_an_external_export(self) -> None:
        status = export_notice.status()
        self.assertFalse(status["pending"])
        self.assertFalse(status["acknowledged"])
        self.assertEqual(status["version"], export_notice.NOTICE_VERSION)
        self.assertIn("plain files", status["title"].lower())

    def test_an_export_inside_the_library_does_not_trigger_the_notice(self) -> None:
        result = export_notice.note_export_written(self.library / "packs" / "client" / "Jul")
        self.assertFalse(result["outside_library"])
        self.assertFalse(export_notice.status()["pending"])

    def test_first_external_export_sets_pending_and_ack_dismisses_it_for_good(self) -> None:
        result = export_notice.note_export_written(self.external / "Acme" / "Jul 2026")
        self.assertTrue(result["outside_library"])
        self.assertTrue(result["pending"])
        self.assertTrue(export_notice.status()["pending"])

        acknowledged = export_notice.acknowledge()
        self.assertTrue(acknowledged["acknowledged"])
        self.assertFalse(acknowledged["pending"])
        self.assertTrue(acknowledged["acknowledged_at"])

        again = export_notice.note_export_written(self.external / "Mehta" / "Jul 2026")
        self.assertFalse(again["pending"], "an acknowledged profile must not be warned again")
        self.assertTrue(export_notice.status()["acknowledged"])

    def test_pending_state_survives_a_restart_and_stores_no_client_details(self) -> None:
        export_notice.note_export_written(self.external / "Acme" / "Jul 2026")
        stored = load_settings()
        self.assertTrue(stored.get("export_notice_pending"))
        for value in stored.values():
            self.assertIsInstance(value, (bool, str, int, float, type(None), list, dict))
        raw = str(stored)
        self.assertNotIn("Acme", raw)
        self.assertNotIn("Jul 2026", raw)
        reset_engine()
        self.assertTrue(export_notice.status()["pending"])

    def test_notice_text_explains_plaintext_and_sharing_risk(self) -> None:
        status = export_notice.status()
        text = " ".join([status["summary"], *status["points"]]).lower()
        self.assertIn("not encrypted", text)
        self.assertIn("client name", text)
        self.assertIn("shared", text)
        self.assertIn("share", text)

    def test_extended_length_in_library_path_does_not_trigger_the_notice(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows extended-length paths only")
        inside = "\\\\?\\" + str(self.library / "packs" / "client" / "Jul")
        result = export_notice.note_export_written(inside)
        self.assertFalse(result["outside_library"])
        self.assertFalse(export_notice.status()["pending"])

    def test_extended_length_external_path_still_triggers_the_notice(self) -> None:
        if os.name != "nt":
            self.skipTest("Windows extended-length paths only")
        external = "\\\\?\\" + str(self.external / "Acme" / "Jul")
        result = export_notice.note_export_written(external)
        self.assertTrue(result["outside_library"])
        self.assertTrue(result["pending"])

    def test_extended_prefix_stripping_handles_unc(self) -> None:
        self.assertEqual(
            export_notice.strip_extended_prefix("\\\\?\\UNC\\server\\share\\dir"),
            "\\\\server\\share\\dir",
        )
        self.assertEqual(
            export_notice.strip_extended_prefix("\\\\?\\C:\\work"),
            "C:\\work",
        )

    def test_writing_a_pack_outside_the_library_sets_pending_without_changing_the_pack(self) -> None:
        from apps.engine.clients import create_client
        from apps.engine.dump import ingest_paths, start_job
        from apps.engine.periods import create_period
        from apps.engine.pipeline import parse_period
        from apps.engine.settings import set_output_root
        from apps.engine.tests.dump_paths import ACME, ensure_sample_dump

        ensure_sample_dump()
        set_output_root(str(self.external))
        client = create_client("Acme")
        period = create_period(client["id"], "Jul 2026")
        inbox = Path(self._tmp.name) / "inbox"
        inbox.mkdir()
        source = inbox / "Acme.pdf"
        source.write_bytes(ACME.read_bytes())
        job = start_job(period["id"])
        ingest_paths(job["id"], [str(source)])
        pack = parse_period(period["id"])
        self.assertTrue(pack and pack.get("outputs"))
        self.assertTrue(export_notice.status()["pending"],
                        "a pack written to the external output folder did not set the notice")
        self.assertTrue(all(Path(item["path"]).is_file() for item in pack["outputs"]))


if __name__ == "__main__":
    unittest.main()
