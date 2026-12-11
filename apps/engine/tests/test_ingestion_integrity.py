from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from make_test_dump import pdf_with_text


class SniffFileKindTests(unittest.TestCase):
    def test_pdf_bytes_are_detected_even_when_renamed(self) -> None:
        from apps.engine.classifier import sniff_file_kind

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invoice.jpg"
            path.write_bytes(pdf_with_text(["Tax Invoice", "GSTIN 27AAPFU0939F1ZV"]))
            self.assertEqual(sniff_file_kind(path), "pdf")

    def test_image_bytes_are_detected(self) -> None:
        from apps.engine.classifier import sniff_file_kind

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.pdf"
            path.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 32)
            self.assertEqual(sniff_file_kind(path), "image")

    def test_text_content_is_detected(self) -> None:
        from apps.engine.classifier import sniff_file_kind

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.bin"
            path.write_bytes(b"Voucher Number,Amount\nPUR-88,125000.50")
            self.assertEqual(sniff_file_kind(path), "text")


class ExtensionMismatchTests(unittest.TestCase):
    """A .pdf name must not make a JPEG image be parsed as a PDF (Phase 2)."""

    def test_jpeg_renamed_to_pdf_classifies_as_image(self) -> None:
        from apps.engine.classifier import classify_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "statement.pdf"
            path.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 64)
            result = classify_path(path)
            self.assertEqual(result.kind, "unknown")
            self.assertIn("content is image", result.reason)
            self.assertIn(".pdf", result.reason)

    def test_zip_renamed_to_pdf_is_not_parsed_as_pdf(self) -> None:
        from apps.engine.classifier import classify_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tally.xml"
            path.write_bytes(b"PK\x03\x04" + b"\x00" * 64)
            result = classify_path(path)
            self.assertEqual(result.kind, "unknown")
            self.assertIn("zip archive content", result.reason)

    def test_pdf_renamed_to_jpg_still_classified_by_content(self) -> None:
        from apps.engine.classifier import classify_path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scan.jpg"
            path.write_bytes(
                pdf_with_text(
                    [
                        "HDFC Bank Statement",
                        "Account Number 50100123456789",
                        "IFSC HDFC0001234",
                        "Withdrawal 100.00",
                        "Deposit 200.00",
                        "Closing Balance 1,100.00",
                    ]
                )
            )
            result = classify_path(path)
            self.assertEqual(result.kind, "bank")
            self.assertIn("content is pdf", result.reason)


