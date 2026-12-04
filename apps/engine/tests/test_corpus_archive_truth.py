"""Archive-truth contract tests for the stress corpus grader.

The engine's intake expands archive uploads and stores each usable member flat
under its own base name, so the corpus truth (``build_corpus.py``) encodes the
expected member name in ``Entry.stored_name`` and archives that expand to
nothing usable as ``outcome="dropped_archive"``.  These tests pin the grading
side of that contract without running the engine, plus one small end-to-end
run over a temp corpus of archive cases.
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

import corpus_run
from build_corpus import Corpus, Entry, build_books, write_zip


def manifest_entry(**overrides) -> dict:
    """A synthetic manifest row, the shape grade() receives."""
    entry = {
        "path": "books/Tally_Backup_001.zip",
        "family": "books",
        "kind": "tally",
        "outcome": "processed",
        "rows": 6,
        "line_items": None,
        "totals": {},
        "balance_status": None,
        "flags": [],
        "notes": "",
    }
    entry.update(overrides)
    return entry


def stored_tally(rows: int = 6, name: str = "DAYBOOK_001.xml") -> dict:
    """What run_scenario records for one stored file."""
    return {
        "name": name,
        "kind": "tally",
        "outcome": "processed",
        "rows": rows,
        "payload_rows": [{"invoice_value": 0, "taxable_value": 0} for _ in range(rows)],
        "flags": [],
        "balance_status": None,
    }


class StoredNameLookupTests(unittest.TestCase):
    """grade() must judge a member entry against its stored member name."""

    def test_member_entry_passes_when_the_member_was_stored(self) -> None:
        entry = manifest_entry(stored_name="DAYBOOK_001.xml")
        row = corpus_run.grade(entry, stored_tally(), set(), False)
        self.assertEqual(row["result"], corpus_run.PASS)
        self.assertEqual(row["actual_kind"], "tally")
        # The row still displays the archive's own file name.
        self.assertEqual(row["file"], "Tally_Backup_001.zip")

    def test_member_entry_fails_when_only_the_member_is_missing(self) -> None:
        entry = manifest_entry(stored_name="DAYBOOK_001.xml")
        row = corpus_run.grade(entry, None, set(), False)
        self.assertEqual(row["result"], corpus_run.FAIL)
        self.assertIn("stored no file with this name", row["detail"])

    def test_member_entry_fails_when_the_member_disagrees_with_the_truth(self) -> None:
        entry = manifest_entry(stored_name="DAYBOOK_001.xml", rows=6)
        row = corpus_run.grade(entry, stored_tally(rows=7), set(), False)
        self.assertEqual(row["result"], corpus_run.FAIL)
        self.assertIn("rows 7 != 6", row["detail"])

    def test_entries_without_stored_name_still_grade_by_the_file_name(self) -> None:
        entry = manifest_entry(path="banks/HDFC_clean_text_001_Jul2026.pdf", kind="bank",
                               rows=4, outcome="processed")
        actual = stored_tally(rows=4, name="HDFC_clean_text_001_Jul2026.pdf")
        actual.update(kind="bank")
        row = corpus_run.grade(entry, actual, set(), False)
        self.assertEqual(row["result"], corpus_run.PASS)


class DroppedArchiveTests(unittest.TestCase):
    """outcome="dropped_archive" passes when nothing was stored under the name."""

    def test_passes_when_the_engine_stored_nothing(self) -> None:
        entry = manifest_entry(path="junk/05-archives/empty.zip", kind="unknown",
                               outcome="dropped_archive", rows=None)
        row = corpus_run.grade(entry, None, set(), False)
        self.assertEqual(row["result"], corpus_run.PASS)
        self.assertEqual(row["actual_outcome"], "dropped_archive")

    def test_fails_when_the_archive_was_stored_anyway(self) -> None:
        entry = manifest_entry(path="junk/05-archives/empty.zip", kind="unknown",
                               outcome="dropped_archive", rows=None)
        actual = stored_tally(name="empty.zip")
        actual.update(kind="unknown", outcome="unclassified", rows=0)
        row = corpus_run.grade(entry, actual, set(), False)
        self.assertEqual(row["result"], corpus_run.FAIL)
        self.assertIn("expected the archive to be dropped", row["detail"])


class ManifestStoredNameTests(unittest.TestCase):
    """The builder must write stored_name into the manifest when it is set."""

    def test_stored_name_round_trips_through_the_manifest(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ca-corpus-truth-") as tmp:
            corpus = Corpus(Path(tmp), 1, "smoke", write_gallery=False)
            corpus.path("books/Tally_Backup_001.zip").write_bytes(b"PK\x05\x06" + b"\x00" * 18)
            corpus.path("books/plain.pdf").write_bytes(b"%PDF-1.4\n")
            corpus.add("books/Tally_Backup_001.zip",
                       Entry(path="books/Tally_Backup_001.zip", family="books", kind="tally",
                             rows=1, stored_name="DAYBOOK_001.xml"))
            corpus.add("books/plain.pdf",
                       Entry(path="books/plain.pdf", family="books", kind="unknown",
                             outcome="unclassified"))
            corpus.write_manifest()
            manifest = json.loads((Path(tmp) / "manifest.json").read_text(encoding="utf-8"))
            by_path = {item["path"]: item for item in manifest["files"]}
            self.assertEqual(by_path["books/Tally_Backup_001.zip"].get("stored_name"),
                             "DAYBOOK_001.xml")
            self.assertNotIn("stored_name", by_path["books/plain.pdf"])


class TallyZipMemberTests(unittest.TestCase):
    """Every Tally backup carries a unique member name the grader can find."""

    def test_two_backups_get_distinct_member_names(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ca-corpus-truth-") as tmp:
            corpus = Corpus(Path(tmp), 3, "smoke", write_gallery=False)
            build_books(corpus, plan=[("tally_zip", 2)], large=False)
            zips = [entry for entry in corpus.entries if entry.path.endswith(".zip")]
            self.assertEqual(len(zips), 2)
            names = {entry.stored_name for entry in zips}
            self.assertEqual(len(names), 2, "two backups must not share one member name")
            for entry in zips:
                import zipfile

                with zipfile.ZipFile(Path(tmp) / entry.path) as archive:
                    self.assertIn(entry.stored_name, archive.namelist())
                    self.assertIn("README.txt", archive.namelist())


class MiniCorpusEndToEndTests(unittest.TestCase):
    """One small corpus of archive cases must grade 0 FAIL via stored_name."""

    def test_mini_corpus_grades_clean(self) -> None:
        from build_corpus import _tally_xml, _tiny_png

        import random

        with tempfile.TemporaryDirectory(prefix="ca-corpus-e2e-") as tmp:
            out = Path(tmp) / "corpus"
            rng = random.Random(11)
            corpus = Corpus(out, 11, "smoke", write_gallery=False)
            xml, totals = _tally_xml(rng, 5)
            write_zip(corpus.path("books/Tally_Backup_001.zip"),
                      {"DAYBOOK_001.xml": xml, "README.txt": "Tally export\n"})
            corpus.add("books/Tally_Backup_001.zip",
                       Entry(path="books/Tally_Backup_001.zip", family="books", kind="tally",
                             rows=5, totals=totals, stored_name="DAYBOOK_001.xml"))
            corpus.path("junk/05-archives/mystery.gz").write_bytes(
                b"\x1f\x8b\x08\x00" + bytes(rng.randrange(0, 255) for _ in range(120)))
            corpus.add("junk/05-archives/mystery.gz",
                       Entry(path="junk/05-archives/mystery.gz", family="junk", kind="unknown",
                             outcome="dropped_archive"))
            write_zip(corpus.path("junk/05-archives/photos.zip"),
                      {"scan1.png": _tiny_png(), "scan2.png": _tiny_png(128)})
            corpus.add("junk/05-archives/photos.zip",
                       Entry(path="junk/05-archives/photos.zip", family="junk", kind="unknown",
                             outcome="needs_review", stored_name="scan1.png"))
            corpus.add("junk/05-archives/photos.zip",
                       Entry(path="junk/05-archives/photos.zip", family="junk", kind="unknown",
                             outcome="needs_review", stored_name="scan2.png"))
            corpus.write_manifest()

            code = corpus_run.main(
                ["--profile", "smoke", "--out", str(out), "--no-isolate"]
            )
            self.assertEqual(code, 0, "the mini corpus must grade without failures")


if __name__ == "__main__":
    unittest.main()
