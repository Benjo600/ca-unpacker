"""Tests for merging fresh and archived grade results into one honest total."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from factory_report import load_all_rows, load_rows  # noqa: E402

COLUMNS = ["path", "file", "family", "expected_kind", "result", "detail"]


def _write_csv(directory: Path, name: str, rows: list[dict]) -> None:
    import csv

    directory.mkdir(parents=True, exist_ok=True)
    with (directory / name).open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


class LoadAllRowsTests(unittest.TestCase):
    def _root(self) -> tempfile.TemporaryDirectory:
        return tempfile.TemporaryDirectory(prefix="factory-report-")

    def _row(self, path: str, family: str = "banks", result: str = "pass") -> dict:
        return {
            "path": path,
            "file": Path(path).name,
            "family": family,
            "expected_kind": "bank",
            "result": result,
            "detail": "",
        }

    def test_archive_rows_count_when_not_regraded(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            _write_csv(root / "08_REGRESSION", "shard-000000.csv", [self._row("docs/banks/a.pdf")])
            merged = load_all_rows(root)
            self.assertEqual(len(merged), 1)
            self.assertEqual(merged[0]["shard"], "shard-000000")

    def test_fresh_grade_wins_over_archived_one(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            _write_csv(root / "08_REGRESSION", "shard-000000.csv", [self._row("docs/banks/a.pdf")])
            _write_csv(root / "07_RESULTS", "shard-000000.csv", [self._row("docs/banks/a.pdf")])
            merged = load_all_rows(root)
            self.assertEqual(len(merged), 1)

    def test_distinct_shards_are_all_counted(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            _write_csv(root / "08_REGRESSION", "shard-000000.csv", [self._row("docs/banks/a.pdf")])
            _write_csv(root / "07_RESULTS", "shard-000005.csv", [self._row("docs/banks/b.pdf")])
            merged = load_all_rows(root)
            self.assertEqual(sorted(row["shard"] for row in merged), ["shard-000000", "shard-000005"])

    def test_duplicate_document_within_one_shard_is_collapsed(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            _write_csv(
                root / "07_RESULTS",
                "shard-000000.csv",
                [self._row("docs/banks/a.pdf"), self._row("docs/banks/a.pdf")],
            )
            self.assertEqual(len(load_all_rows(root)), 1)

    def test_empty_folders_return_nothing(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            self.assertEqual(load_all_rows(root), [])


class LoadRowsTests(unittest.TestCase):
    def _root(self) -> tempfile.TemporaryDirectory:
        return tempfile.TemporaryDirectory(prefix="factory-report-")

    def test_shard_tag_and_csv_only(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            _write_csv(root, "shard-000009.csv", [{"path": "docs/banks/z.pdf", "file": "z.pdf", "family": "banks", "expected_kind": "bank", "result": "pass", "detail": ""}])
            (root / "notes.txt").write_text("not a result", encoding="utf-8")
            rows = load_rows(root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["shard"], "shard-000009")


if __name__ == "__main__":
    unittest.main()
