"""Folder-health traversal safety and bounded work.

A chosen folder must only expose files that really live inside it: a Windows
junction or a symbolic link inside the folder is reported, never followed or
read.  A folder with thousands of files must finish bounded, and the report
must say plainly that it was truncated instead of pretending the folder only
held the first N files.
"""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from apps.engine import canonical
from apps.engine.canonical import _is_inside, plan_folder, report
from apps.engine.folder_health import analyse, format_report, sanitize_answers

from apps.engine.tests.test_folder_health import invoice_docx
from apps.engine.tests.test_office_documents import write_docx


def _remove_link(path: Path) -> None:
    """Remove a junction or symlink itself without touching its target."""
    try:
        os.unlink(path)
        return
    except OSError:
        pass
    try:
        os.rmdir(path)
    except OSError:
        pass


def _make_junction(link: Path, target: Path) -> bool:
    if os.name != "nt":
        return False
    try:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    except Exception:
        try:
            finished = subprocess.run(
                ["cmd", "/c", "mklink", "/J", str(link), str(target)],
                capture_output=True,
                text=True,
                timeout=15,
            )
        except Exception:
            return False
        if finished.returncode != 0:
            return False
    try:
        return link.exists() and link.is_dir()
    except OSError:
        return False


def _make_symlink(link: Path, target: Path, *, directory: bool) -> bool:
    try:
        os.symlink(str(target), str(link), target_is_directory=directory)
    except (OSError, NotImplementedError, AttributeError):
        return False
    return True


def _secret_invoice(path: Path) -> Path:
    return write_docx(
        path,
        [
            "Tax Invoice",
            "Invoice No: SEC-2026-0042",
            "Invoice Date: 02/07/2026",
            "Supplier: SECRET OUTSIDE VENDOR PRIVATE LIMITED",
            "Supplier GSTIN: 29AABCR9603R1ZM",
            "Place of Supply: Karnataka",
        ],
        [
            ["Description", "HS N", "Amount"],
            ["Consulting services", "998221", "1,25,000.00"],
        ],
    )


class TraversalSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)
        self.chosen = self.base / "chosen"
        self.chosen.mkdir()
        self.outside = self.base / "secret_outside"
        self.outside.mkdir()
        _secret_invoice(self.outside / "invoice.docx")
        (self.outside / "SECRET_LEDGER.txt").write_text(
            "SECRET LEDGER OUTSIDE CONTENT", encoding="utf-8"
        )
        (self.chosen / "local_note.txt").write_text("local note only", encoding="utf-8")

    def _assert_outside_never_read(self, plan, result: dict, text: str) -> None:
        self.assertEqual([item.path.name for item in plan.items], ["local_note.txt"])
        self.assertTrue(plan.linked)
        linked = plan.linked[0]
        self.assertEqual(linked["path"], str(self.chosen / "linked_out"))
        blob = json.dumps(result, allow_nan=False)
        self.assertNotIn("SEC-2026-0042", blob)
        self.assertNotIn("SECRET OUTSIDE VENDOR", blob)
        self.assertNotIn("SECRET_LEDGER", blob)
        self.assertNotIn("SECRET LEDGER OUTSIDE CONTENT", blob)
        self.assertNotIn("125000", blob)
        self.assertNotIn(str(self.outside), blob)
        self.assertNotIn(str(self.outside), text)
        self.assertNotIn("SECRET", text)
        self.assertEqual(result["summary"]["files"], 1)
        self.assertEqual(result["summary"]["usable"], 0)
        self.assertEqual(result["summary"]["unreadable"], 1)
        self.assertEqual(result["summary"]["linked"], 1)
        self.assertFalse(result["truncated"])
        self.assertTrue(plan.items[0].path.parent == self.chosen)

    def test_junction_inside_chosen_folder_is_not_traversed_or_read(self) -> None:
        link = self.chosen / "linked_out"
        if not _make_junction(link, self.outside):
            self.skipTest("Directory junctions are not available here")
        self.addCleanup(_remove_link, link)

        plan = plan_folder([self.chosen])
        result = analyse(self.chosen)
        text = format_report(result)

        self._assert_outside_never_read(plan, result, text)
        self.assertIn("Linked items not opened", text)
        self.assertIn(str(link), text)
        # The outside originals were never touched.
        self.assertTrue((self.outside / "invoice.docx").exists())
        self.assertTrue((self.outside / "SECRET_LEDGER.txt").exists())

    def test_junction_loop_is_reported_and_does_not_repeat_files(self) -> None:
        link = self.chosen / "loop_back"
        if not _make_junction(link, self.chosen):
            self.skipTest("Directory junctions are not available here")
        self.addCleanup(_remove_link, link)

        plan = plan_folder([self.chosen])

        self.assertEqual([item.path.name for item in plan.items], ["local_note.txt"])
        self.assertEqual([entry["path"] for entry in plan.linked], [str(link)])
        self.assertEqual(plan.discovered, 1)
        self.assertFalse(plan.truncated)

    def test_directory_symlink_inside_chosen_folder_is_not_traversed(self) -> None:
        link = self.chosen / "linked_out"
        if not _make_symlink(link, self.outside, directory=True):
            self.skipTest("Creating directory symbolic links is not permitted here")
        self.addCleanup(_remove_link, link)

        plan = plan_folder([self.chosen])
        result = analyse(self.chosen)
        text = format_report(result)

        self._assert_outside_never_read(plan, result, text)

    def test_file_symlink_inside_chosen_folder_is_not_read(self) -> None:
        link = self.chosen / "innocent.txt"
        if not _make_symlink(link, self.outside / "SECRET_LEDGER.txt", directory=False):
            self.skipTest("Creating file symbolic links is not permitted here")
        self.addCleanup(_remove_link, link)

        plan = plan_folder([self.chosen])
        result = analyse(self.chosen)
        blob = json.dumps(result, allow_nan=False)

        self.assertNotIn("innocent.txt", [item.path.name for item in plan.items])
        self.assertNotIn("SECRET", blob)
        self.assertEqual(result["summary"]["files"], 1)
        self.assertEqual([entry["path"] for entry in plan.linked], [str(link)])

    def test_explicit_linked_file_is_not_read(self) -> None:
        link = self.chosen / "innocent.txt"
        if not _make_symlink(link, self.outside / "SECRET_LEDGER.txt", directory=False):
            self.skipTest("Creating file symbolic links is not permitted here")
        self.addCleanup(_remove_link, link)

        plan = plan_folder([link])

        self.assertEqual(plan.items, [])
        self.assertEqual([entry["path"] for entry in plan.linked], [str(link)])

    def test_resolved_path_must_stay_inside_the_folder_root(self) -> None:
        self.assertTrue(_is_inside(self.chosen / "nested" / "note.txt", self.chosen))
        self.assertFalse(_is_inside(self.outside / "SECRET_LEDGER.txt", self.chosen))
        self.assertFalse(_is_inside(self.base / "chosen_other" / "file.txt", self.chosen))

    def test_normal_nested_weird_and_deep_folders_still_work(self) -> None:
        emoji_dir = self.chosen / "nested" / "emoji_😀"
        cjk_dir = self.chosen / "nested" / "账本 2026"
        emoji_dir.mkdir(parents=True)
        cjk_dir.mkdir(parents=True)
        (emoji_dir / "data.txt").write_text("emoji folder", encoding="utf-8")
        (cjk_dir / "文件.txt").write_text("cjk folder", encoding="utf-8")
        deep = self.chosen / "deep"
        for level in range(45):
            deep = deep / f"d{level:02d}"
        deep.mkdir(parents=True)
        (deep / "bottom.txt").write_text("deep file", encoding="utf-8")
        (self.chosen / ".hidden.txt").write_text("ignored", encoding="utf-8")

        plan = plan_folder([self.chosen])
        names = {item.path.name for item in plan.items}

        self.assertEqual(names, {"local_note.txt", "data.txt", "文件.txt", "bottom.txt"})
        self.assertEqual(plan.discovered, 4)
        self.assertFalse(plan.truncated)
        self.assertFalse(plan.scan_truncated)
        self.assertEqual(plan.linked, [])

    def test_long_paths_still_work_when_the_os_allows_them(self) -> None:
        deep = self.chosen
        for level in range(45):
            deep = deep / f"long_segment_{level:02d}"
        try:
            deep.mkdir(parents=True)
            (deep / "bottom.txt").write_text("deep long path", encoding="utf-8")
        except OSError:
            self.skipTest("Long paths are not enabled on this machine")

        plan = plan_folder([self.chosen])

        names = {item.path.name for item in plan.items}
        self.assertIn("bottom.txt", names)
        self.assertIn("local_note.txt", names)
        self.assertFalse(plan.truncated)


class BoundedScanTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name)

    def test_default_limit_matches_the_import_cap(self) -> None:
        from apps.engine import dump

        self.assertEqual(canonical.MAX_FOLDER_FILES, 400)
        self.assertEqual(canonical.MAX_FOLDER_FILES, dump.MAX_FOLDER_FILES)

    def test_oversized_folder_is_bounded_and_reports_the_limit_truthfully(self) -> None:
        folder = self.base / "many"
        folder.mkdir()
        for index in range(7):
            (folder / f"note_{index}.txt").write_text("x", encoding="utf-8")

        with mock.patch.object(canonical, "MAX_FOLDER_FILES", 3):
            plan = plan_folder([folder])

        summary = plan.summary()
        self.assertEqual(len(plan.items), 3)
        self.assertEqual(summary["files"], 3)
        self.assertEqual(summary["discovered"], 7)
        self.assertEqual(summary["limit"], 3)
        self.assertTrue(summary["truncated"])
        self.assertFalse(summary["scan_truncated"])
        warnings = plan.warnings()
        self.assertTrue(any("7" in note and "3" in note for note in warnings), warnings)
        payload = report(plan)
        self.assertEqual(payload["summary"]["discovered"], 7)
        self.assertEqual(payload["summary"]["limit"], 3)
        self.assertTrue(payload["warnings"])

    def test_analysis_stays_useful_and_warns_when_the_file_limit_is_hit(self) -> None:
        folder = self.base / "mixed_many"
        folder.mkdir()
        invoice_docx(folder / "invoice.docx")
        for index in range(5):
            (folder / f"note_{index}.txt").write_text("junk", encoding="utf-8")

        result = analyse(folder, max_files=3)
        text = format_report(result)
        blob = json.dumps(result, allow_nan=False)

        summary = result["summary"]
        self.assertEqual(summary["files"], 3)
        self.assertEqual(summary["discovered"], 6)
        self.assertEqual(summary["limit"], 3)
        self.assertTrue(summary["truncated"])
        self.assertTrue(result["truncated"])
        self.assertTrue(any("6" in note and "3" in note for note in result["warnings"]))
        self.assertIn("3 of 6 files read", text)
        self.assertIn("limit 3", text)
        # The documents within the limit were still read and understood.
        self.assertEqual(result["traits"]["invoice_count"], 1)
        self.assertGreater(result["traits"]["turnover"], 0)
        self.assertTrue(result["questions"])
        self.assertEqual(result["months"], ["2026-07"])
        self.assertIn("note_0.txt", blob)
        self.assertTrue(any(item["path"].endswith("note_0.txt") for item in result["unreadable"]))

    def test_folder_entry_cap_stops_an_overlarge_scan_honestly(self) -> None:
        folder = self.base / "wide"
        folder.mkdir()
        for index in range(480):
            (folder / f"f{index:04d}.txt").write_text("", encoding="utf-8")

        with mock.patch.object(canonical, "MAX_SCAN_ENTRIES", 25):
            plan = plan_folder([folder])

        self.assertTrue(plan.scan_truncated)
        self.assertTrue(plan.truncated)
        self.assertLessEqual(len(plan.items), 25)
        self.assertTrue(any("too large to scan completely" in note for note in plan.warnings()))


class AnswerSanitizingTests(unittest.TestCase):
    def test_sanitize_answers_keeps_only_known_valid_answers(self) -> None:
        clean = sanitize_answers(
            {
                "scheme": " Composition ",
                "entity": "company",
                "cash": True,
                "unknown": "ignored",
                "registered": False,
            }
        )

        self.assertEqual(clean, {"scheme": "composition", "entity": "company", "cash": True})
        for bad in (None, [], "scheme", 3):
            self.assertEqual(sanitize_answers(bad), {})
        self.assertEqual(
            sanitize_answers(
                {
                    "scheme": "evil",
                    "entity": 123,
                    "cash": "yes",
                    "more": "x" * 1000,
                }
            ),
            {},
        )
        self.assertEqual(
            sanitize_answers({"scheme": float("nan"), "cash": float("nan")}),
            {},
        )
        self.assertEqual(sanitize_answers({"cash": 1}), {})

    def test_analysis_ignores_malformed_answers_and_stays_strict_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invoice_docx(Path(tmp) / "invoice.docx")

            baseline = analyse(tmp)
            malformed = analyse(
                tmp,
                answers={
                    "scheme": float("nan"),
                    "entity": ["company"],
                    "cash": float("inf"),
                    "junk": "x" * 50000,
                },
            )
            valid_with_junk = analyse(
                tmp,
                answers={
                    "scheme": "composition",
                    "entity": "unknown-choice",
                    "cash": "yes",
                    "junk": "x" * 50000,
                },
            )

        self.assertEqual(malformed["pack"]["key"], baseline["pack"]["key"])
        self.assertEqual(valid_with_junk["pack"]["key"], "micro_proprietor")
        json.dumps(malformed, allow_nan=False)
        json.dumps(valid_with_junk, allow_nan=False)
        self.assertNotIn("junk", json.dumps(malformed))
        self.assertNotIn("x" * 100, json.dumps(malformed))


if __name__ == "__main__":
    unittest.main()
