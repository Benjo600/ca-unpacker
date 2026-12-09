"""The checkpoint publisher must make backup automatic, verifiable and safe.

Each test runs against a throwaway repository with a real bare remote, so the
git behaviour under test is the behaviour that will run on the real one.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import publish_checkpoint as publisher  # noqa: E402


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True)
    if proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc.stdout.strip()


def _snapshot(**overrides) -> dict:
    base = {
        "documents_graded": 200,
        "passed": 200,
        "failed": 0,
        "failure_paths": [],
        "shards_graded": 2,
        "last_completed_shard": "shard-000001",
        "next_shard": "shard-000002",
        "shards_complete": 10,
        "pending_shards": 8,
        "pending_documents": 800,
        "coverage": 0.2,
        "fresh_results": 0,
        "consistent": True,
        "baseline_documents": 200,
    }
    base.update(overrides)
    return base


class PublisherTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.repo = base / "repo"
        self.remote = base / "remote.git"
        self.repo.mkdir()
        subprocess.run(["git", "init", "--bare", "-q", str(self.remote)], check=True)
        _git(self.repo, "init", "-q")
        _git(self.repo, "config", "user.email", "test@example.com")
        _git(self.repo, "config", "user.name", "Test")
        _git(self.repo, "checkout", "-q", "-b", "darshan-branch")
        (self.repo / "start-log.txt").write_text("colleague log\n", encoding="utf-8")
        (self.repo / "ANTARDOC_TESTING_CHECKPOINT.json").write_text("{}\n", encoding="utf-8")
        (self.repo / "ANTARDOC_TESTING_HANDOVER.md").write_text("# handover\n\n", encoding="utf-8")
        _git(self.repo, "add", "start-log.txt", "ANTARDOC_TESTING_CHECKPOINT.json", "ANTARDOC_TESTING_HANDOVER.md")
        _git(self.repo, "commit", "-q", "-m", "initial")
        _git(self.repo, "remote", "add", "origin", str(self.remote))
        _git(self.repo, "push", "-q", "-u", "origin", "darshan-branch")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_checkpoint(self) -> None:
        snapshot = _snapshot()
        data = publisher.build_checkpoint({}, snapshot, Path(self._tmp.name), datetime.now())
        (self.repo / "ANTARDOC_TESTING_CHECKPOINT.json").write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8"
        )
        (self.repo / "ANTARDOC_TESTING_HANDOVER.md").write_text(
            "# handover\n\n" + publisher.live_block(snapshot, datetime.now()) + "\n", encoding="utf-8"
        )

    def remote_sha(self) -> str:
        out = _git(self.repo, "ls-remote", "origin", "refs/heads/darshan-branch")
        return out.split()[0]

    def local_sha(self) -> str:
        return _git(self.repo, "rev-parse", "HEAD")


class NormalPublishTests(PublisherTestCase):
    def test_a_commit_is_pushed_and_the_remote_sha_verified(self) -> None:
        self.write_checkpoint()
        result = publisher.git_publish(_snapshot(), cwd=self.repo)

        self.assertTrue(result["verified"], result)
        self.assertEqual(result["local_sha"], self.remote_sha())
        self.assertEqual(self.local_sha(), self.remote_sha())

    def test_only_the_checkpoint_documents_enter_the_commit(self) -> None:
        (self.repo / "start-log.txt").write_text("colleague log changed\n", encoding="utf-8")
        (self.repo / "colleague_notes.py").write_text("print('mine')\n", encoding="utf-8")
        self.write_checkpoint()

        result = publisher.git_publish(_snapshot(), cwd=self.repo)
        self.assertTrue(result["verified"], result)

        changed = _git(self.repo, "show", "--name-only", "--pretty=format:", "HEAD").splitlines()
        self.assertEqual(sorted(filter(None, changed)), [
            "ANTARDOC_TESTING_CHECKPOINT.json",
            "ANTARDOC_TESTING_HANDOVER.md",
        ])
        status = _git(self.repo, "status", "--porcelain")
        self.assertIn("start-log.txt", status, "the colleague's file must stay uncommitted")
        self.assertIn("colleague_notes.py", status, "untracked work must be left alone")

    def test_publishing_twice_does_not_create_a_second_commit(self) -> None:
        self.write_checkpoint()
        publisher.git_publish(_snapshot(), cwd=self.repo)
        first = self.local_sha()

        again = publisher.git_publish(_snapshot(), cwd=self.repo)
        self.assertTrue(again["verified"], again)
        self.assertFalse(again["committed"], "nothing changed, so nothing may be committed")
        self.assertEqual(self.local_sha(), first)


class FailureTests(PublisherTestCase):
    def test_a_failed_push_keeps_the_local_commit_and_records_the_error(self) -> None:
        self.write_checkpoint()
        _git(self.repo, "remote", "set-url", "origin", str(Path(self._tmp.name) / "missing.git"))

        result = publisher.git_publish(_snapshot(), cwd=self.repo, retries=2)

        self.assertFalse(result["verified"])
        self.assertTrue(result["committed"], "the local commit must survive a failed push")
        self.assertTrue(result["error"])
        self.assertGreaterEqual(result["attempts"], 2)

    def test_retry_after_connectivity_returns_pushes_the_existing_commit(self) -> None:
        self.write_checkpoint()
        _git(self.repo, "remote", "set-url", "origin", str(Path(self._tmp.name) / "missing.git"))
        failed = publisher.git_publish(_snapshot(), cwd=self.repo, retries=1)
        self.assertFalse(failed["verified"])
        committed_sha = self.local_sha()

        _git(self.repo, "remote", "set-url", "origin", str(self.remote))
        recovered = publisher.git_publish(_snapshot(), cwd=self.repo, retries=2)

        self.assertTrue(recovered["verified"], recovered)
        self.assertFalse(recovered["committed"], "the retry must reuse the existing commit")
        self.assertEqual(self.local_sha(), committed_sha)
        self.assertEqual(self.remote_sha(), committed_sha)

    def test_a_diverged_remote_is_reported_and_never_forced(self) -> None:
        # Someone else pushes to the branch first.
        other = Path(self._tmp.name) / "other"
        subprocess.run(["git", "clone", "-q", str(self.remote), str(other)], check=True)
        _git(other, "config", "user.email", "other@example.com")
        _git(other, "config", "user.name", "Other")
        _git(other, "checkout", "-q", "-B", "darshan-branch", "origin/darshan-branch")
        (other / "their-file.txt").write_text("theirs\n", encoding="utf-8")
        _git(other, "add", "their-file.txt")
        _git(other, "commit", "-q", "-m", "their work")
        _git(other, "push", "-q", "origin", "darshan-branch")
        remote_before = self.remote_sha()

        self.write_checkpoint()
        result = publisher.git_publish(_snapshot(), cwd=self.repo, retries=1)

        self.assertFalse(result["verified"])
        self.assertEqual(self.remote_sha(), remote_before, "remote history must be untouched")
        self.assertTrue(result["error"])

    def test_publishing_from_main_is_refused(self) -> None:
        _git(self.repo, "checkout", "-q", "-b", "main")
        self.write_checkpoint()

        result = publisher.git_publish(_snapshot(), cwd=self.repo)

        self.assertFalse(result["verified"])
        self.assertIn("authorised", result["error"])


class ValidationTests(PublisherTestCase):
    def _root(self) -> Path:
        root = Path(self._tmp.name) / "factory"
        (root / "08_REGRESSION").mkdir(parents=True)
        (root / "07_RESULTS").mkdir(parents=True)
        (root / "02_GENERATED_DOCUMENTS").mkdir(parents=True)
        return root

    def _write_results(self, root: Path, rows: int = 100, failures: int = 0) -> None:
        header = "path,result\n"
        body = "".join(
            f"doc{index}.png,{'fail' if index < failures else 'pass'}\n" for index in range(rows)
        )
        (root / "08_REGRESSION" / "shard-000000.csv").write_text(header + body, encoding="utf-8")
        (root / "08_REGRESSION" / "baseline.json").write_text(
            json.dumps({"documents": rows, "pass": rows - failures, "fail": failures}),
            encoding="utf-8",
        )
        for index in range(2):
            shard = root / "02_GENERATED_DOCUMENTS" / f"shard-{index:06d}"
            shard.mkdir()
            (shard / "_factory.json").write_text("{}", encoding="utf-8")

    def test_counts_reconcile_from_the_result_files(self) -> None:
        root = self._root()
        self._write_results(root, rows=100, failures=1)
        snapshot = publisher.measure(root)
        self.assertTrue(snapshot["consistent"])
        self.assertEqual(snapshot["documents_graded"], 100)
        self.assertEqual(snapshot["failed"], 1)
        self.assertEqual(snapshot["next_shard"], "shard-000001")

    def test_a_stale_baseline_is_refused(self) -> None:
        root = self._root()
        self._write_results(root, rows=100, failures=0)
        (root / "08_REGRESSION" / "baseline.json").write_text(
            json.dumps({"documents": 50, "pass": 50, "fail": 0}), encoding="utf-8"
        )
        snapshot = publisher.measure(root)
        self.assertFalse(snapshot["consistent"])

    def test_unfolded_results_are_refused(self) -> None:
        root = self._root()
        self._write_results(root, rows=100)
        (root / "07_RESULTS" / "shard-000002.csv").write_text("path,result\na,pass\n", encoding="utf-8")
        snapshot = publisher.measure(root)
        self.assertEqual(snapshot["fresh_results"], 1)

    def test_a_stale_handover_block_fails_validation(self) -> None:
        root = self._root()
        self._write_results(root, rows=100)
        snapshot = publisher.measure(root)
        (self.repo / "ANTARDOC_TESTING_CHECKPOINT.json").write_text(
            json.dumps(publisher.build_checkpoint({}, snapshot, root, datetime.now()), indent=2),
            encoding="utf-8",
        )
        (self.repo / "ANTARDOC_TESTING_HANDOVER.md").write_text("# handover\n\nstale\n", encoding="utf-8")
        problems = publisher.validate(snapshot, root, self.repo)
        self.assertTrue(any("handover" in problem for problem in problems), problems)

    def test_atomic_write_leaves_no_partial_file(self) -> None:
        target = Path(self._tmp.name) / "nested" / "file.json"
        publisher._write_atomic(target, "{\"a\": 1}\n")
        self.assertEqual(target.read_text(encoding="utf-8"), "{\"a\": 1}\n")
        leftovers = list(target.parent.glob(".file.json.*.tmp"))
        self.assertEqual(leftovers, [])

    def test_the_status_file_separates_saved_committed_pushed_and_verified(self) -> None:
        root = self._root()
        self._write_results(root, rows=100)
        snapshot = publisher.measure(root)
        now = datetime.now()
        failed = {
            "branch": "darshan-branch",
            "local_sha": "a" * 40,
            "remote_sha": None,
            "committed": True,
            "pushed": False,
            "verified": False,
            "error": "could not read from remote repository",
            "attempts": 3,
        }
        path = publisher.write_status(root, snapshot, failed, now, waiting=8)
        status = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(status["saved_locally"])
        self.assertTrue(status["committed"])
        self.assertFalse(status["pushed"])
        self.assertFalse(status["remote_verified"])
        self.assertEqual(status["batches_awaiting_backup"], 8)
        self.assertIn("could not read", status["last_push_error"])
        self.assertIsNone(status["last_successful_push"])

        verified = dict(failed, pushed=True, verified=True, remote_sha="a" * 40, error=None)
        path = publisher.write_status(root, snapshot, verified, now, waiting=0)
        status = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(status["remote_verified"])
        self.assertEqual(status["batches_awaiting_backup"], 0)
        self.assertTrue(status["last_successful_push"])


if __name__ == "__main__":
    unittest.main()
