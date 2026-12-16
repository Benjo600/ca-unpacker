"""Supervisor failure modes on disposable repositories (stub agents only)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.supervisor import _alive

ROOT = Path(__file__).resolve().parents[3]
SUPERVISOR = ROOT / "scripts" / "supervisor.py"


def _git(repo: Path, *args: str) -> str:
    run = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    return run.stdout.strip() if run.returncode == 0 else ""


class SupervisorTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.repo = self.base / "repo"
        self.remote = self.base / "remote.git"
        self.repo.mkdir()
        self.remote.mkdir()
        _git(self.remote, "init", "--bare", "-q")
        _git(self.repo, "init", "-q")
        _git(self.repo, "config", "user.email", "test@example.invalid")
        _git(self.repo, "config", "user.name", "Supervisor Test")
        (self.repo / "README.md").write_text("stub", encoding="utf-8")
        _git(self.repo, "add", "README.md")
        _git(self.repo, "commit", "-qm", "init")
        _git(self.repo, "branch", "-M", "darshan-branch")
        _git(self.repo, "remote", "add", "origin", str(self.remote))
        _git(self.repo, "push", "-q", "-u", "origin", "darshan-branch")
        self.queue = self.repo / "queue.json"
        self.state = self.repo / "state.json"
        self._queue()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _queue(self, **extra) -> None:
        data = {
            "branch": "darshan-branch",
            "pending": [{"id": "t1", "task": "make a change", "status": "pending"}],
        }
        data.update(extra)
        self.queue.write_text(json.dumps(data), encoding="utf-8")

    def _stub(self, body: str) -> Path:
        path = self.base / "stub.py"
        path.write_text(body, encoding="utf-8")
        return path

    def _run(self, stub: Path, timeout: int = 60, extra: list[str] | None = None):
        command = [
            sys.executable, str(SUPERVISOR), "--queue", str(self.queue),
            "--repo", str(self.repo), "--state", str(self.state),
            "--agent-cmd", f'"{sys.executable}" "{stub}"',
            "--task-timeout", str(timeout), "--once",
        ] + (extra or [])
        return subprocess.run(command, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=300)

    def _commit_stub(self) -> Path:
        return self._stub(
            "import subprocess, sys\n"
            "open('work.txt','w').write('done')\n"
            "subprocess.run(['git','add','work.txt'])\n"
            "subprocess.run(['git','commit','-m','work'])\n"
            "subprocess.run(['git','push','origin','darshan-branch'])\n"
        )

    def _queue_data(self) -> dict:
        return json.loads(self.queue.read_text(encoding="utf-8"))

    def test_a_task_is_done_only_after_a_verified_push(self) -> None:
        result = self._run(self._commit_stub())
        data = self._queue_data()
        self.assertEqual(data["pending"][0]["status"], "done", result.stdout + result.stderr)
        self.assertEqual(_git(self.remote, "rev-parse", "darshan-branch"),
                         _git(self.repo, "rev-parse", "HEAD"))
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertTrue(state["heartbeat"])
        self.assertFalse(self.state.with_suffix(".lock").exists())

    def test_an_agent_that_never_commits_is_retried_then_blocked(self) -> None:
        stub = self._stub("print('no work')\n")
        self._run(stub, extra=["--max-attempts", "1"])
        data = self._queue_data()
        self.assertEqual(data["pending"][0]["status"], "blocked")
        log = (self.repo / "queue.log").read_text(encoding="utf-8").splitlines()
        records = [json.loads(line) for line in log if '"id": "t1"' in line]
        self.assertEqual(len(records), 3, "expected one run plus two continuation attempts")

    def test_a_live_lock_refuses_a_second_supervisor(self) -> None:
        lock = self.state.with_suffix(".lock")
        lock.write_text(str(os.getpid()), encoding="utf-8")
        result = self._run(self._commit_stub())
        self.assertEqual(result.returncode, 2)
        self.assertIn("another supervisor", result.stdout)
        lock.unlink()

    def test_a_timeout_kills_the_whole_process_tree(self) -> None:
        pid_file = self.base / "grandchild.pid"
        stub = self._stub(
            "import subprocess, sys, time\n"
            f"child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])\n"
            f"open(r'{pid_file}','w').write(str(child.pid))\n"
            "time.sleep(300)\n"
        )
        self._run(stub, timeout=2, extra=["--max-attempts", "1"])
        started = time.time()
        while time.time() - started < 15:
            if pid_file.is_file():
                pid = int(pid_file.read_text(encoding="utf-8"))
                if not _alive(pid):
                    return
            time.sleep(0.5)
        self.fail("the grandchild process survived the timeout")

    def test_a_branch_other_than_the_queue_branch_is_refused(self) -> None:
        _git(self.repo, "checkout", "-qb", "wrong-branch")
        self._run(self._commit_stub())
        data = self._queue_data()
        self.assertNotEqual(data["pending"][0]["status"], "done")
        log = (self.repo / "queue.log").read_text(encoding="utf-8")
        self.assertIn("branch_refused", log)

    def test_a_fresh_empty_lock_is_treated_as_held(self) -> None:
        lock = self.state.with_suffix(".lock")
        lock.write_text("", encoding="utf-8")
        result = self._run(self._commit_stub())
        self.assertEqual(result.returncode, 2)
        self.assertNotEqual(self._queue_data()["pending"][0]["status"], "done")

    def test_a_corrupt_queue_is_set_aside_not_crashed(self) -> None:
        self.queue.write_text("{not json", encoding="utf-8")
        result = self._run(self._commit_stub())
        self.assertEqual(result.returncode, 3)
        self.assertTrue(list(self.repo.glob("queue.json.corrupt-*")))

    def test_a_stale_run_is_recovered(self) -> None:
        self.state.write_text(json.dumps({
            "heartbeat": "2026-01-01T00:00:00Z",
            "attempts": {},
            "running": {"t1": {"pid": 999999, "started": "2026-01-01T00:00:00Z"}},
        }), encoding="utf-8")
        self._run(self._commit_stub())
        state = json.loads(self.state.read_text(encoding="utf-8"))
        self.assertEqual(state.get("recovered", [])[0]["id"], "t1")
        self.assertEqual(self._queue_data()["pending"][0]["status"], "done")


if __name__ == "__main__":
    unittest.main()


class ProcessLivenessTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows process handles")
    def test_windows_probe_never_sends_a_signal(self) -> None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            with patch("scripts.supervisor.os.kill", side_effect=AssertionError("unsafe probe")):
                self.assertTrue(_alive(child.pid))
        finally:
            child.terminate()
            child.wait(timeout=10)
        with patch("scripts.supervisor.os.kill", side_effect=AssertionError("unsafe probe")):
            self.assertFalse(_alive(child.pid))
