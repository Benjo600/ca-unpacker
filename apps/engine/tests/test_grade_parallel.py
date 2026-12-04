"""One slow shard must not stop the grading batch, and must not linger.

A shard that misses its timeout used to raise straight out of the worker thread
and kill the whole batch: the remaining queued shards were never graded, and
the machine was left to grind on nothing.  Now the timeout is caught, the
whole process tree is killed (``corpus_run`` spawns worker children of its
own), and the batch moves on to the next shard.
"""

from __future__ import annotations

import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from grade_parallel import _run_with_timeout

SLEEPER = [sys.executable, "-c", "import time; time.sleep(30); print('late')"]


class RunWithTimeoutTests(unittest.TestCase):
    def test_a_normal_command_returns_its_code_and_output(self) -> None:
        code, out, _err = _run_with_timeout(
            [sys.executable, "-c", "print('shard done')"], 60.0, ROOT
        )

        self.assertEqual(code, 0)
        self.assertIn("shard done", out)

    def test_a_failed_command_reports_its_code(self) -> None:
        code, _out, _err = _run_with_timeout(
            [sys.executable, "-c", "raise SystemExit(3)"], 60.0, ROOT
        )

        self.assertEqual(code, 3)

    def test_a_hung_command_is_killed_and_reports_timeout(self) -> None:
        started = time.perf_counter()
        code, _out, _err = _run_with_timeout(SLEEPER, 1.0, ROOT)
        elapsed = time.perf_counter() - started

        self.assertEqual(code, 124)
        self.assertLess(elapsed, 30.0, "the timeout was not enforced")

    def test_a_hung_command_leaves_no_orphans_behind(self) -> None:
        # The killer must reach the child's own children: this command spawns a
        # sleeper that would outlive the batch if only the parent were killed.
        command = [
            sys.executable,
            "-c",
            "import subprocess, sys\n"
            "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'])\n"
            "import time; time.sleep(120)",
        ]
        code, _out, _err = _run_with_timeout(command, 1.0, ROOT)

        self.assertEqual(code, 124)
        listing = subprocess.run(
            [
                "powershell", "-NoProfile", "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" "
                "| ForEach-Object { $_.CommandLine }",
            ],
            capture_output=True,
            text=True,
            timeout=60.0,
        )
        self.assertNotIn("time.sleep(120)", (listing.stdout or "").replace("\r", ""))


if __name__ == "__main__":
    unittest.main()
