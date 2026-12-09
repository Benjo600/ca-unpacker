"""Publish the graded-results checkpoint: update, validate, commit, push, verify.

This exists because a day of grading once advanced from 131,227 to 169,627
documents while the checkpoint sat uncommitted on one laptop.  A promise is not
a mechanism, so the whole chain is one command:

    python publish_checkpoint.py

1. reconcile the counts from the result CSVs and the baseline;
2. write ANTARDOC_TESTING_CHECKPOINT.json and the live-state block inside the
   handover, atomically (temp file + replace);
3. re-read both and refuse to continue if they disagree with what was measured;
4. stage **only** the two checkpoint documents, commit, push to
   origin/darshan-branch, and confirm the remote SHA with ``git ls-remote``;
5. record every state — saved, committed, pushed, verified — in
   ``12_CHECKPOINTS/BACKUP-STATUS.json``.

A local commit is not success, and a push command exiting zero is not success:
only a verified remote SHA counts.  Failures never force-push, never touch main,
and never stop the grading queue: the local checkpoint stays durable and the
status file says how many batches are awaiting backup.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
BRANCH = "darshan-branch"
CHECKPOINT_NAME = "ANTARDOC_TESTING_CHECKPOINT.json"
HANDOVER_NAME = "ANTARDOC_TESTING_HANDOVER.md"
STAGED_PATHS = (CHECKPOINT_NAME, HANDOVER_NAME)


def checkpoint_path(work: Path) -> Path:
    return Path(work) / CHECKPOINT_NAME


def handover_path(work: Path) -> Path:
    return Path(work) / HANDOVER_NAME
LIVE_BEGIN = "<!-- LIVE-STATE:BEGIN -->"
LIVE_END = "<!-- LIVE-STATE:END -->"


def default_root() -> Path:
    override = os.environ.get("CA_FACTORY_ROOT")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "CAUnpackerTestFactory"


def _git(*args: str, cwd: Path | None = None, timeout: int = 60) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd or REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        return 127, "", f"{type(exc).__name__}: {exc}"
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _write_atomic(path: Path, text: str) -> None:
    """Write through a temp file in the same directory, then replace.

    A crash mid-write must never leave a half checkpoint behind: readers see
    either the previous complete file or the new complete one.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def measure(root: Path) -> dict:
    """Reconcile every count from the files that hold the evidence."""
    import csv

    archive = root / "08_REGRESSION"
    fresh = root / "07_RESULTS"
    baseline_path = archive / "baseline.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.is_file() else {}

    archived_shards = sorted(path.stem for path in archive.glob("shard-*.csv"))
    fresh_shards = sorted(path.stem for path in fresh.glob("shard-*.csv"))
    graded_shards = len(archived_shards) + len(fresh_shards)

    # The baseline counts every graded document, including the pilot sheets
    # that are not shards, so the reconciliation must read every CSV.
    rows = 0
    failures = 0
    fail_paths: list[str] = []
    for path in list(archive.glob("*.csv")) + list(fresh.glob("*.csv")):
        with path.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                rows += 1
                if row.get("result") == "fail":
                    failures += 1
                    fail_paths.append(f"{path.stem}:{row.get('path')}")

    # The two independent counts must agree: rows counted in the CSVs and the
    # folded baseline.  A disagreement means a fold is still running or a file
    # is damaged, and nothing may be published from that state.
    baseline_documents = baseline.get("documents")
    consistent = isinstance(baseline_documents, int) and baseline_documents == rows
    baseline_fail = baseline.get("fail")
    consistent = consistent and isinstance(baseline_fail, int) and baseline_fail == failures

    complete = sum(
        1
        for entry in (root / "02_GENERATED_DOCUMENTS").iterdir()
        if entry.is_dir() and entry.name.startswith("shard-") and (entry / "_factory.json").is_file()
    )
    pending = max(complete - graded_shards, 0)

    return {
        "documents_graded": rows,
        "passed": rows - failures,
        "failed": failures,
        "failure_paths": fail_paths,
        "shards_graded": graded_shards,
        "last_completed_shard": f"shard-{graded_shards - 1:06d}" if graded_shards else None,
        "next_shard": f"shard-{graded_shards:06d}",
        "shards_complete": complete,
        "pending_shards": pending,
        "pending_documents": pending * 100,
        "coverage": round(graded_shards / complete, 5) if complete else None,
        "fresh_results": len(fresh_shards),
        "consistent": consistent,
        "baseline_documents": baseline_documents,
    }


