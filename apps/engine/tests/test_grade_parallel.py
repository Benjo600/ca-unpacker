"""Tests for the concurrent shard grader's shard selection."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from grade_parallel import _pending  # noqa: E402
from tools.docfactory.plan import plan, shard_dir  # noqa: E402
from tools.docfactory.state import marker_path  # noqa: E402


class PendingSelectionTests(unittest.TestCase):
    def _root(self) -> tempfile.TemporaryDirectory:
        return tempfile.TemporaryDirectory(prefix="grade-parallel-")

    def test_only_generated_and_ungraded_shards_are_chosen(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            specs = plan(400, shard_size=100, seed=2026)
            results = root / "07_RESULTS"
            results.mkdir()
            archive = root / "08_REGRESSION"
            archive.mkdir()
            for spec in specs[:2]:
                directory = shard_dir(root, spec)
                directory.mkdir(parents=True)
                marker_path(directory).write_text("{}", encoding="utf-8")
            directory = shard_dir(root, specs[2])
            directory.mkdir(parents=True)
            marker_path(directory).write_text("{}", encoding="utf-8")
            (results / f"{specs[2].name}.csv").write_text("x", encoding="utf-8")
            # A shard graded long ago lives in the archive, not in results;
            # it must not be picked again either.
            directory = shard_dir(root, specs[3])
            directory.mkdir(parents=True)
            marker_path(directory).write_text("{}", encoding="utf-8")
            (archive / f"{specs[3].name}.csv").write_text("x", encoding="utf-8")

            pending = _pending(root, 400, 100, 2026, 0)
            self.assertEqual([path.name for path in pending], [specs[0].name, specs[1].name])

    def test_offset_and_limit_walk_the_pending_list(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            specs = plan(500, shard_size=100, seed=2026)
            for spec in specs[:4]:
                directory = shard_dir(root, spec)
                directory.mkdir(parents=True)
                marker_path(directory).write_text("{}", encoding="utf-8")

            pending = [path.name for path in _pending(root, 500, 100, 2026, 0)]
            self.assertEqual(pending, [spec.name for spec in specs[:4]])

            offset = [path.name for path in _pending(root, 500, 100, 2026, 0, offset=1)]
            self.assertEqual(offset, [spec.name for spec in specs[1:4]])

            window = [path.name for path in _pending(root, 500, 100, 2026, 2, offset=1)]
            self.assertEqual(window, [spec.name for spec in specs[1:3]])

    def test_ungenerated_shards_are_ignored(self) -> None:
        with self._root() as tmp:
            root = Path(tmp)
            plan(300, shard_size=100, seed=2026)  # nothing generated at all
            self.assertEqual(_pending(root, 300, 100, 2026, 0), [])


if __name__ == "__main__":
    unittest.main()
