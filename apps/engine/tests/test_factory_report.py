"""Tests for the factory results aggregator (factory_report.py).

Every test builds its own synthetic grade CSVs inside a temporary directory, so
running the suite never touches the default factory root.
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import factory_report


HEADER = ["path", "file", "family", "expected_kind", "result", "detail"]


def write_shard(results_dir: Path, name: str, rows: list[dict]) -> None:
    results_dir.mkdir(parents=True, exist_ok=True)
    with (results_dir / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADER)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in HEADER})


_row_counter = iter(__import__("itertools").count())


def make_row(result: str, family: str = "bank_statements", kind: str = "bank_statement", detail: str = "", path: str | None = None) -> dict:
    return {"path": path or f"docs/{family}/doc-{next(_row_counter)}.pdf", "file": "doc.pdf", "family": family, "expected_kind": kind, "result": result, "detail": detail}


class LoadRowsTests(unittest.TestCase):
    def test_reads_every_csv_and_tags_the_shard_from_the_filename(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp)
            write_shard(results, "shard-a.csv", [make_row("pass")])
            write_shard(results, "shard-b.csv", [make_row("pass", family="invoices"), make_row("fail", detail="gstin mismatch")])

            rows = factory_report.load_rows(results)

            self.assertEqual(len(rows), 3)
            self.assertEqual([row["shard"] for row in rows], ["shard-a", "shard-b", "shard-b"])
            self.assertEqual(rows[0]["family"], "bank_statements")
            self.assertEqual(rows[2]["detail"], "gstin mismatch")

    def test_non_csv_files_are_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            results = Path(tmp)
            write_shard(results, "shard-a.csv", [make_row("pass")])
            (results / "notes.txt").write_text("not a shard", encoding="utf-8")
            (results / "summary.json").write_text("{}", encoding="utf-8")

            rows = factory_report.load_rows(results)

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["shard"], "shard-a")


class SummariseTests(unittest.TestCase):
    def test_counts_are_right_and_skips_leave_the_denominator(self) -> None:
        rows = [make_row("pass"), make_row("pass"), make_row("fail"), make_row("warn"), make_row("skip")]

        summary = factory_report.summarise(rows, "family")

        self.assertEqual(len(summary), 1)
        entry = summary[0]
        self.assertEqual(entry["family"], "bank_statements")
        self.assertEqual(entry["documents"], 5)
        self.assertEqual(entry["pass"], 2)
        self.assertEqual(entry["fail"], 1)
        self.assertEqual(entry["warn"], 1)
        self.assertEqual(entry["skip"], 1)
        self.assertEqual(entry["accuracy"], round(2 / 4, 6))

    def test_all_skipped_gives_a_none_accuracy(self) -> None:
        rows = [make_row("skip"), make_row("skip")]

        summary = factory_report.summarise(rows, "family")

        self.assertEqual(summary[0]["accuracy"], None)
        self.assertEqual(summary[0]["documents"], 2)
        self.assertEqual(summary[0]["skip"], 2)

    def test_rows_are_grouped_by_the_requested_key(self) -> None:
        rows = [make_row("pass", family="bank_statements"), make_row("pass", family="invoices", kind="invoice")]

        summary = factory_report.summarise(rows, "family")

        self.assertEqual([entry["family"] for entry in summary], ["bank_statements", "invoices"])
        self.assertEqual([entry["documents"] for entry in summary], [1, 1])


class FailureReasonsTests(unittest.TestCase):
    def test_only_fail_rows_are_counted(self) -> None:
        rows = [make_row("pass", detail="should be ignored"), make_row("warn", detail="also ignored"), make_row("fail", detail="gstin mismatch; totals disagree")]

        reasons = factory_report.failure_reasons(rows)

        self.assertEqual(reasons, [{"reason": "gstin mismatch", "count": 1}])

    def test_only_the_first_clause_of_the_detail_is_kept(self) -> None:
        rows = [make_row("fail", detail="totals disagree; gstin mismatch; rounding")]

        reasons = factory_report.failure_reasons(rows)

        self.assertEqual(reasons[0]["reason"], "totals disagree")

    def test_long_details_are_truncated_to_120_characters(self) -> None:
        rows = [make_row("fail", detail="x" * 200 + "; extra clause")]

        reasons = factory_report.failure_reasons(rows)

        self.assertEqual(len(reasons[0]["reason"]), 120)

    def test_ordering_is_by_count_most_common_first(self) -> None:
        rows = [make_row("fail", detail="rare problem")] + [make_row("fail", detail="common problem") for _ in range(3)]

        reasons = factory_report.failure_reasons(rows)

        self.assertEqual(reasons[0]["reason"], "common problem")
        self.assertEqual(reasons[0]["count"], 3)
        self.assertEqual(reasons[1]["reason"], "rare problem")

    def test_fail_rows_without_detail_report_a_placeholder(self) -> None:
        reasons = factory_report.failure_reasons([make_row("fail")])

        self.assertEqual(reasons[0]["reason"], "(no detail)")


class BuildSnapshotTests(unittest.TestCase):
    def test_totals_accuracy_and_by_family(self) -> None:
        rows = [
            make_row("pass"),
            make_row("pass"),
            make_row("fail", family="invoices", kind="invoice", detail="totals disagree"),
            make_row("skip", family="receipts_notes", kind="receipt"),
        ]

        snapshot = factory_report.build_snapshot(rows)

        self.assertEqual(snapshot["documents"], 4)
        self.assertEqual(snapshot["pass"], 2)
        self.assertEqual(snapshot["fail"], 1)
        self.assertEqual(snapshot["warn"], 0)
        self.assertEqual(snapshot["skip"], 1)
        self.assertEqual(snapshot["accuracy"], round(2 / 3, 6))
        self.assertEqual([entry["family"] for entry in snapshot["by_family"]], ["bank_statements", "invoices", "receipts_notes"])
        self.assertEqual([entry["accuracy"] for entry in snapshot["by_family"]], [1.0, 0.0, None])
        self.assertEqual([entry["reason"] for entry in snapshot["failure_reasons"]], ["totals disagree"])
        self.assertEqual(snapshot["graded_at"], snapshot["graded_at"])  # present and stable within the snapshot

    def test_by_kind_is_built_from_expected_kind(self) -> None:
        rows = [make_row("pass", kind="bank_statement"), make_row("pass", kind="invoice")]

        snapshot = factory_report.build_snapshot(rows)

        self.assertEqual(sorted(entry["expected_kind"] for entry in snapshot["by_kind"]), ["bank_statement", "invoice"])


class WriteReportTests(unittest.TestCase):
    def test_report_contains_the_family_accuracy_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = factory_report.build_snapshot([make_row("pass"), make_row("pass"), make_row("fail", family="invoices", kind="invoice")])

            path = factory_report.write_report(root, snapshot, previous=None)

            self.assertEqual(path, root / "11_REPORTS" / "latest.md")
            text = path.read_text(encoding="utf-8")
            self.assertIn("# Factory grade report", text)
            self.assertIn("## Accuracy by document family", text)
            self.assertIn("| invoices |", text)
            self.assertIn("0.00%", text)
            self.assertIn("100.00%", text)
            self.assertNotIn("## Change against the previous baseline", text)

    def test_baseline_change_section_appears_when_previous_is_given(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = factory_report.build_snapshot([make_row("pass")])
            previous = {
                "graded_at": "2026-01-01T00:00:00+00:00",
                "documents": 2,
                "accuracy": 0.5,
                "by_family": [{"family": "bank_statements", "accuracy": 0.5}],
            }

            factory_report.write_report(root, snapshot, previous=previous)

            text = (root / "11_REPORTS" / "latest.md").read_text(encoding="utf-8")
            self.assertIn("## Change against the previous baseline", text)
            self.assertIn("2026-01-01T00:00:00+00:00", text)
            # A non-100% accuracy keeps three decimals so a failure is never
            # rounded up to a clean run (2026-12-07 change).
            self.assertIn("- bank_statements: 50.000% -> 100.00%", text)


class UpdateSupervisorTests(unittest.TestCase):
    def test_creates_the_supervisor_file_with_the_expected_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            snapshot = factory_report.build_snapshot([make_row("pass"), make_row("fail", detail="x")])

            factory_report.update_supervisor(root, snapshot, generation_state={"documents": 10})

            state = json.loads((root / "SUPERVISOR.json").read_text(encoding="utf-8"))
            self.assertEqual(state["graded_documents"], 2)
            self.assertEqual(state["grade_accuracy"], 0.5)
            self.assertEqual(state["open_failures"], 1)
            self.assertEqual(state["generation"], {"documents": 10})
            self.assertEqual(state["next_recommended_action"], "investigate top failure reasons and add regression tests")
            self.assertEqual(len(state["history"]), 1)

    def test_second_call_appends_to_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = factory_report.build_snapshot([make_row("pass")])
            factory_report.update_supervisor(root, clean, None)

            factory_report.update_supervisor(root, clean, None)

            state = json.loads((root / "SUPERVISOR.json").read_text(encoding="utf-8"))
            self.assertEqual(len(state["history"]), 2)

    def test_history_is_capped_at_fifty_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = factory_report.build_snapshot([make_row("pass")])

            for _ in range(55):
                factory_report.update_supervisor(root, clean, None)

            state = json.loads((root / "SUPERVISOR.json").read_text(encoding="utf-8"))
            self.assertEqual(len(state["history"]), 50)
            self.assertEqual(state["history"][-1]["graded"], 1)


class MainTests(unittest.TestCase):
    def test_end_to_end_run_rotates_the_csvs_and_writes_the_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = root / "07_RESULTS"
            write_shard(results, "shard-a.csv", [make_row("pass"), make_row("pass", family="invoices", kind="invoice")])

            exit_code = factory_report.main(["--root", str(root)])

            self.assertEqual(exit_code, 0)
            self.assertTrue((root / "08_REGRESSION" / "baseline.json").exists())
            baseline = json.loads((root / "08_REGRESSION" / "baseline.json").read_text(encoding="utf-8"))
            self.assertEqual(baseline["documents"], 2)
            self.assertEqual(baseline["fail"], 0)
            self.assertTrue((root / "08_REGRESSION" / "shard-a.csv").exists())
            self.assertEqual(list(results.glob("*.csv")), [])
            self.assertTrue((root / "11_REPORTS" / "latest.md").exists())
            self.assertTrue((root / "SUPERVISOR.json").exists())

    def test_failing_run_exits_non_zero_and_keeps_results_when_asked(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            results = root / "07_RESULTS"
            write_shard(results, "shard-a.csv", [make_row("pass"), make_row("fail", detail="totals disagree")])

            exit_code = factory_report.main(["--root", str(root), "--keep-results"])

            self.assertEqual(exit_code, 1)
            self.assertEqual(len(list(results.glob("*.csv"))), 1)
            self.assertFalse((root / "08_REGRESSION" / "shard-a.csv").exists())
            self.assertTrue((root / "08_REGRESSION" / "baseline.json").exists())


if __name__ == "__main__":
    unittest.main()