def build_checkpoint(previous: dict, snapshot: dict, root: Path, now: datetime) -> dict:
    data = dict(previous)
    grading = dict(data.get("grading") or {})
    queue = dict(data.get("queue") or {})

    grading.update(
        {
            "documents_graded": snapshot["documents_graded"],
            "passed": snapshot["passed"],
            "failed": snapshot["failed"],
            "accuracy": round(snapshot["passed"] / snapshot["documents_graded"], 6)
            if snapshot["documents_graded"]
            else None,
            "shards_graded": snapshot["shards_graded"],
            "shard_range_graded": f"shard-000000..shard-{snapshot['shards_graded'] - 1:06d}"
            if snapshot["shards_graded"]
            else "",
            "results_archive_csvs": len(list((root / "08_REGRESSION").glob("*.csv"))),
        }
    )
    queue.update(
        {
            "next_shard": snapshot["next_shard"],
            "pending_shards": snapshot["pending_shards"],
            "pending_documents": snapshot["pending_documents"],
            "coverage_graded_shards_over_complete_shards": snapshot["coverage"],
        }
    )
    data["grading"] = grading
    data["queue"] = queue
    data["written_at"] = now.astimezone().isoformat(timespec="seconds")
    data["written_at_utc"] = now.astimezone(timezone.utc).isoformat(timespec="seconds")
    return data


def live_block(snapshot: dict, now: datetime) -> str:
    lines = [
        LIVE_BEGIN,
        f"**Live state — published {now.astimezone():%Y-%m-%d %H:%M} IST**",
        "",
        "| Measure | Value |",
        "|---|---:|",
        f"| Documents graded through the app | **{snapshot['documents_graded']:,}** |",
        f"| Passed | {snapshot['passed']:,} |",
        f"| Failed | **{snapshot['failed']}** |",
        f"| Shards graded | {snapshot['shards_graded']:,} |",
        f"| Last completed shard | `{snapshot['last_completed_shard']}` |",
        f"| Next shard | `{snapshot['next_shard']}` |",
        f"| Pending | {snapshot['pending_shards']:,} shards / {snapshot['pending_documents']:,} documents |",
        f"| Coverage | {snapshot['coverage'] * 100:.2f}% of shards |" if snapshot["coverage"] is not None else "| Coverage | unknown |",
        f"| Unfolded result files | {snapshot['fresh_results']} |",
        LIVE_END,
    ]
    return "\n".join(lines)


def update_handover(snapshot: dict, now: datetime, work: Path) -> None:
    handover = handover_path(work)
    text = handover.read_text(encoding="utf-8") if handover.is_file() else "# ANTARDOC testing programme — handover\n"
    block = live_block(snapshot, now)
    if LIVE_BEGIN in text and LIVE_END in text:
        before = text.split(LIVE_BEGIN)[0]
        after = text.split(LIVE_END, 1)[1]
        text = before + block + after
    else:
        head, _, rest = text.partition("\n\n")
        text = f"{head}\n\n{block}\n\n{rest}"
    _write_atomic(handover, text if text.endswith("\n") else text + "\n")


