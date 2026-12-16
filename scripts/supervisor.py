"""Durable supervisor for the approved security queue.

One instance only (lock + heartbeat). Claims one task, runs an agent command with
a hard timeout and process-tree kill, retries an agent that ends without a
commit, and marks a task done only when the branch's pushed remote equals local
HEAD.

Design limits, stated honestly: this has been exercised with stub agents and
disposable repositories only. Registering it with Windows Task Scheduler is
prepared but not enabled; unattended execution on the real queue needs the
review and acceptance run described in docs/AUTONOMY-SUPERVISOR.md.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

SENSITIVE = {"migrate-real-library", "delete-customer-data", "deploy-production"}


def _iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save(path: Path, data: dict) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(temp, path)


def _git(repo: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", *args], cwd=str(repo), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60,
    )
    return run.stdout.strip() if run.returncode == 0 else ""


def _alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # Signal 0 maps to a console interrupt on Windows; only query the process.
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        kernel32.WaitForSingleObject.restype = wintypes.DWORD
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        kernel32.CloseHandle.restype = wintypes.BOOL
        handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return ctypes.get_last_error() != 87  # Invalid PID means absent.
        try:
            return kernel32.WaitForSingleObject(handle, 0) != 0  # WAIT_OBJECT_0
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def _kill_tree(pid: int) -> None:
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)],
                       capture_output=True, timeout=60)
    else:
        try:
            os.killpg(os.getpgid(pid), 9)
        except OSError:
            pass


def _log(path: Path, record: dict) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


class Supervisor:
    def __init__(self, args) -> None:
        self.queue_path = Path(args.queue).resolve()
        self.repo = Path(args.repo).resolve()
        self.state_path = Path(args.state).resolve()
        self.log_path = self.queue_path.with_suffix(".log")
        self.agent = [
            token[1:-1] if len(token) >= 2 and token[0] == token[-1] == '"' else token
            for token in shlex.split(args.agent_cmd, posix=(sys.platform != "win32"))
        ]
        self.timeout = args.task_timeout
        self.max_attempts = args.max_attempts
        self.idle_minutes = args.idle_minutes
        self.once = args.once

    # -- durable state -----------------------------------------------------
    def state(self) -> dict:
        try:
            return _load(self.state_path)
        except (OSError, ValueError):
            return {"heartbeat": "", "attempts": {}, "running": {}}

    def save_state(self, data: dict) -> None:
        data["heartbeat"] = _iso()
        _save(self.state_path, data)

    def recover_stale(self, data: dict) -> None:
        running = data.get("running") or {}
        for task_id, entry in list(running.items()):
            pid = int(entry.get("pid") or 0)
            if pid and _alive(pid):
                continue  # a live run owns it
            data.setdefault("recovered", []).append(
                {"id": task_id, "at": _iso(), "reason": "stale run"}
            )
            running.pop(task_id, None)
        data["running"] = running

    # -- queue -------------------------------------------------------------
    def queue(self) -> dict | None:
        try:
            return _load(self.queue_path)
        except ValueError:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            corrupt = self.queue_path.with_name(self.queue_path.name + f".corrupt-{stamp}")
            os.replace(self.queue_path, corrupt)
            _log(self.log_path, {"at": _iso(), "event": "queue_corrupt", "moved_to": corrupt.name})
            return None

    def pick(self, queue: dict, state: dict) -> dict | None:
        now = time.time()
        for task in queue.get("pending", []):
            if task.get("status") not in {"pending", "in_progress"}:
                continue
            if task.get("requires_approval") or task.get("id") in SENSITIVE:
                continue
            attempt = state.get("attempts", {}).get(task["id"], {})
            if float(attempt.get("next_at") or 0) > now:
                continue
            if int(attempt.get("count") or 0) >= self.max_attempts:
                task["status"] = "blocked"
                task["blocked_reason"] = "attempt limit reached"
                _save(self.queue_path, queue)
                continue
            return task
        return None

    # -- agent -------------------------------------------------------------
    def run_agent(self, prompt: str) -> tuple[int, str]:
        command = list(self.agent) + [prompt]
        child = subprocess.Popen(
            command, cwd=str(self.repo), stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
        )
        try:
            output, _ = child.communicate(timeout=self.timeout)
            return child.returncode or 0, (output or "")[-2000:]
        except subprocess.TimeoutExpired:
            _kill_tree(child.pid)
            try:
                child.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                pass
            return 124, "timed out; process tree terminated"

    def prompt(self, task: dict, branch: str, continuation: bool) -> str:
        if continuation:
            return (
                "Continue the current task and finish it now: run the targeted "
                "tests, then the full regression suite, then commit and push to "
                f"{branch}. Do not start a different task. Task: {task['task']}"
            )
        return (
            f"Work only on branch {branch}. Task: {task['task']}. Follow "
            "AGENTS.md, add tests, run targeted tests then full regression, "
            "commit and push only to this branch. Never push to main. Never "
            "migrate or delete real customer data. If tests fail, fix or stop "
            "and explain."
        )

    # -- one task ----------------------------------------------------------
    def run_task(self, queue: dict, state: dict, task: dict) -> bool:
        branch = _git(self.repo, "rev-parse", "--abbrev-ref", "HEAD")
        expected = queue.get("branch", "darshan-branch")
        if branch != expected or branch == "main":
            _log(self.log_path, {"at": _iso(), "id": task["id"], "event": "branch_refused",
                                 "branch": branch})
            return False
        before = _git(self.repo, "rev-parse", "HEAD")
        task["status"] = "in_progress"
        task["started_at"] = _iso()
        _save(self.queue_path, queue)
        state.setdefault("running", {})[task["id"]] = {
            "pid": os.getpid(), "started": _iso(),
        }
        self.save_state(state)

        attempt_no = int(state.setdefault("attempts", {}).get(task["id"], {}).get("count") or 0) + 1
        attempt = state["attempts"].setdefault(task["id"], {})
        attempt["count"] = attempt_no
        attempt["last_started"] = _iso()
        self.save_state(state)

        ok = False
        for continuation in (False, True, True):
            exit_code, tail = self.run_agent(self.prompt(task, branch, continuation))
            after = _git(self.repo, "rev-parse", "HEAD")
            remote = _git(self.repo, "rev-parse", f"origin/{branch}")
            changed = bool(after) and after != before
            pushed = bool(after) and after == remote
            _log(self.log_path, {"at": _iso(), "id": task["id"], "attempt": attempt_no,
                                 "continuation": continuation, "exit": exit_code,
                                 "commit": after[:12], "changed": changed,
                                 "pushed": pushed, "tail": tail[-400:]})
            if exit_code == 0 and changed and pushed and branch != "main":
                ok = True
                break

        task["status"] = "done" if ok else "blocked"
        task["commit"] = _git(self.repo, "rev-parse", "--short=12", "HEAD") if ok else ""
        task["finished_at"] = _iso()
        if not ok:
            task["blocked_reason"] = "agent did not produce a verified push"
            delay = min(60 * (2 ** min(attempt_no, 5)), 3600)
            attempt["next_at"] = time.time() + delay
        _save(self.queue_path, queue)
        state.get("running", {}).pop(task["id"], None)
        self.save_state(state)
        return ok

    def _lock_content(self, lock: Path) -> int:
        for _ in range(20):
            try:
                text = lock.read_text(encoding="utf-8").strip()
            except OSError:
                return 0
            if text:
                try:
                    return int(text)
                except ValueError:
                    return 0
            time.sleep(0.1)
        return 0

    def loop(self) -> int:
        lock = self.state_path.with_suffix(".lock")
        acquired = False
        for _ in range(2):
            try:
                fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode("ascii"))
                os.close(fd)
                acquired = True
                break
            except FileExistsError:
                other = self._lock_content(lock)
                if other and _alive(other):
                    print("another supervisor is running; nothing started")
                    return 2
                try:
                    age = time.time() - lock.stat().st_mtime
                except OSError:
                    age = 0
                if not other and age < 60:
                    # A lock that is still being written must never be stolen:
                    # that race is what allowed two supervisors and two agents.
                    print("a supervisor lock is being created; nothing started")
                    return 2
                try:
                    lock.unlink()
                except OSError:
                    print("another supervisor started first; nothing started")
                    return 2
            except OSError:
                print("could not create the supervisor lock")
                return 2
        if not acquired:
            print("another supervisor started first; nothing started")
            return 2
        try:
            while True:
                queue = self.queue()
                if queue is None:
                    return 3
                state = self.state()
                self.recover_stale(state)
                self.save_state(state)
                task = self.pick(queue, state)
                if task is None:
                    if self.once:
                        return 0
                    time.sleep(max(60, self.idle_minutes * 60))
                    continue
                done = self.run_task(queue, state, task)
                if self.once:
                    return 0 if done else 1
        finally:
            try:
                lock.unlink()
            except OSError:
                pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", required=True)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--state", default="docs/TASK-QUEUE.state.json")
    parser.add_argument("--agent-cmd", default="opencode run --auto")
    parser.add_argument("--task-timeout", type=int, default=3600)
    parser.add_argument("--max-attempts", type=int, default=3)
    parser.add_argument("--idle-minutes", type=int, default=5)
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args(argv)
    return Supervisor(args).loop()


if __name__ == "__main__":
    raise SystemExit(main())