class CopyVerificationTests(unittest.TestCase):
    def test_copy_verified_computes_sha256_and_size(self) -> None:
        from apps.engine.dump import copy_verified

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.pdf"
            payload = pdf_with_text(["Opening Balance 1,000.00"])
            source.write_bytes(payload)
            dest = root / "dest.pdf"
            sha256, error = copy_verified(source, dest)
            self.assertIsNone(error)
            self.assertIsNotNone(sha256)
            assert sha256 is not None
            self.assertEqual(len(sha256), 64)
            self.assertEqual(dest.stat().st_size, len(payload))
            import hashlib

            self.assertEqual(hashlib.sha256(payload).hexdigest(), sha256)

    def test_copy_verified_rejects_source_changed_after_copy(self) -> None:
        from shutil import copy2
        from unittest.mock import patch
        from apps.engine.dump import copy_verified

        for change in ("grew", "same_size_replacement", "moved"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = root / "source.pdf"
                source.write_bytes(b"first version")
                dest = root / "dest.pdf"

                def copy_then_change(original, target):
                    copy2(original, target)
                    if change == "grew":
                        original.write_bytes(b"longer updated version")
                    elif change == "same_size_replacement":
                        replacement = root / "replacement.pdf"
                        replacement.write_bytes(b"other version")
                        self.assertEqual(replacement.stat().st_size, original.stat().st_size)
                        replacement.replace(original)
                    else:
                        original.rename(root / "moved.pdf")

                with patch("apps.engine.dump.shutil.copy2", side_effect=copy_then_change):
                    sha256, error = copy_verified(source, dest)

                self.assertIsNone(sha256)
                self.assertIn("moved" if change == "moved" else "changed", error or "")
                self.assertFalse(dest.exists())

    def test_copy_verified_removes_partial_output(self) -> None:
        from apps.engine.dump import copy_verified

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "dest.pdf"
            # A directory as source forces an OSError mid-copy.
            sha256, error = copy_verified(root, dest)
            self.assertIsNone(sha256)
            self.assertIsNotNone(error)
            self.assertFalse(dest.exists())


class DuplicateContentTests(unittest.TestCase):
    def _period(self):
        from apps.engine.clients import create_client
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        client = create_client("Acme")
        return create_period(client["id"], "Jul 2026")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._env = patch.dict(
            os.environ, {"LOCALAPPDATA": self._tmp.name}
        )
        self._env.start()
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._env.stop()
        self._tmp.cleanup()

    def test_identical_file_in_one_import_is_skipped_and_named(self) -> None:
        from apps.engine.dump import get_job, ingest_paths, list_period_files, start_job

        period = self._period()
        payload = pdf_with_text(
            [
                "HDFC Bank Statement",
                "Account Number 50100123456789",
                "IFSC HDFC0001234",
                "Opening Balance 1,000.00",
                "01/07/2026 UPI 100.00 1,100.00",
                "Closing Balance 1,100.00",
            ]
        )
        inbox = Path(self._tmp.name)
        first = inbox / "statement_a.pdf"
        second = inbox / "statement_b.pdf"
        first.write_bytes(payload)
        second.write_bytes(payload)

        job = start_job(period["id"])
        ingest_paths(job["id"], [str(first), str(second)])

        files = list_period_files(period["id"])
        by_name = {row["original_name"]: row for row in files}
        self.assertIn("statement_a.pdf", by_name)
        # Identical bytes in the same period are the same document: the second
        # copy is not stored, so it can never double the pack totals.
        self.assertNotIn("statement_b.pdf", by_name)
        self.assertEqual(by_name["statement_a.pdf"]["parse_row_count"], 1)

        report = get_job(job["id"]) or {}
        skipped = report.get("skipped_duplicates") or []
        self.assertEqual([item["name"] for item in skipped], ["statement_b.pdf"])
        self.assertEqual(skipped[0]["of"], "statement_a.pdf")
        self.assertEqual(report["intake_duplicate_count"], 1)

    def test_reimporting_the_same_folder_does_not_double_totals(self) -> None:
        from apps.engine.dump import get_job, ingest_paths, list_period_files, start_job

        period = self._period()
        inbox = Path(self._tmp.name)
        statement = inbox / "statement.pdf"
        statement.write_bytes(
            pdf_with_text(
                [
                    "HDFC Bank Statement",
                    "Account Number 50100123456789",
                    "IFSC HDFC0001234",
                    "Opening Balance 1,000.00",
                    "01/07/2026 UPI 100.00 1,100.00",
                    "Closing Balance 1,100.00",
                ]
            )
        )

        first_job = start_job(period["id"])
        ingest_paths(first_job["id"], [str(statement)])
        first_files = list_period_files(period["id"])
        self.assertEqual(len(first_files), 1)

        second_job = start_job(period["id"])
        ingest_paths(second_job["id"], [str(statement)])

        # Same bytes, same period: still one file, so the bank rows are not
        # counted twice in the workbook.
        files = list_period_files(period["id"])
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["parse_row_count"], 1)

        report = get_job(second_job["id"]) or {}
        skipped = report.get("skipped_duplicates") or []
        self.assertEqual([item["name"] for item in skipped], ["statement.pdf"])
        self.assertEqual(report.get("intake_accepted_count"), 0)

    def test_reopened_job_reports_all_duplicates_above_the_sample_limit(self) -> None:
        from apps.engine.db import reset_engine
        from apps.engine.dump import get_job, ingest_paths, list_period_files, start_job

        period_id = self._period()["id"]
        root = Path(self._tmp.name)
        original = root / "original.pdf"
        original.write_bytes(pdf_with_text([
            "HDFC Bank Statement",
            "Account Number 50100123456789",
            "IFSC HDFC0001234",
            "Opening Balance 1,000.00",
            "01/07/2026 UPI 100.00 1,100.00",
            "Closing Balance 1,100.00",
        ]))
        first_job = start_job(period_id)
        ingest_paths(first_job["id"], [str(original)])
        self.assertEqual(get_job(first_job["id"])["intake_duplicate_count"], 0)
        before = list_period_files(period_id)
        self.assertEqual(len(before), 1)

        folder = root / "re-drop"
        for i in range(55):
            subfolder = folder / str(i)
            subfolder.mkdir(parents=True)
            (subfolder / "same-name.pdf").write_bytes(original.read_bytes())

        job = start_job(period_id)
        with patch("apps.engine.auth.record_usage") as charge:
            ingest_paths(job["id"], [str(folder)])
            charge.assert_not_called()
        reset_engine()
        reopened = get_job(job["id"])
        self.assertIn(reopened["status"], {"done", "done_with_warnings"})
        self.assertEqual(reopened["intake_discovered_count"], 55)
        self.assertEqual(reopened["intake_duplicate_count"], 55)
        self.assertEqual(reopened["intake_accepted_count"], 0)
        self.assertEqual(len(reopened["skipped_duplicates"]), 50)
        self.assertEqual(
            {item["name"] for item in reopened["skipped_duplicates"]}, {"same-name.pdf"},
        )
        after = list_period_files(period_id)
        self.assertEqual([(row["id"], row["parse_row_count"]) for row in before],
                         [(row["id"], row["parse_row_count"]) for row in after])

    def test_a_readme_is_named_in_the_import_outcome_not_dropped(self) -> None:
        from apps.engine.dump import get_job, ingest_paths, list_period_files, start_job

        period = self._period()
        folder = Path(self._tmp.name) / "client-folder"
        folder.mkdir()
        (folder / "statement.pdf").write_bytes(
            pdf_with_text(
                [
                    "HDFC Bank Statement",
                    "Account Number 50100123456789",
                    "IFSC HDFC0001234",
                    "Opening Balance 1,000.00",
                    "01/07/2026 UPI 100.00 1,100.00",
                    "Closing Balance 1,100.00",
                ]
            )
        )
        (folder / "readme.txt").write_text("Notes for the CA\n", encoding="utf-8")

        first = start_job(period["id"])
        ingest_paths(first["id"], [str(folder)])
        # A second drop of the same folder is the case the CA saw: everything
        # else is "already in this period", and the readme used to disappear.
        second = start_job(period["id"])
        ingest_paths(second["id"], [str(folder)])

        files = list_period_files(period["id"])
        self.assertEqual([row["original_name"] for row in files], ["statement.pdf"])

        report = get_job(second["id"]) or {}
        # A readme is not a document, so it is never stored and never counted...
        self.assertEqual(report["intake_accepted_count"], 0)
        # ...but it is named with a reason, and it is not called a duplicate.
        self.assertEqual(
            [item["name"] for item in report["skipped_duplicates"]], ["statement.pdf"]
        )
        self.assertEqual(
            report["skipped_non_documents"],
            [{"name": "readme.txt", "reason": "this is a readme note, not an accounting document"}],
        )
        warnings = " ".join(report["warnings"])
        self.assertIn("readme.txt", warnings)
        self.assertIn("not an accounting document", warnings)
        self.assertIn("not imported", warnings)

    def test_preflight_names_the_files_it_will_not_import(self) -> None:
        from apps.engine.dump import preflight_paths

        folder = Path(self._tmp.name) / "mixed"
        folder.mkdir()
        (folder / "statement.pdf").write_bytes(pdf_with_text(["Opening Balance 1,000.00"]))
        (folder / "readme.md").write_text("# notes\n", encoding="utf-8")
        (folder / "Thumbs.db").write_bytes(b"cache")

        result = preflight_paths([str(folder)])

        self.assertEqual([path.name for path in result.paths], ["statement.pdf"])
        # Directory order is not guaranteed, so compare without relying on it.
        self.assertEqual(
            sorted(item["name"] for item in result.skipped), ["Thumbs.db", "readme.md"]
        )
        self.assertEqual(
            {item["name"]: item["reason"] for item in result.skipped}["readme.md"],
            "this is a readme note, not an accounting document",
        )
        # The banner counts stay true: nothing skipped is claimed as accepted.
        self.assertEqual(result.accepted_count, 1)

    def test_different_content_is_not_flagged(self) -> None:
        from apps.engine.dump import ingest_paths, list_period_files, start_job

        period = self._period()
        first = Path(self._tmp.name) / "one.pdf"
        second = Path(self._tmp.name) / "two.pdf"
        first.write_bytes(pdf_with_text(["HDFC Bank Statement", "Opening Balance 1,000.00"]))
        second.write_bytes(pdf_with_text(["Kotak Bank Statement", "Opening Balance 2,000.00"]))
        job = start_job(period["id"])
        ingest_paths(job["id"], [str(first), str(second)])
        files = {row["original_name"]: row for row in list_period_files(period["id"])}
        self.assertFalse(files["one.pdf"]["duplicate_content"])
        self.assertFalse(files["two.pdf"]["duplicate_content"])

    def test_identical_file_in_another_period_is_kept(self) -> None:
        """The same-month rule stops at the month.

        A folder dropped on July and then on August holds the same bytes twice,
        and each month must still show what it was given - the CA removes a
        stray July statement from August, the intake must not hide it.
        """
        from apps.engine.clients import create_client
        from apps.engine.dump import get_job, ingest_paths, list_period_files, start_job
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        client = create_client("Acme")
        july = create_period(client["id"], "Jul 2026")
        august = create_period(client["id"], "Aug 2026")
        statement = Path(self._tmp.name) / "statement.pdf"
        statement.write_bytes(
            pdf_with_text(
                [
                    "HDFC Bank Statement",
                    "Account Number 50100123456789",
                    "IFSC HDFC0001234",
                    "Opening Balance 1,000.00",
                    "01/07/2026 UPI 100.00 1,100.00",
                    "Closing Balance 1,100.00",
                ]
            )
        )

        for period_id in (july["id"], august["id"]):
            job = start_job(period_id)
            ingest_paths(job["id"], [str(statement)])

        for period_id in (july["id"], august["id"]):
            files = list_period_files(period_id)
            self.assertEqual([row["original_name"] for row in files], ["statement.pdf"])
            self.assertEqual(files[0]["parse_row_count"], 1)
            self.assertFalse(files[0]["duplicate_content"])

        # Nothing was skipped, so the copy is an accepted file in its own right.
        report = get_job(job["id"]) or {}
        self.assertEqual(report.get("skipped_duplicates") or [], [])
        self.assertEqual(report.get("intake_accepted_count"), 1)

    def test_identical_file_for_another_client_is_kept(self) -> None:
        """One client's document never hides another client's.

        Two clients of one firm can receive the very same file (a shared vendor
        letter, a bank's blank form); the second client's copy is that client's
        document and is stored and counted like any other.
        """
        from apps.engine.clients import create_client
        from apps.engine.dump import get_job, ingest_paths, list_period_files, start_job
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        periods = []
        for name in ("Acme", "Globex"):
            client = create_client(name)
            periods.append(create_period(client["id"], "Jul 2026"))
        statement = Path(self._tmp.name) / "letter.pdf"
        statement.write_bytes(
            pdf_with_text(["HDFC Bank Statement", "Opening Balance 1,000.00"])
        )

        for period in periods:
            job = start_job(period["id"])
            ingest_paths(job["id"], [str(statement)])

        for period in periods:
            files = list_period_files(period["id"])
            self.assertEqual([row["original_name"] for row in files], ["letter.pdf"])

        report = get_job(job["id"]) or {}
        self.assertEqual(report.get("skipped_duplicates") or [], [])
        self.assertEqual(report.get("intake_accepted_count"), 1)


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
