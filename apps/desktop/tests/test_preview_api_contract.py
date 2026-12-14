from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import unittest
import uuid
from pathlib import Path


class DesktopPreviewApiContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._original_localappdata = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name

        from apps.engine.db import reset_engine
        from apps.engine.pdf_passwords import clear_all_passwords

        reset_engine()
        clear_all_passwords()

        from apps.engine.clients import create_client
        from apps.engine.dump import start_job
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Preview contract firm")
        self.period = create_period(create_client("Acme")["id"], "Jul 2026")
        self.job = start_job(self.period["id"])
        self.inbox = Path(self._tmp.name) / "inbox"
        self.inbox.mkdir()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine
        from apps.engine.pdf_passwords import clear_all_passwords

        clear_all_passwords()
        reset_engine()
        self._tmp.cleanup()
        if self._original_localappdata is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original_localappdata

    def _store(self, source: Path) -> int:
        from apps.engine.db import StoredFile, get_session
        from apps.engine.library import files_root

        key = f"{self.period['id']}/{self.job['id']}/{uuid.uuid4().hex[:8]}_{source.name}"
        dest = files_root() / key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        session = get_session()
        try:
            row = StoredFile(
                job_id=self.job["id"],
                period_id=self.period["id"],
                original_name=source.name,
                size=source.stat().st_size,
                storage_key=key,
                content_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                detected_kind="bank",
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return row.id
        finally:
            session.close()

    def test_preview_api_returns_a_page_url(self) -> None:
        from apps.desktop.app import DesktopApi
        from make_test_dump import pdf_with_text

        source = self.inbox / "HDFC_Statement.pdf"
        source.write_bytes(pdf_with_text(["HDFC Bank Account Statement", "Closing Balance 147500.00"]))
        file_id = self._store(source)

        result = DesktopApi().get_file_preview(file_id)

        self.assertTrue(result["ok"], result)
        self.assertEqual(result["preview_type"], "pdf")
        self.assertEqual(result["page_count"], 1)
        self.assertTrue(result["image"]["data_url"].startswith("data:image/"))

    def test_preview_api_accepts_empty_optional_arguments(self) -> None:
        from apps.desktop.app import DesktopApi
        from make_test_dump import pdf_with_text

        source = self.inbox / "GSTR.json"
        source.write_text('{"gstin":"27AAPFU0939F1ZV"}', encoding="utf-8")
        file_id = self._store(source)

        result = DesktopApi().get_file_preview(file_id, 1, "", "", True)

        self.assertTrue(result["ok"], result)
        self.assertEqual(result["preview_type"], "text")

    def test_evidence_preview_keeps_same_name_sources_distinct_and_checks_catalog_identity(self) -> None:
        from apps.desktop.app import DesktopApi
        from apps.engine.db import StoredFile, get_session
        from apps.engine.library import resolve_storage_key
        from apps.engine.periods import create_period

        api = DesktopApi()
        files = []
        for name, copy_text in (("first", "original alpha"), ("second", "original beta")):
            parent = self.inbox / name
            parent.mkdir()
            source = parent / "Same name.txt"
            source.write_text(copy_text, encoding="utf-8")
            files.append((self._store(source), hashlib.sha256(source.read_bytes()).hexdigest(), copy_text))
        first, second = files
        self.assertFalse(api.get_evidence_source_preview(self.period["id"], first[0], first[1])["ok"])
        self.assertTrue(api.get_period_desk(self.period["id"])["ok"])
        for file_id, digest, expected in files:
            result = api.get_evidence_source_preview(self.period["id"], file_id, digest)
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["file_id"], file_id)
            self.assertEqual(result["name"], "Same name.txt")
            self.assertEqual(result["text"], expected)
            self.assertFalse(result["can_open_external"])
        second_period = create_period(self.period["client_id"], "Aug 2026")
        self.assertTrue(api.get_period_desk(second_period["id"])["ok"])
        for period_id in (self.period["id"], second_period["id"]):
            result = api.get_evidence_source_preview(period_id, first[0], first[1])
            self.assertEqual(result["reason"], "missing")
            self.assertNotIn("text", result)
        self.assertTrue(api.get_period_desk(self.period["id"])["ok"])
        for period_id, file_id, digest in (
            (self.period["id"], first[0], second[1]),
            (self.period["id"], 424242, first[1]),
            (self.period["id"], first[0], ""),
        ):
            result = api.get_evidence_source_preview(period_id, file_id, digest)
            self.assertFalse(result["ok"], result)
            self.assertNotIn("text", result)
        with get_session() as session:
            stored_path = resolve_storage_key(session.get(StoredFile, first[0]).storage_key)
        stored_path.unlink()
        result = api.get_evidence_source_preview(self.period["id"], first[0], first[1])
        self.assertEqual(result["reason"], "missing")
        self.assertNotIn("text", result)

    def test_evidence_preview_rejects_a_damaged_retained_copy(self) -> None:
        from apps.desktop.app import DesktopApi
        from apps.engine.db import StoredFile, get_session
        from apps.engine.library import resolve_storage_key

        original = self.inbox / "source.txt"
        original.write_bytes(b"fixture source")
        file_id = self._store(original)
        digest = hashlib.sha256(original.read_bytes()).hexdigest()
        api = DesktopApi()
        self.assertTrue(api.get_period_desk(self.period["id"])["ok"])
        self.assertTrue(api.get_evidence_source_preview(self.period["id"], file_id, digest)["ok"])

        with get_session() as session:
            retained = resolve_storage_key(session.get(StoredFile, file_id).storage_key)
        retained.write_bytes(b"fixture s0urce")  # Same size, different bytes.
        result = api.get_evidence_source_preview(self.period["id"], file_id, digest)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["reason"], "source_changed")
        self.assertNotIn("text", result)

        retained.write_bytes(b"fixture source")
        self.assertTrue(api.get_evidence_source_preview(self.period["id"], file_id, digest)["ok"])

    def test_preview_api_reports_unknown_file(self) -> None:
        from apps.desktop.app import DesktopApi

        result = DesktopApi().get_file_preview(424242)
        self.assertFalse(result["ok"])
        self.assertEqual(result["reason"], "missing")

    def test_open_source_file_does_not_launch_a_missing_file(self) -> None:
        from apps.desktop.app import DesktopApi

        result = DesktopApi().open_source_file(424242)
        self.assertFalse(result["ok"])
        self.assertIn("missing", result["error"].lower())


def test_external_source_open_only_dispatches_recognized_document_types(tmp_path, monkeypatch):
    from apps.desktop import app

    opened = []
    monkeypatch.setattr(app, "_open_path", opened.append)
    api = app.DesktopApi()
    for file_name, contents, allowed in [
        ("document.url", b"test", False),
        ("renamed.pdf", b"not a PDF", False),
        ("document.pdf", b"%PDF-1.4", True),
    ]:
        source = tmp_path / file_name
        source.write_bytes(contents)
        monkeypatch.setattr(app, "source_file_path", lambda _id: source)
        assert api.open_source_file(1)["ok"] is allowed
    assert opened == [str(tmp_path / "document.pdf")]
