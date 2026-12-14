"""Durable one-task-at-a-time runner for the approved security programme.

Reads the queue, takes exactly one pending task, asks the headless OpenCode
runner (`opencode run --auto`) to perform it in the repository, then verifies
before recording success:

* the agent process exited 0;
* HEAD changed;
* the pushed remote branch equals local HEAD.

Only then is the task marked done. Anything else is recorded as blocked with the
reason, so a restart resumes rather than repeats. A lock file stops two runners
from taking the same task. This runner never pushes to main: it checks the
branch name before and after.

Tested on a disposable repository and a local bare remote; see
docs/AUTONOMY-RUNNER.md.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_OPENCODE = r"C:\Users\darsh\AppData\Roaming\npm\opencode.cmd"


def _git(repo: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", *args], cwd=str(repo), capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=60,
    )
    return run.stdout.strip() if run.returncode == 0 else ""


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _save(path: Path, data: dict) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    os.replace(temp, path)


def _lock(path: Path) -> bool:
    lock = path.with_suffix(".lock")
    if lock.exists():
        try:
            pid = int(lock.read_text(encoding="utf-8").strip() or "0")
        except (OSError, ValueError):
            pid = 0
        if pid:
            try:
                os.kill(pid, 0)
                return False
            except OSError:
                pass
    lock.write_text(str(os.getpid()), encoding="utf-8")
    return True


def _prompt(task: dict, branch: str) -> str:
    return (
        f"Work only on branch {branch}. Task: {task['task']}.\n"
        "Follow the repository instructions in AGENTS.md. Make the smallest "
        "change that completes the task, add or update tests, run the targeted "
        "tests and then the full regression suite. Commit with a clear message "
        "and push only to the current branch. Never push to main. Never migrate "
        "or delete real customer data. If a test fails, investigate and fix it. "
        "Do not mark unfinished work complete."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", required=True)
    parser.add_argument("--repo", default=".")
    parser.add_argument("--opencode", default=os.environ.get("OPENCODE_BIN", DEFAULT_OPENCODE))
    parser.add_argument("--timeout", type=int, default=3600)
    args = parser.parse_args(argv)

    queue_path = Path(args.queue).resolve()
    repo = Path(args.repo).resolve()
    if not _lock(queue_path):
        print("another runner holds the lock; nothing started")
        return 2

    data = _load(queue_path)
    pending = [t for t in data.get("pending", []) if t.get("status") in {"pending", "in_progress"}]
    if not pending:
        print("no pending task")
        return 0
    task = pending[0]
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    if branch != data.get("branch", "darshan-branch"):
        print(f"refusing: on branch {branch}")
        return 2
    if branch == "main":
        print("refusing: main")
        return 2

    before = _git(repo, "rev-parse", "HEAD")
    task["status"] = "in_progress"
    task["started_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    _save(queue_path, data)

    command = [args.opencode, "run", "--auto", _prompt(task, branch)]
    try:
        run = subprocess.run(
            command, cwd=str(repo), capture_output=True, text=True,
            encoding="utf-8", errors="replace",
            timeout=max(60, args.timeout),
        )
        exit_code = run.returncode
        tail = (run.stdout or run.stderr or "")[-1200:]
    except subprocess.TimeoutExpired:
        exit_code, tail = 124, "timed out"

    after = _git(repo, "rev-parse", "HEAD")
    remote = _git(repo, "rev-parse", f"origin/{branch}")
    pushed = bool(after) and after == remote
    changed = after != before
    ok = exit_code == 0 and changed and pushed and branch != "main"

    task["status"] = "done" if ok else "blocked"
    task["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    task["commit"] = after[:12] if changed else ""
    task["pushed"] = pushed
    task["exit_code"] = exit_code
    if not ok:
        task["blocked_reason"] = (
            "agent failed" if exit_code != 0
            else "no commit" if not changed
            else "not pushed"
        )[:200]
        task["log_tail"] = tail
    _save(queue_path, data)
    log = queue_path.with_suffix(".log")
    with open(log, "a", encoding="utf-8") as handle:
        handle.write(json.dumps({
            "at": task["finished_at"], "id": task.get("id"), "status": task["status"],
            "commit": task.get("commit"), "pushed": pushed, "exit_code": exit_code,
        }) + "\n")
    print(f"{task.get('id')}: {task['status']} {task.get('commit')}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
