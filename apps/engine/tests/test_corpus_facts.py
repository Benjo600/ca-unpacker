"""The field-level facts contract: written to the manifest, enforced by the grader.

A real defect this guards against: ``Entry`` carried the per-row facts, the
bank builder filled them in, and the manifest writer silently dropped them.
Every shard therefore graded on row counts and totals only, and the
field-by-field comparison in ``corpus_run.py`` never ran.  These tests keep
both halves of that contract pinned.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FACTS = [
    ["01/07/2026", "NEFT Transfer", "", "1,000.00", "41,000.00"],
    ["02/07/2026", "UPI Payment", "250.50", "", "40,749.50"],
]

ACTUAL_ROWS = [
    {"date": "2026-07-01", "description": "NEFT Transfer", "debit": 0, "credit": 1000.0,
     "balance": 41000.0, "flags": []},
    {"date": "2026-07-02", "description": "UPI Payment", "debit": 250.5, "credit": 0,
     "balance": 40749.5, "flags": []},
]


def bank_entry(facts=FACTS) -> dict:
    return {
        "path": "docs/banks/clean.pdf",
        "family": "banks",
        "kind": "bank",
        "outcome": "processed",
        "rows": len(facts),
        "line_items": None,
        "totals": {},
        "balance_status": None,
        "flags": [],
        "notes": "clean_text",
        "facts": facts,
    }


def actual(rows=None, count=None) -> dict:
    rows = list(ACTUAL_ROWS if rows is None else rows)
    return {
        "kind": "bank",
        "outcome": "processed",
        "rows": len(rows) if count is None else count,
        "payload_rows": rows,
        "balance_status": None,
        "flags": [],
        "approx_ms": 5.0,
    }


class ManifestFactsTests(unittest.TestCase):
    def test_written_manifest_carries_the_per_row_facts(self) -> None:
        from build_corpus import Corpus, Entry

        with tempfile.TemporaryDirectory() as tmp:
            corpus = Corpus(Path(tmp), seed=7, profile="test", write_gallery=False)
            corpus.path("banks/clean.pdf").write_bytes(b"%PDF-1.4 fictional fixture")
            entry = Entry(path="banks/clean.pdf", family="banks", kind="bank",
                          rows=len(FACTS), totals={}, facts=FACTS)
            corpus.add("banks/clean.pdf", entry)
            corpus.write_manifest()

            manifest = json.loads((Path(tmp) / "manifest.json").read_text(encoding="utf-8"))
            written = manifest["files"][0]
            self.assertEqual(written["facts"], FACTS)
            self.assertEqual(written["rows"], 2)
            self.assertNotIn("facts_mode", written)  # "full" is the default

    def test_an_entry_without_facts_keeps_the_manifest_clean(self) -> None:
        from build_corpus import Corpus, Entry

        with tempfile.TemporaryDirectory() as tmp:
            corpus = Corpus(Path(tmp), seed=7, profile="test", write_gallery=False)
            corpus.path("books/ledger.pdf").write_bytes(b"%PDF-1.4 fictional fixture")
            corpus.add("books/ledger.pdf", Entry(path="books/ledger.pdf", family="books",
                                                 kind="tally", rows=3))
            corpus.write_manifest()

            manifest = json.loads((Path(tmp) / "manifest.json").read_text(encoding="utf-8"))
            self.assertNotIn("facts", manifest["files"][0])


class BankBuilderFactsTests(unittest.TestCase):
    def test_build_banks_records_facts_for_every_text_statement(self) -> None:
        from build_corpus import Corpus, build_banks

        with tempfile.TemporaryDirectory() as tmp:
            corpus = Corpus(Path(tmp), seed=11, profile="test", write_gallery=False)
            build_banks(corpus, plan=[("clean_text", 3)], extras=False)
            corpus.write_manifest()

            manifest = json.loads((Path(tmp) / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["files"]), 3)
            for written in manifest["files"]:
                self.assertTrue(written["facts"], written["path"])
                self.assertEqual(len(written["facts"]), written["rows"])


    def test_manifest_carries_facts_mode_for_amounts_only_entries(self) -> None:
        from build_corpus import Corpus, Entry

        with tempfile.TemporaryDirectory() as tmp:
            corpus = Corpus(Path(tmp), seed=7, profile="test", write_gallery=False)
            corpus.path("banks/scan.png").write_bytes(b"\x89PNG\r\n\x1a\nfictional")
            corpus.add("banks/scan.png", Entry(path="banks/scan.png", family="banks", kind="bank",
                                               rows=1, facts=[FACTS[0]], facts_mode="amounts"))
            corpus.write_manifest()

            written = json.loads((Path(tmp) / "manifest.json").read_text(encoding="utf-8"))["files"][0]
            self.assertEqual(written["facts_mode"], "amounts")


class FactsComparisonTests(unittest.TestCase):
    def grade(self, entry: dict, rows=None, count=None):
        import corpus_run

        return corpus_run.grade(entry, actual(rows, count), set(), ocr_available=True)

    def test_matching_rows_pass(self) -> None:
        row = self.grade(bank_entry())
        self.assertEqual(row["result"], "pass", row["detail"])

    def test_a_wrong_digit_in_the_balance_fails(self) -> None:
        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        rows[1]["balance"] = 40749.51
        row = self.grade(bank_entry(), rows)
        self.assertEqual(row["result"], "fail")
        self.assertIn("facts row 2", row["detail"])

    def test_a_wrong_date_fails(self) -> None:
        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        rows[0]["date"] = "2026-07-03"
        row = self.grade(bank_entry(), rows)
        self.assertEqual(row["result"], "fail")
        self.assertIn("facts row 1 date", row["detail"])

    def test_a_wrong_narration_fails(self) -> None:
        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        rows[1]["description"] = "UPI Payment reversed"
        row = self.grade(bank_entry(), rows)
        self.assertEqual(row["result"], "fail")
        self.assertIn("facts row 2 narration", row["detail"])

    def test_rows_the_engine_bridged_are_excluded(self) -> None:
        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        bridge = {"date": "2026-07-02",
                  "description": "Inferred from the balance gap - not in the statement",
                  "debit": 0, "credit": 0, "balance": 40749.5,
                  "flags": ["inferred_from_balance"]}
        row = self.grade(bank_entry(), [rows[0], bridge, rows[1]], count=2)
        self.assertEqual(row["result"], "pass", row["detail"])

    def test_a_printed_row_whose_balance_was_inferred_is_kept(self) -> None:
        # A stamp can hide the balance column only; the date and movement were
        # printed, so the row is real even though its balance was inferred.
        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        rows[1]["flags"] = ["inferred_from_balance"]
        row = self.grade(bank_entry(), rows)
        self.assertEqual(row["result"], "pass", row["detail"])

    def test_a_missing_row_fails(self) -> None:
        row = self.grade(bank_entry(), [dict(ACTUAL_ROWS[0])])
        self.assertEqual(row["result"], "fail")
        self.assertIn("parsed row 2 missing", row["detail"])

    def test_scan_mode_asserts_the_movement_but_not_balance_or_narration(self) -> None:
        entry = bank_entry()
        entry["facts_mode"] = "amounts"
        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        rows[1]["balance"] = 99999.0          # unreadable behind a stamp
        rows[1]["description"] = "UPI Pay"    # OCR truncation
        row = self.grade(entry, rows)
        self.assertEqual(row["result"], "pass", row["detail"])

    def test_scan_mode_still_fails_a_wrong_amount(self) -> None:
        entry = bank_entry()
        entry["facts_mode"] = "amounts"
        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        rows[1]["debit"] = 250.05            # 250.50 misread
        row = self.grade(entry, rows)
        self.assertEqual(row["result"], "fail")
        self.assertIn("facts row 2 amount", row["detail"])

    def test_dr_cr_suffix_facts_read_the_marker_as_the_direction(self) -> None:
        suffix_facts = [
            ["01/07/2026", "NEFT Transfer", "1,000.00", "Cr", "41,000.00"],
            ["02/07/2026", "UPI Payment", "250.50", "Dr", "40,749.50"],
        ]
        row = self.grade(bank_entry(suffix_facts))
        self.assertEqual(row["result"], "pass", row["detail"])

        rows = [dict(ACTUAL_ROWS[0]), dict(ACTUAL_ROWS[1])]
        rows[0]["credit"] = 0.0
        rows[0]["debit"] = 1000.0            # direction flipped
        row = self.grade(bank_entry(suffix_facts), rows)
        self.assertEqual(row["result"], "fail")
        self.assertIn("facts row 1 amount", row["detail"])


if __name__ == "__main__":
    unittest.main()