def validate(snapshot: dict, root: Path, work: Path) -> list[str]:
    problems: list[str] = []
    if not snapshot["consistent"]:
        problems.append(
            "result rows and folded baseline disagree "
            f"(rows {snapshot['documents_graded']}, baseline {snapshot['baseline_documents']})"
        )
    if snapshot["fresh_results"]:
        problems.append(f"{snapshot['fresh_results']} result file(s) still unfolded in 07_RESULTS")
    try:
        data = json.loads(checkpoint_path(work).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        problems.append(f"checkpoint does not parse: {exc}")
        return problems
    grading = data.get("grading") or {}
    queue = data.get("queue") or {}
    if grading.get("documents_graded") != snapshot["documents_graded"]:
        problems.append("checkpoint documents_graded does not match the measurement")
    if grading.get("failed") != snapshot["failed"]:
        problems.append("checkpoint failed count does not match the measurement")
    if queue.get("next_shard") != snapshot["next_shard"]:
        problems.append("checkpoint next_shard does not match the measurement")
    text = handover_path(work).read_text(encoding="utf-8")
    if LIVE_BEGIN not in text or f"{snapshot['documents_graded']:,}" not in text:
        problems.append("handover live block is missing or stale")
    return problems


def git_publish(snapshot: dict, *, retries: int = 3, cwd: Path | None = None) -> dict:
    """Stage the two checkpoint documents, commit, push, verify the remote SHA."""
    work = cwd or REPO_ROOT
    result = {
        "branch": None,
        "local_sha": None,
        "remote_sha": None,
        "committed": False,
        "pushed": False,
        "verified": False,
        "error": None,
        "attempts": 0,
    }

    code, branch, err = _git("rev-parse", "--abbrev-ref", "HEAD", cwd=work)
    result["branch"] = branch if code == 0 else None
    if result["branch"] != BRANCH:
        result["error"] = f"refusing to publish from branch {result['branch']!r}; only {BRANCH} is authorised"
        return result

    # Stage explicitly.  Never `git add -A`: a colleague's untracked files and
    # the start-up log must never enter a checkpoint commit.
    code, out, err = _git("add", "--", *STAGED_PATHS, cwd=work)
    if code != 0:
        result["error"] = f"git add failed: {err or out}"
        return result

    code, staged, err = _git("diff", "--cached", "--name-only", cwd=work)
    if code != 0:
        result["error"] = f"git diff --cached failed: {err}"
        return result
    unwanted = [line for line in staged.splitlines() if line and line not in STAGED_PATHS]
    if unwanted:
        result["error"] = f"unapproved paths staged: {unwanted}"
        return result

    code, head, _ = _git("rev-parse", "HEAD", cwd=work)
    result["local_sha"] = head if code == 0 else None

    if staged:
        message = (
            f"docs(checkpoint): fold through {snapshot['last_completed_shard']} "
            f"({snapshot['documents_graded']:,} graded, {snapshot['failed']} failed)"
        )
        body = (
            f"Automated checkpoint: {snapshot['documents_graded']:,} documents graded "
            f"({snapshot['passed']:,} passed, {snapshot['failed']} failed), "
            f"{snapshot['shards_graded']:,} shards, next shard {snapshot['next_shard']}, "
            f"{snapshot['pending_documents']:,} documents pending."
        )
        code, out, err = _git("commit", "-m", message, "-m", body, cwd=work)
        if code != 0:
            result["error"] = f"git commit failed: {err or out}"
            return result
        result["committed"] = True
        code, head, _ = _git("rev-parse", "HEAD", cwd=work)
        result["local_sha"] = head if code == 0 else result["local_sha"]

    for attempt in range(1, max(retries, 1) + 1):
        result["attempts"] = attempt
        code, out, err = _git("push", "origin", f"HEAD:refs/heads/{BRANCH}", cwd=work, timeout=120)
        remote_code, remote, remote_err = _git("ls-remote", "origin", f"refs/heads/{BRANCH}", cwd=work)
        if remote_code == 0 and remote:
            remote_sha = remote.split()[0]
            result["remote_sha"] = remote_sha
            if remote_sha == result["local_sha"]:
                result["pushed"] = True
                result["verified"] = True
                result["error"] = None
                return result
        result["error"] = (err or out or remote_err or "remote does not match the local commit")[:500]
        if attempt < retries:
            time.sleep(2 * attempt)
    return result


def write_status(root: Path, snapshot: dict, result: dict, now: datetime, waiting: int) -> Path:
    path = root / "12_CHECKPOINTS" / "BACKUP-STATUS.json"
    payload = {
        "at": now.astimezone().isoformat(timespec="seconds"),
        "checkpoint_version": now.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "last_completed_shard": snapshot["last_completed_shard"],
        "next_shard": snapshot["next_shard"],
        "documents_graded": snapshot["documents_graded"],
        "passed": snapshot["passed"],
        "failed": snapshot["failed"],
        "pending_documents": snapshot["pending_documents"],
        "saved_locally": True,
        "committed": result["committed"],
        "pushed": result["pushed"],
        "remote_verified": result["verified"],
        "local_sha": result["local_sha"],
        "remote_sha": result["remote_sha"],
        "branch": result["branch"],
        "last_push_attempts": result["attempts"],
        "last_push_error": result["error"],
        "last_successful_push": payload_time(result) if result["verified"] else read_last_success(path),
        "batches_awaiting_backup": 0 if result["verified"] else waiting,
    }
    _write_atomic(path, json.dumps(payload, indent=2) + "\n")
    return path


def payload_time(result: dict) -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_last_success(path: Path) -> str | None:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("last_successful_push")
    except (OSError, ValueError):
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", help="factory root (default: CA_FACTORY_ROOT or %%LOCALAPPDATA%%\\CAUnpackerTestFactory)")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--dry-run", action="store_true", help="measure and validate, write nothing, commit nothing")
    parser.add_argument("--cwd", help="repository to publish from (default: this repository)")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser() if args.root else default_root()
    work = Path(args.cwd).resolve() if args.cwd else REPO_ROOT
    now = datetime.now().astimezone()

    snapshot = measure(root)
    if not args.quiet:
        print(
            f"measured: {snapshot['documents_graded']:,} graded, {snapshot['passed']:,} passed, "
            f"{snapshot['failed']} failed, next {snapshot['next_shard']}, "
            f"consistent={snapshot['consistent']}, unfolded={snapshot['fresh_results']}"
        )
    if not snapshot["consistent"] or snapshot["fresh_results"]:
        if not args.quiet:
            print("refusing to publish: the counts do not reconcile yet", file=sys.stderr)
        return 3
    if args.dry_run:
        return 0

    previous = json.loads(checkpoint_path(work).read_text(encoding="utf-8")) if checkpoint_path(work).is_file() else {}
    data = build_checkpoint(previous, snapshot, root, now)
    _write_atomic(checkpoint_path(work), json.dumps(data, indent=2) + "\n")
    update_handover(snapshot, now, work)

    problems = validate(snapshot, root, work)
    if problems:
        for problem in problems:
            print(f"validation failed: {problem}", file=sys.stderr)
        return 3

    result = git_publish(snapshot, retries=max(args.retries, 1), cwd=work)
    waiting = snapshot["pending_shards"] if not result["verified"] else 0
    status_path = write_status(root, snapshot, result, now, waiting)

    if result["verified"]:
        if not args.quiet:
            print(f"published: {result['local_sha'][:7]} == origin/{BRANCH} {result['remote_sha'][:7]}")
            print(f"status: {status_path}")
        return 0

    print(f"ALERT: checkpoint saved locally but NOT verified on GitHub: {result['error']}", file=sys.stderr)
    print(f"ALERT: status written to {status_path}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
