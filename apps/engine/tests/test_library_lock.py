"""The library lock: one writer, no permanent lockout after a crash.

The lock used to record only a pid and refuse to start while that pid was
alive. Windows reuses pids, so after a power cut an unrelated program holding
the number (``msedgewebview2`` on the reported machine) locked the accountant
out of their own books with a message claiming a window was open. These tests
pin the replacement: an exclusive OS handle the kernel drops when the holder
dies, plus metadata used for the message.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: A second process that takes the library lock and keeps it, like a running app.
#: It reports its own pid (a Windows venv launcher starts the real interpreter as
#: a child, so the pid Popen returns is not the process that holds the lock) and
#: then waits for the parent to say either "release" or nothing at all - the
#: latter is a crash: no release, no atexit, exactly like losing power.
HOLDER = textwrap.dedent(
    """
    import os, sys
    sys.path.insert(0, sys.argv[1])
    from apps.engine import library
    try:
        library.acquire_library_lock()
    except ValueError as exc:
        print("refused:" + str(exc).replace("\\n", " "), flush=True)
        raise SystemExit(3)
    print("ready %d" % os.getpid(), flush=True)
    command = sys.stdin.readline().strip()
    if command == "release":
        library.release_library_lock()
    sys.stdout.flush()
    os._exit(9) if command != "release" else None
    """
)


class LibraryLockTests(unittest.TestCase):
    def setUp(self) -> None:
        from apps.engine.db import reset_engine

        self._tmp = tempfile.TemporaryDirectory()
        self._original = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        reset_engine()
        self.addCleanup(self._restore)

    def _restore(self) -> None:
        from apps.engine import library
        from apps.engine.db import reset_engine

        reset_engine()
        library.release_library_lock()
        self._tmp.cleanup()
        if self._original is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._original

    # --- helpers -----------------------------------------------------------
    def _lock_path(self) -> Path:
        from apps.engine.library import LOCK_FILENAME, get_library_path, init_library

        init_library()
        return get_library_path() / LOCK_FILENAME

    def _start_holder(self) -> tuple[subprocess.Popen, int]:
        process = subprocess.Popen(
            [sys.executable, "-c", HOLDER, str(ROOT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self._stop, process)
        line = process.stdout.readline().strip()
        self.assertTrue(line.startswith("ready "), line)
        return process, int(line.split()[1])

    def _finish(self, process: subprocess.Popen, command: str) -> None:
        """Tell the holder to release or to die without releasing, then wait."""
        try:
            process.stdin.write(command + "\n")
            process.stdin.flush()
            process.stdin.close()
        except (OSError, ValueError):  # pragma: no cover - already gone
            pass
        process.wait(timeout=20)

    def _stop(self, process: subprocess.Popen) -> None:
        for stream in (process.stdin, process.stdout):
            try:
                if stream is not None:
                    stream.close()
            except OSError:  # pragma: no cover - defensive
                pass
        if process.poll() is None:
            process.kill()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:  # pragma: no cover - defensive
            pass

    def _sleeper(self) -> subprocess.Popen:
        """A live process that is not CA Unpacker and holds no lock."""
        process = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(20)"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.addCleanup(self._stop, process)
        return process

    # --- the three required cases -----------------------------------------
    def test_a_second_instance_is_refused_while_the_first_holds_the_library(self) -> None:
        from apps.engine import library
        from apps.engine.library import acquire_library_lock, get_library_path

        holder, holder_pid = self._start_holder()

        with self.assertRaises(ValueError) as caught:
            acquire_library_lock()

        message = str(caught.exception)
        self.assertIn("already using this folder", message)
        self.assertIn(str(get_library_path()), message)
        self.assertIn("Only one window can write at a time", message)
        # The refusal is true: it names the machine and the holder's process.
        self.assertIn(socket.gethostname(), message)
        self.assertIn(str(holder_pid), message)
        self.assertFalse(library._lock_held)
        self._finish(holder, "release")

    def test_a_killed_holder_is_reclaimed_on_the_next_start(self) -> None:
        from apps.engine import library
        from apps.engine.library import acquire_library_lock

        holder, holder_pid = self._start_holder()
        lock = self._lock_path()
        stale = json.loads(lock.read_text(encoding="utf-8"))
        self.assertEqual(stale["pid"], holder_pid)

        self._finish(holder, "crash")
        # The crashed run left its metadata behind; that is the reported state.
        self.assertTrue(lock.exists(), "the lock file should still be on disk")

        acquire_library_lock()

        self.assertTrue(library._lock_held)
        reclaimed = json.loads(lock.read_text(encoding="utf-8"))
        self.assertEqual(reclaimed["pid"], os.getpid())
        self.assertIsNotNone(reclaimed.get("start"))
        library.release_library_lock()

    def test_a_reused_pid_does_not_block_startup(self) -> None:
        """The exact reported failure: a live, unrelated process owns the number."""
        from apps.engine import library
        from apps.engine.library import acquire_library_lock

        stranger = self._sleeper()
        lock = self._lock_path()
        facts = library._process_facts(stranger.pid)
        self.assertTrue(facts["alive"], "the unrelated process must be alive")
        lock.write_text(
            json.dumps(
                {
                    "pid": stranger.pid,
                    "start": facts["start"],
                    "exe": facts["exe"],
                    "command": Path(str(facts["exe"] or "")).name,
                    "machine": socket.gethostname(),
                    "acquired_at": "08-12-2026 20:17",
                }
            ),
            encoding="utf-8",
        )

        acquire_library_lock()

        self.assertTrue(library._lock_held)
        self.assertEqual(json.loads(lock.read_text(encoding="utf-8"))["pid"], os.getpid())
        library.release_library_lock()

    # --- what the lock records --------------------------------------------
    def test_the_metadata_identifies_the_holder(self) -> None:
        from apps.engine import library
        from apps.engine.library import acquire_library_lock, get_library_path

        acquire_library_lock()
        try:
            data = json.loads(self._lock_path().read_text(encoding="utf-8"))
        finally:
            library.release_library_lock()
        mine = library._process_facts(os.getpid())
        self.assertEqual(data["app"], "CAUnpacker")
        self.assertEqual(data["pid"], os.getpid())
        self.assertEqual(data["start"], mine["start"])
        self.assertTrue(str(data["exe"]).endswith(Path(sys.executable).name))
        self.assertEqual(data["machine"], socket.gethostname())
        self.assertEqual(data["library"], str(get_library_path()))
        self.assertIn(data["os_lock"], {"windows-handle", "flock", "metadata-only"})
        self.assertRegex(data["acquired_at"], r"^\d{2}-\d{2}-\d{4} \d{2}:\d{2}$")

    def test_a_reused_number_is_not_mistaken_for_the_app(self) -> None:
        """Same pid, different start time or executable: not a live CA Unpacker."""
        from apps.engine import library

        stranger = self._sleeper()
        facts = library._process_facts(stranger.pid)
        mine = library._process_facts(os.getpid())
        self.assertIsNotNone(facts["start"])
        # The stranger's number, but with our executable recorded: identity is
        # the start time, so this is still not us.
        self.assertFalse(
            library._holder_is_live_app(
                {"pid": stranger.pid, "start": facts["start"] + 1, "exe": mine["exe"]}
            )
        )
        # The stranger's number with a foreign executable: not this app.
        self.assertFalse(
            library._holder_is_live_app(
                {
                    "pid": stranger.pid,
                    "start": facts["start"],
                    "exe": "C:/Windows/msedgewebview2.exe",
                }
            )
        )
        # A dead number is not a holder, whatever else it says.
        self.assertFalse(
            library._holder_is_live_app(
                {"pid": 999_999_999, "start": mine["start"], "exe": mine["exe"]}
            )
        )
        # Our own fingerprint is a live CA Unpacker.
        self.assertTrue(
            library._holder_is_live_app(
                {"pid": os.getpid(), "start": mine["start"], "exe": mine["exe"]}
            )
        )

    def test_the_message_for_a_foreign_program_does_not_claim_a_window(self) -> None:
        from apps.engine import library

        message = str(
            library._lock_message(
                {"command": "msedgewebview2.exe"}, Path(r"C:\Users\CA\CAUnpacker"), False, "busy"
            )
        )
        self.assertIn("msedgewebview2.exe", message)
        self.assertNotIn("CA Unpacker window is already using", message)
        self.assertIn(r"C:\Users\CA\CAUnpacker", message)

    def test_the_message_for_an_unwritable_folder_does_not_blame_a_window(self) -> None:
        from apps.engine import library

        message = str(
            library._lock_message({}, Path(r"C:\ReadOnly"), False, "denied")
        )
        self.assertIn("cannot write to its library folder", message)
        self.assertNotIn("window is already using", message)

    def test_two_threads_in_one_process_do_not_race_into_a_false_refusal(self) -> None:
        """The UI thread and an import worker both call this at startup."""
        import threading

        from apps.engine import library
        from apps.engine.library import acquire_library_lock

        errors: list[str] = []
        barrier = threading.Barrier(8)

        def worker() -> None:
            barrier.wait()
            try:
                acquire_library_lock()
            except ValueError as exc:  # would be "another window": itself
                errors.append(str(exc))

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=20)

        self.assertEqual(errors, [])
        self.assertTrue(library._lock_held)
        library.release_library_lock()

    # --- safety ------------------------------------------------------------
    def test_reclaiming_never_touches_library_data(self) -> None:
        from apps.engine import library
        from apps.engine.library import acquire_library_lock, get_library_path, init_library

        root = init_library()
        (root / "app.db").write_bytes(b"the books")
        (root / "files").mkdir(exist_ok=True)
        (root / "files" / "scan.pdf").write_bytes(b"a client document")
        (root / "packs").mkdir(exist_ok=True)
        (root / "packs" / "Jul 2026").mkdir(exist_ok=True)
        (root / "packs" / "Jul 2026" / "Bank.xlsx").write_bytes(b"a pack")
        # A lock left by a crashed run whose pid no longer exists.
        (root / library.LOCK_FILENAME).write_text(
            json.dumps({"pid": 999_999_999, "start": 1, "exe": "CAUnpacker.exe"}),
            encoding="utf-8",
        )

        acquire_library_lock()
        library.release_library_lock()

        self.assertEqual((root / "app.db").read_bytes(), b"the books")
        self.assertEqual((root / "files" / "scan.pdf").read_bytes(), b"a client document")
        self.assertEqual(
            (root / "packs" / "Jul 2026" / "Bank.xlsx").read_bytes(), b"a pack"
        )
        self.assertTrue((root / "files").is_dir())
        self.assertTrue((root / "packs").is_dir())
        self.assertEqual(sorted(p.name for p in get_library_path().iterdir()),
                         ["app.db", "files", "packs"])

    def test_release_removes_the_lock_file(self) -> None:
        from apps.engine import library
        from apps.engine.library import acquire_library_lock

        acquire_library_lock()
        lock = self._lock_path()
        self.assertTrue(lock.exists())
        library.release_library_lock()
        self.assertFalse(lock.exists())
        self.assertFalse(library._lock_held)

    def test_two_instances_started_together_leave_exactly_one_winner(self) -> None:
        first = subprocess.Popen(
            [sys.executable, "-c", HOLDER, str(ROOT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        second = subprocess.Popen(
            [sys.executable, "-c", HOLDER, str(ROOT)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self._stop, first)
        self.addCleanup(self._stop, second)
        outcomes = sorted(
            [
                first.stdout.readline().strip().split(":", 1)[0].split()[0],
                second.stdout.readline().strip().split(":", 1)[0].split()[0],
            ]
        )
        self.assertEqual(outcomes, ["ready", "refused"])
        # Whichever won owns the folder until it lets go.
        for process in (first, second):
            try:
                process.stdin.write("release\n")
                process.stdin.flush()
                process.stdin.close()
            except (OSError, ValueError):  # pragma: no cover - the loser already exited
                pass
        for process in (first, second):
            process.wait(timeout=20)


if __name__ == "__main__":
    unittest.main()
