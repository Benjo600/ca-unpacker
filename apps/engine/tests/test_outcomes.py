from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from apps.engine.tests.fixtures_stage4 import make_password_pdf
from apps.engine.tests.test_stage3_bank import write_hdfc


class OutcomeContractTests(unittest.TestCase):
    def test_rows_are_processed_and_record_parser_identity(self) -> None:
        from apps.engine.outcomes import FileOutcome, evaluate_file_outcome

        result = evaluate_file_outcome(
            kind="bank",
            rows=[{"date": "2026-07-01", "flags": ["balance_mismatch"]}],
            parser_metadata={},
        )

        self.assertEqual(result.outcome, FileOutcome.PROCESSED)
        self.assertEqual(result.reason_code, "rows_extracted")
        self.assertEqual(result.row_count, 1)
        self.assertEqual(result.warnings, ("balance_mismatch",))
        self.assertEqual(result.parser_id, "bank_pdf")
        self.assertTrue(result.parser_version)

    def test_vendor_statement_rows_are_processed_not_unclassified(self) -> None:
        """Regression: a parsed vendor statement used to end as "unclassified"."""
        from apps.engine.outcomes import FileOutcome, evaluate_file_outcome

        result = evaluate_file_outcome(
            kind="vendor_statement",
            rows=[{"invoice_number": "VINV/1", "debit": 100.0, "credit": 0.0}],
            parser_metadata={},
        )

        self.assertEqual(result.outcome, FileOutcome.PROCESSED)
        self.assertEqual(result.reason_code, "rows_extracted")
        self.assertEqual(result.row_count, 1)
        self.assertEqual(result.parser_id, "vendor_statement")

    def test_credit_note_is_set_aside_with_a_clear_reason(self) -> None:
        from apps.engine.outcomes import FileOutcome, evaluate_file_outcome

        result = evaluate_file_outcome(
            kind="invoice",
            rows=[],
            parser_metadata={"ignored_document_type": "credit_note"},
        )

        self.assertEqual(result.outcome, FileOutcome.NEEDS_REVIEW)
        self.assertEqual(result.reason_code, "credit_note_ignored")
        self.assertIn("set aside", result.reason_message)
        self.assertEqual(result.parser_id, "invoice")

    def test_only_positive_valid_empty_evidence_is_processed(self) -> None:
        from apps.engine.outcomes import FileOutcome, evaluate_file_outcome

        unsupported_empty = evaluate_file_outcome(
            kind="tally", rows=[], parser_metadata={}
        )
        valid_empty = evaluate_file_outcome(
            kind="tally", rows=[], parser_metadata={"valid_empty": True}
        )

        self.assertEqual(unsupported_empty.outcome, FileOutcome.NEEDS_REVIEW)
        self.assertEqual(unsupported_empty.reason_code, "no_rows")
        self.assertEqual(valid_empty.outcome, FileOutcome.PROCESSED)
        self.assertEqual(valid_empty.reason_code, "valid_empty")
        self.assertEqual(valid_empty.row_count, 0)

    def test_password_and_unknown_are_distinct_terminal_outcomes(self) -> None:
        from apps.engine.outcomes import FileOutcome, evaluate_file_outcome

        password = evaluate_file_outcome(
            kind="unknown",
            rows=[],
            parser_metadata={},
            classification_reason="password-protected PDF",
        )
        unknown = evaluate_file_outcome(
            kind="unknown",
            rows=[],
            parser_metadata={},
            classification_reason="no matching file type",
        )

        self.assertEqual(password.outcome, FileOutcome.NEEDS_REVIEW)
        self.assertEqual(password.reason_code, "password_required")
        self.assertEqual(unknown.outcome, FileOutcome.UNCLASSIFIED)
        self.assertEqual(unknown.reason_code, "unknown_type")

    def test_structured_parser_error_is_failed_with_safe_provenance(self) -> None:
        from apps.engine.outcomes import FileOutcome, evaluate_file_outcome
        from apps.engine.pdf_passwords import clear_all_passwords, set_file_password

        set_file_password(999, "known-secret")
        try:
            result = evaluate_file_outcome(
                kind="tally",
                rows=[],
                parser_metadata={"error": "bad export known-secret\ninternal detail"},
            )
        finally:
            clear_all_passwords()

        self.assertEqual(result.outcome, FileOutcome.FAILED)
        self.assertEqual(result.reason_code, "parser_error")
        self.assertEqual(result.parser_id, "tally")
        self.assertTrue(result.parser_version)
        self.assertNotIn("known-secret", result.reason_message)
        self.assertNotIn("internal detail", result.reason_message)

    def test_job_status_is_derived_from_terminal_file_outcomes(self) -> None:
        from apps.engine.outcomes import FileOutcome, derive_job_status

        cases = [
            ([FileOutcome.PROCESSED], "done"),
            ([FileOutcome.PROCESSED, FileOutcome.NEEDS_REVIEW], "done_with_warnings"),
            ([FileOutcome.PROCESSED, FileOutcome.UNCLASSIFIED], "done_with_warnings"),
            ([FileOutcome.PROCESSED, FileOutcome.FAILED], "done_with_warnings"),
            ([FileOutcome.UNCLASSIFIED], "done_with_warnings"),
            ([FileOutcome.NEEDS_REVIEW], "done_with_warnings"),
            ([FileOutcome.FAILED], "failed"),
            ([FileOutcome.FAILED, FileOutcome.NEEDS_REVIEW], "failed"),
        ]

        for outcomes, expected in cases:
            with self.subTest(outcomes=outcomes):
                self.assertEqual(derive_job_status(outcomes), expected)


class PersistedOutcomeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine
        from apps.engine.pdf_passwords import clear_all_passwords

        reset_engine()
        clear_all_passwords()

        from apps.engine.clients import create_client
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period

        save_firm("Test firm")
        client = create_client("Acme")
        self.period = create_period(client["id"], "Jul 2026")
        self.inbox = Path(self._tmp.name) / "inbox"
        self.inbox.mkdir()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine
        from apps.engine.pdf_passwords import clear_all_passwords

        clear_all_passwords()
        reset_engine()
        self._tmp.cleanup()

    def _ingest(self, *paths: Path) -> dict:
        from apps.engine.dump import ingest_paths, start_job

        job = start_job(self.period["id"])
        return ingest_paths(job["id"], [str(path) for path in paths])

    def test_real_bank_rows_make_a_clean_job_done(self) -> None:
        bank = write_hdfc(self.inbox)

        job = self._ingest(bank)
        file = job["files"][0]

        self.assertEqual(job["status"], "done")
        self.assertEqual(job["intake_discovered_count"], 1)
        self.assertEqual(job["intake_accepted_count"], 1)
        self.assertEqual(file["parse_outcome"], "processed")
        self.assertEqual(file["parse_reason_code"], "rows_extracted")
        self.assertGreaterEqual(file["parse_row_count"], 3)
        self.assertEqual(file["parser_id"], "bank_pdf")
        self.assertIsNotNone(file["processed_at"])

    def test_password_required_is_review_only_and_job_warns(self) -> None:
        source = write_hdfc(self.inbox)
        locked = make_password_pdf(source, self.inbox / "locked.pdf", "secret")

        job = self._ingest(locked)
        file = job["files"][0]

        self.assertEqual(job["status"], "done_with_warnings")
        self.assertEqual(file["parse_outcome"], "needs_review")
        self.assertEqual(file["parse_reason_code"], "password_required")
        self.assertTrue(file["needs_password"])

    def test_credit_note_only_file_is_reported_as_set_aside(self) -> None:
        from apps.engine.tests import fixtures_invoice_layouts as layouts

        note = layouts.write_pdf(
            self.inbox / "credit_note.pdf",
            [
                layouts.lines_at(
                    [
                        "CREDIT NOTE",
                        "Credit Note Number CR/9001",
                        "Credit Note Date 05/07/2026",
                        "Supplier Synthetic Traders",
                        "Supplier GSTIN 27AAPFU0939F1ZV",
                        "HSN Qty Rate Taxable Amount",
                        "Returned Widget 998314 1 100.00 100.00 118.00",
                        "Taxable value 100.00",
                        "CGST 9.00  SGST 9.00",
                        "Credit Note value 118.00",
                    ]
                )
            ],
        )

        file = self._ingest(note)["files"][0]

        self.assertEqual(file["parse_outcome"], "needs_review")
        self.assertEqual(file["parse_reason_code"], "credit_note_ignored")
        self.assertIn("set aside", file["parse_reason_message"])
        self.assertNotIn("could be read", file["parse_reason_message"])

    def test_unknown_type_is_unclassified_and_job_warns(self) -> None:
        unknown = self.inbox / "notes.bin"
        unknown.write_bytes(b"not a supported accounting export")

        job = self._ingest(unknown)
        file = job["files"][0]

        self.assertEqual(job["status"], "done_with_warnings")
        self.assertEqual(file["parse_outcome"], "unclassified")
        self.assertEqual(file["parse_reason_code"], "unknown_type")
        self.assertIsNotNone(file["processed_at"])

    def test_copy_failure_persists_counts_before_copy_and_fails_job(self) -> None:
        source = self.inbox / "copy-me.txt"
        source.write_text("Tally export placeholder", encoding="utf-8")
        observed_counts: list[tuple[int, int]] = []

        def fail_copy(_source, _dest):
            from apps.engine.db import Job, get_session

            session = get_session()
            try:
                row = session.query(Job).one()
                observed_counts.append(
                    (row.intake_discovered_count, row.intake_accepted_count)
                )
            finally:
                session.close()
            raise OSError("copy denied")

        with patch("apps.engine.dump.shutil.copy2", side_effect=fail_copy):
            job = self._ingest(source)

        file = job["files"][0]
        self.assertEqual(observed_counts, [(1, 1)])
        self.assertEqual(job["status"], "failed")
        self.assertEqual(file["storage_key"], "")
        self.assertEqual(file["parse_outcome"], "failed")
        self.assertEqual(file["parse_reason_code"], "copy_failed")

    def test_manifest_is_durable_before_destination_mkdir(self) -> None:
        from apps.engine.db import Job, StoredFile, get_session
        from apps.engine.dump import get_job, ingest_paths, start_job

        first = self.inbox / "first.txt"
        second = self.inbox / "second.txt"
        first.write_text("first", encoding="utf-8")
        second.write_text("second", encoding="utf-8")
        started = start_job(self.period["id"])
        observed: list[tuple[int, int, int]] = []

        def fail_mkdir(*_args, **_kwargs):
            session = get_session()
            try:
                job = session.get(Job, started["id"])
                file_count = (
                    session.query(StoredFile)
                    .filter(StoredFile.job_id == started["id"])
                    .count()
                )
                observed.append(
                    (
                        job.intake_accepted_count,
                        job.intake_discovered_count,
                        file_count,
                    )
                )
            finally:
                session.close()
            raise OSError("destination unavailable")

        with patch("apps.engine.dump.Path.mkdir", side_effect=fail_mkdir):
            with self.assertRaises(OSError):
                ingest_paths(started["id"], [str(first), str(second)])

        job = get_job(started["id"])
        self.assertIsNotNone(job)
        self.assertEqual(observed, [(2, 2, 2)])
        self.assertEqual(job["intake_accepted_count"], 2)
        self.assertEqual(len(job["files"]), 2)
        self.assertEqual(
            [file["parse_outcome"] for file in job["files"]],
            ["failed", "failed"],
        )
        self.assertTrue(all(file["processed_at"] for file in job["files"]))

    def test_classification_failure_keeps_copied_file_attached_to_manifest(self) -> None:
        from apps.engine.dump import get_job, ingest_paths, start_job
        from apps.engine.library import resolve_storage_key

        source = self.inbox / "classification.txt"
        source.write_text("classification input", encoding="utf-8")
        started = start_job(self.period["id"])

        with patch(
            "apps.engine.dump.classify_path",
            side_effect=RuntimeError("classifier unavailable"),
        ):
            ingest_paths(started["id"], [str(source)])

        job = get_job(started["id"])
        self.assertIsNotNone(job)
        self.assertEqual(job["intake_accepted_count"], 1)
        self.assertEqual(len(job["files"]), 1)
        file = job["files"][0]
        self.assertEqual(file["parse_outcome"], "failed")
        self.assertEqual(file["parse_reason_code"], "classification_failed")
        self.assertTrue(file["storage_key"])
        copied = resolve_storage_key(file["storage_key"])
        self.assertTrue(copied.is_file())
        self.assertEqual(copied.read_bytes(), source.read_bytes())

    def test_parser_exception_is_redacted_and_persisted_per_file(self) -> None:
        tally = self.inbox / "Tally_Daybook.xml"
        tally.write_text(
            "<ENVELOPE><TALLYMESSAGE><VOUCHER VCHTYPE='Sales'/></TALLYMESSAGE></ENVELOPE>",
            encoding="utf-8",
        )

        with patch(
            "apps.engine.pipeline.parse_tally_file",
            side_effect=RuntimeError(
                "Traceback (most recent call last):\n  File parser.py, line 1"
            ),
        ):
            job = self._ingest(tally)

        file = job["files"][0]
        self.assertEqual(job["status"], "failed")
        self.assertEqual(file["parse_outcome"], "failed")
        self.assertEqual(file["parse_reason_code"], "parser_error")
        self.assertTrue(file["parse_reason_message"])
        self.assertEqual(file["parser_id"], "tally")
        self.assertTrue(file["parser_version"])
        self.assertNotIn("Traceback", file["parse_reason_message"])
        self.assertNotIn("parser.py", file["parse_reason_message"])

    def test_real_gstr_structured_error_fails_file_and_job(self) -> None:
        broken = self.inbox / "GSTR2B.json"
        broken.write_text("{not valid JSON", encoding="utf-8")

        job = self._ingest(broken)
        file = job["files"][0]

        self.assertEqual(job["status"], "failed")
        self.assertEqual(file["parse_outcome"], "failed")
        self.assertEqual(file["parse_reason_code"], "parser_error")
        self.assertEqual(file["parse_reason_message"], "not valid JSON")
        self.assertEqual(file["parser_id"], "gstr")
        self.assertTrue(file["parser_version"])

    def test_infrastructure_failure_leaves_every_accepted_file_terminal(self) -> None:
        from apps.engine.dump import get_job, ingest_paths, start_job

        bank = write_hdfc(self.inbox)
        started = start_job(self.period["id"])

        with patch(
            "apps.engine.dump.parse_period_banks",
            side_effect=RuntimeError("output subsystem unavailable"),
        ):
            with self.assertRaises(RuntimeError):
                ingest_paths(started["id"], [str(bank)])

        job = get_job(started["id"])
        self.assertIsNotNone(job)
        self.assertEqual(job["status"], "failed")
        self.assertEqual(job["files"][0]["parse_outcome"], "failed")
        self.assertEqual(job["files"][0]["parse_reason_code"], "infrastructure_error")
        self.assertIsNotNone(job["files"][0]["processed_at"])

    def test_processed_plus_unknown_derives_done_with_warnings(self) -> None:
        bank = write_hdfc(self.inbox)
        unknown = self.inbox / "notes.bin"
        unknown.write_bytes(b"not a supported accounting export")

        job = self._ingest(bank, unknown)

        self.assertEqual(job["status"], "done_with_warnings")
        self.assertEqual(
            {file["parse_outcome"] for file in job["files"]},
            {"processed", "unclassified"},
        )

    def test_clean_second_intake_reports_the_whole_period_summary(self) -> None:
        unknown = self.inbox / "older-notes.bin"
        unknown.write_bytes(b"not a supported accounting export")
        first = self._ingest(unknown)
        bank = write_hdfc(self.inbox)

        second = self._ingest(bank)

        self.assertEqual(second["summary_scope"], "period")
        self.assertEqual(second["status"], "done_with_warnings")
        self.assertEqual(second["intake_discovered_count"], 1)
        self.assertEqual(second["intake_accepted_count"], 1)
        self.assertEqual(
            second["outcome_counts"],
            {
                "processed": 1,
                "needs_review": 0,
                "failed": 0,
                "unclassified": 1,
            },
        )
        self.assertEqual(
            [file["job_id"] for file in second["files"]],
            [first["id"], second["id"]],
        )
        # The run banner talks about this import only. The period-wide counts
        # above would otherwise be repeated for a run that added one file.
        self.assertEqual(
            second["run_outcome_counts"],
            {
                "processed": 1,
                "needs_review": 0,
                "failed": 0,
                "unclassified": 0,
            },
        )

    def test_refused_intake_reports_no_run_outcomes(self) -> None:
        from apps.engine.dump import get_job, ingest_paths, start_job

        unknown = self.inbox / "older-notes.bin"
        unknown.write_bytes(b"not a supported accounting export")
        self._ingest(unknown)
        bank = write_hdfc(self.inbox)
        started = start_job(self.period["id"])

        with patch(
            "apps.engine.dump.assert_can_ingest",
            side_effect=ValueError("Starter covers 100 files this calendar month."),
        ):
            with self.assertRaises(ValueError):
                ingest_paths(started["id"], [str(bank)])

        job = get_job(started["id"])
        self.assertEqual(job["status"], "failed")
        self.assertEqual(
            job["run_outcome_counts"],
            {"processed": 0, "needs_review": 0, "failed": 0, "unclassified": 0},
        )
        # The period still holds the earlier file, which is why the period
        # counts are not the run counts.
        self.assertEqual(job["outcome_counts"]["unclassified"], 1)

    def test_terminal_reparse_reports_existing_period_files_and_counts(self) -> None:
        from apps.engine.dump import reparse_period

        bank = write_hdfc(self.inbox)
        first = self._ingest(bank)

        reparsed = reparse_period(self.period["id"])

        self.assertEqual(reparsed["summary_scope"], "period")
        self.assertEqual(reparsed["status"], "done")
        self.assertEqual(reparsed["intake_discovered_count"], 0)
        self.assertEqual(reparsed["intake_accepted_count"], 0)
        self.assertEqual(
            reparsed["outcome_counts"],
            {
                "processed": 1,
                "needs_review": 0,
                "failed": 0,
                "unclassified": 0,
            },
        )
        self.assertEqual(len(reparsed["files"]), 1)
        self.assertEqual(reparsed["files"][0]["job_id"], first["id"])

    def test_failed_job_cleanup_does_not_rewrite_an_older_unfinished_row(self) -> None:
        from apps.engine.db import Job, StoredFile, get_session
        from apps.engine.dump import ingest_paths, start_job

        session = get_session()
        try:
            old_job = Job(
                client_id=self.period["client_id"],
                period_id=self.period["id"],
                status="done_with_warnings",
            )
            session.add(old_job)
            session.flush()
            legacy = StoredFile(
                job_id=old_job.id,
                period_id=self.period["id"],
                original_name="legacy-unresolved.bin",
                mime="application/octet-stream",
                size=17,
                storage_key="legacy/unchanged.bin",
                detected_kind="unknown",
                override_kind=None,
                confidence=0.25,
                classify_reason="migrated unresolved record",
                parse_outcome="unclassified",
                parse_reason_code=None,
                parse_reason_message=None,
                parse_row_count=0,
                parse_warnings_json="[]",
                parser_id=None,
                parser_version=None,
                processed_at=None,
            )
            session.add(legacy)
            session.commit()
            session.refresh(legacy)
            legacy_id = legacy.id
            before = {
                column.name: getattr(legacy, column.name)
                for column in StoredFile.__table__.columns
            }
        finally:
            session.close()

        source = self.inbox / "new-intake.bin"
        source.write_bytes(b"new manifest row")
        started = start_job(self.period["id"])
        with patch(
            "apps.engine.dump.Path.mkdir",
            side_effect=OSError("destination unavailable"),
        ):
            with self.assertRaises(OSError):
                ingest_paths(started["id"], [str(source)])

        session = get_session()
        try:
            unchanged = session.get(StoredFile, legacy_id)
            after = {
                column.name: getattr(unchanged, column.name)
                for column in StoredFile.__table__.columns
            }
            new_rows = (
                session.query(StoredFile)
                .filter(StoredFile.job_id == started["id"])
                .all()
            )
        finally:
            session.close()

        self.assertEqual(after, before)
        self.assertEqual(len(new_rows), 1)
        self.assertEqual(new_rows[0].parse_outcome, "failed")
        self.assertEqual(new_rows[0].parse_reason_code, "infrastructure_error")
        self.assertIsNotNone(new_rows[0].processed_at)

    def test_reparse_preserves_failed_copy_truth(self) -> None:
        from apps.engine.dump import list_period_files, reparse_period

        source = self.inbox / "copy-me.txt"
        source.write_text("copy failure", encoding="utf-8")
        with patch("apps.engine.dump.shutil.copy2", side_effect=OSError("copy denied")):
            first = self._ingest(source)
        before = list_period_files(self.period["id"])[0]

        reparsed = reparse_period(self.period["id"])
        after = list_period_files(self.period["id"])[0]

        self.assertEqual(first["status"], "failed")
        self.assertEqual(reparsed["status"], "failed")
        self.assertEqual(before["parse_reason_code"], "copy_failed")
        self.assertEqual(after["parse_reason_code"], "copy_failed")
        self.assertTrue(after["parse_reason_message"])


if __name__ == "__main__":
    unittest.main()
