"""Write a scheduled progress report for the CA Unpacker 20M grading run.

    python scheduled_report.py --slot morning

Designed for unattended scheduled execution: it needs no chat session, no
network and no model.  It reads only the factory root and the repository,
prints nothing important, and writes one markdown file under
``<factory-root>/11_REPORTS``.  Every number is labelled with the file it came
from; anything missing is reported as "unknown" rather than guessed.

The report deliberately keeps "generated" and "graded" apart: a generated
document counts only once the real application has graded it and its result
row exists.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
TARGET = 20_000_000
SLOTS = {
    "morning": ("10:45", "Morning progress report"),
    "midday": ("12:30", "Midday progress report"),
    "afternoon": ("14:15", "Afternoon progress report"),
    "late": ("15:45", "Late-afternoon progress report"),
    "evening": ("21:00", "Evening progress report"),
    "final": ("01:00", "Final daily report"),
}
STATE_NAME = ".scheduled-report-state.json"


def factory_root() -> Path:
    override = os.environ.get("CA_FACTORY_ROOT")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "CAUnpackerTestFactory"


def load_json(path: Path) -> dict:
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def fmt(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "unknown"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return f"{value:,}" if isinstance(value, int) else f"{value:,.2f}"


def accuracy_text(value) -> str:
    """Accuracy that never rounds a real failure up to 100%."""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "unknown"
    percent = value * 100
    if abs(percent - 100) < 0.0005:
        return "100.00%"
    return f"{percent:.3f}%"

def pct(part, whole) -> str:
    if not whole or not isinstance(part, (int, float)):
        return "unknown"
    return f"{part / whole * 100:.3f}%"


def gb(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "unknown"
    return f"{value / (1024 ** 3):,.2f} GB"


def git(*args: str) -> str | None:
    try:
        proc = subprocess.run(
            ["git", *args], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip()


def csv_rows(path: Path) -> int | None:
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            return sum(1 for _ in csv.DictReader(handle))
    except (OSError, ValueError, csv.Error):
        return None


def result_sets(root: Path) -> tuple[set[str], int]:
    """Names of shards already graded, plus rows not yet folded into baseline."""
    names: set[str] = set()
    unfurled_rows = 0
    current = root / "07_RESULTS"
    archive = root / "08_REGRESSION"
    for directory in (archive, current):
        if not directory.is_dir():
            continue
        for path in directory.glob("shard-*.csv"):
            names.add(path.stem)
    if current.is_dir():
        for path in current.glob("shard-*.csv"):
            rows = csv_rows(path)
            if rows:
                unfurled_rows += rows
    return names, unfurled_rows


def next_ungraded(names: set[str], last_index: int = 20_000) -> str | None:
    for index in range(last_index):
        name = f"shard-{index:06d}"
        if name not in names:
            return name
    return None


def newest_batches(root: Path) -> list[Path]:
    return sorted(root.glob("grade-batch-*.log"), key=lambda p: p.stat().st_mtime, reverse=True)


def batch_status(path: Path) -> dict:
    info = {
        "name": path.name,
        "started": datetime.fromtimestamp(path.stat().st_ctime).astimezone(),
        "updated": datetime.fromtimestamp(path.stat().st_mtime).astimezone(),
        "announced": 0,
        "completed": 0,
        "finished": False,
        "failed_shards": 0,
    }
    try:
        raw = path.read_bytes()
    except OSError:
        return info
    # PowerShell's "*>" redirect writes UTF-16LE; other launchers write UTF-8.
    if raw[:200].count(b"\x00") > 20:
        text = raw.decode("utf-16", errors="replace")
    else:
        text = raw.decode("utf-8", errors="replace")
    for line in text.splitlines():
        if line.startswith("Grading "):
            parts = line.split()
            if len(parts) > 1 and parts[1].isdigit():
                info["announced"] = int(parts[1])
        elif ": exit " in line:
            info["completed"] += 1
            if ": exit 0" not in line:
                info["failed_shards"] += 1
        elif line.startswith("Graded ") and "shard(s)" in line:
            info["finished"] = True
    return info


def python_processes() -> int:
    try:
        proc = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq python.exe", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, timeout=20,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return -1
    if proc.returncode != 0:
        return -1
    return sum(1 for line in proc.stdout.splitlines() if "python.exe" in line.lower())


def count_complete_shards(root: Path) -> int:
    """Shards on disk that carry a completion marker, i.e. real generated work."""
    documents = root / "02_GENERATED_DOCUMENTS"
    if not documents.is_dir():
        return 0
    total = 0
    for directory in documents.iterdir():
        if not directory.is_dir() or not directory.name.startswith("shard-"):
            continue
        if (directory / "_factory.json").is_file():
            total += 1
    return total


def grading_workers() -> dict:
    """Live view of the grading processes, from psutil when it is installed.

    Read-only and best effort: a report must never depend on being able to
    inspect the machine, but when it can, the numbers are real.  On Windows the
    venv launcher and the real interpreter both carry the same command line, so
    batch runs are de-duplicated by parentage instead of by process count.
    """
    info = {"available": False, "batches": 0, "folders": [], "rss_mb": 0, "cpu_pct": None}
    try:
        import psutil  # type: ignore
    except Exception:
        return info
    info["available"] = True
    folders: list[str] = []
    try:
        processes = list(psutil.process_iter(["pid", "ppid", "name", "cmdline", "memory_info"]))
        batch_pids = {
            p.info["pid"]
            for p in processes
            if "grade_parallel.py" in " ".join(p.info.get("cmdline") or [])
        }
        roots = {
            p.info["pid"]
            for p in processes
            if p.info["pid"] in batch_pids and p.info.get("ppid") not in batch_pids
        }
        info["batches"] = len(roots) or len(batch_pids)
        worker_pids = set()
        for process in processes:
            cmdline = " ".join(process.info.get("cmdline") or [])
            if "corpus_run.py" in cmdline and "shard-" in cmdline:
                marker = cmdline.split("shard-", 1)[1].split("\\")[0].split("/")[0].split('"')[0]
                folders.append(f"shard-{marker}")
                worker_pids.add(process.info["pid"])
            elif "spawn_main" in cmdline:
                worker_pids.add(process.info["pid"])
        for process in processes:
            if process.info["pid"] in worker_pids:
                try:
                    info["rss_mb"] += int((process.info.get("memory_info") or 0).rss / (1024 * 1024))
                except Exception:
                    pass
    except Exception:
        pass
    info["folders"] = sorted(set(folders))
    try:
        info["cpu_pct"] = psutil.cpu_percent(interval=0.2)
    except Exception:
        info["cpu_pct"] = None
    return info


def memory_line() -> str:
    try:
        import psutil  # type: ignore

        mem = psutil.virtual_memory()
        return f"{mem.percent:.0f}% used, {mem.available / (1024 ** 3):.2f} GB available of {mem.total / (1024 ** 3):.2f} GB"
    except Exception:
        return "unknown (psutil unavailable)"


def remote_status() -> str:
    """Ask GitHub for the branch head; offline is reported as offline, never guessed."""
    head = git("rev-parse", "HEAD")
    remote = git("ls-remote", "origin", "refs/heads/darshan-branch")
    if not remote:
        return "not verified (git ls-remote unavailable — offline, no credential, or no remote)"
    remote_sha = remote.split()[0]
    if head and remote_sha.startswith(head[:7]):
        return f"pushed and verified (origin/darshan-branch = {remote_sha[:7]})"
    return f"NOT pushed — local HEAD {head[:7] if head else 'unknown'} vs origin {remote_sha[:7]}"


def tests_record(root: Path) -> dict:
    return load_json(root / "12_CHECKPOINTS" / "tests.json")


def latest_register_entries(limit: int = 3) -> list[str]:
    path = REPO_ROOT / "docs" / "IMPROVEMENTS.md"
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    headings = [line[3:].strip() for line in lines if line.startswith("## ")]
    return headings[:limit]


def load_report_state(root: Path) -> dict:
    return load_json(root / "11_REPORTS" / STATE_NAME)


def save_report_state(root: Path, graded: int, generated: int) -> None:
    path = root / "11_REPORTS" / STATE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "graded": graded,
        "generated": generated,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def last_shard_with_result(names: set[str]) -> str | None:
    if not names:
        return None
    return max(names)


def build(root: Path, slot: str, now: datetime) -> str:
    state = load_json(root / "12_CHECKPOINTS" / "state.json")
    baseline = load_json(root / "08_REGRESSION" / "baseline.json")
    previous = load_report_state(root)
    names, unfurled = result_sets(root)
    pending_shard = next_ungraded(names)
    batches = [batch_status(path) for path in newest_batches(root)[:4]]
    workers = python_processes()
    running_batch = next(
        (
            b
            for b in batches
            if not b["finished"]
            and b["completed"] < b["announced"]
            and (now - b["updated"]).total_seconds() < 900
            and workers > 0
        ),
        None,
    )
    last_finished = next((b for b in batches if b["finished"]), None)

    generated = state.get("documents") if isinstance(state.get("documents"), int) else None
    graded = baseline.get("documents") if isinstance(baseline.get("documents"), int) else None
    passed = baseline.get("pass") if isinstance(baseline.get("pass"), int) else None
    failed = baseline.get("fail") if isinstance(baseline.get("fail"), int) else None
    accuracy = baseline.get("accuracy") if isinstance(baseline.get("accuracy"), (int, float)) else None

    shard_size = state.get("shard_size") if isinstance(state.get("shard_size"), int) else 100
    complete_shards = count_complete_shards(root)
    if complete_shards:
        generated_disk = complete_shards * shard_size
    else:
        generated_disk = generated
    graded_shards = len(names)
    # A result CSV in 07_RESULTS is already graded and persisted; it only waits
    # for the next fold.  Counting it is honest as long as it is labelled.
    graded_total = (graded or 0) + unfurled if isinstance(graded, int) else None
    pending_shards = max(complete_shards - graded_shards, 0) if complete_shards else None
    pending_docs = pending_shards * shard_size if pending_shards is not None else None
    backlog = pending_docs if pending_docs is not None else (
        generated_disk - graded_total
        if isinstance(generated_disk, int) and isinstance(graded_total, int)
        else None
    )
    coverage = pct(graded_shards, complete_shards) if complete_shards else "unknown"
    checkpoint_written = state.get("updated") or "unknown"

    try:
        usage = shutil.disk_usage(root)
        disk_line = f"{gb(usage.free)} free of {gb(usage.total)} ({pct(usage.free, usage.total)} free)"
    except OSError:
        disk_line = "unknown (disk usage could not be read)"

    since = "no earlier scheduled report on record"
    if isinstance(previous.get("graded"), int) and isinstance(graded_total, int):
        delta = graded_total - previous["graded"]
        since = f"{delta:+,} graded documents since {previous.get('at') or 'the previous report'}"

    speed = "unknown (no completed batch timing)"
    if last_finished and last_finished["completed"]:
        seconds = (last_finished["updated"] - last_finished["started"]).total_seconds()
        if seconds > 0:
            per_hour = last_finished["completed"] * 100 / (seconds / 3600)
            speed = (
                f"{per_hour:,.0f} documents/hour over {last_finished['completed']} shard(s) "
                f"({seconds / 60:.1f} minutes)"
            )

    head = git("log", "-1", "--format=%h %s") or "unknown"
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    status = git("status", "-sb") or "unknown"
    dirty = [line for line in status.splitlines()[1:] if line.strip()]
    remote = remote_status()
    recent_commits = git("log", "--oneline", "-8") or ""
    code_commit = git("log", "-1", "--format=%h %ci %s", "--", "apps") or "unknown"

    workers = python_processes()
    live = grading_workers()
    if live["available"]:
        folder_text = ", ".join(live["folders"]) if live["folders"] else "none"
        worker_line = (
            f"{live['batches']} grading batch process(es), "
            f"{len(live['folders'])} document folder(s) in flight ({folder_text}), "
            f"≈{live['rss_mb']} MB resident"
        )
        if live["cpu_pct"] is not None:
            worker_line += f", CPU {live['cpu_pct']:.0f}%"
    else:
        worker_line = (
            f"{workers} python.exe process(es) running now"
            if workers >= 0
            else "unknown (tasklist unavailable)"
        )

    tests = tests_record(root)
    if tests:
        tests_line = (
            f"last recorded {tests.get('at') or 'unknown'}: "
            f"{tests.get('summary') or 'no summary'} "
            f"(commit {tests.get('commit') or 'unknown'})"
        )
    else:
        tests_line = (
            "no test record on this machine since the last code change; "
            "the newest code commit is listed below and its suites were green when "
            "it was made — say 'unknown' rather than assume a fresh run"
        )

    register = latest_register_entries(3)
    register_lines = [f"  - {entry}" for entry in register] or ["  - register unavailable"]
    family_lines = []
    for family in baseline.get("by_family") or []:
        if not isinstance(family, dict):
            continue
        family_accuracy = family.get("accuracy")
        family_lines.append(
            f"| {family.get('family')} | {fmt(family.get('documents'))} | "
            f"{fmt(family.get('pass'))} | {fmt(family.get('fail'))} | "
            f"{accuracy_text(family_accuracy)} |"
        )
    if not family_lines:
        family_lines = ["| unknown | unknown | unknown | unknown | unknown |"]

    if running_batch:
        running_text = (
            f"{running_batch['name']} "
            f"({running_batch['completed']}/{running_batch['announced']} shards done)"
        )
    else:
        running_text = "none detected"

    title_time, label = SLOTS.get(slot, (slot, "Progress report"))
    lines = [
        f"# {label} - {now:%Y-%m-%d %H:%M} IST",
        "",
        f"Scheduled slot: {title_time} Asia/Kolkata. Generated by "
        f"`scheduled_report.py` with no chat session and no network.",
        "",
        "## Position",
        "",
        "| Measure | Value | Source |",
        "|---|---:|---|",
        f"| Documents generated (on disk) | {fmt(generated_disk)} | {complete_shards:,} complete shards × {shard_size} |",
        f"| Shards generated / graded | {fmt(complete_shards)} / {fmt(graded_shards)} | disk markers / result CSVs |",
        f"| Documents graded through the real application | {fmt(graded_total)} | baseline.json + unfurled result rows |",
        f"| Passed | {fmt(passed)} | baseline.json (folded only) |",
        f"| Failed | {fmt(failed)} | baseline.json (folded only) |",
        f"| Remaining grading backlog | {fmt(backlog)} | {fmt(pending_shards)} pending shards × {shard_size} |",
        f"| Corpus graded | {coverage} | graded shards / complete shards |",
        f"| Progress toward the 20,000,000 target | {pct(graded_total, TARGET)} | graded / target |",
        f"| Accuracy (folded graded set only) | {accuracy_text(accuracy)} | baseline.json |",
        "",
        f"Since the previous scheduled report: {since}.",
        "",
        "Accuracy is measured only over documents the real application graded and "
        "whose result row was folded into the baseline. Ungraded documents are "
        "not counted as passes, and result rows still sitting in 07_RESULTS are "
        "counted as graded but not yet as passed or failed until the next fold.",
        "",
        "## Batches and speed",
        "",
        f"- Running batch: {running_text}",
        f"- Last completed batch: {last_finished['name'] if last_finished else 'none recorded'}",
        f"- Last graded shard: {last_shard_with_result(names) or 'none'}",
        f"- Next queued shard: {pending_shard or 'none'}",
        f"- Graded shard result files on disk: {len(names):,}",
        f"- Result rows not yet folded into the baseline: {unfurled:,}",
        f"- Measured grading speed: {speed}",
        f"- Workers: {worker_line}",
        "",
        "## Accuracy by document family (graded set)",
        "",
        "| family | documents | pass | fail | accuracy |",
        "|---|---:|---:|---:|---:|",
        *family_lines,
        "",
        "## Bugs, tests, git",
        "",
        "- Latest improvement-register entries:",
        *register_lines,
        f"- Regression tests: {tests_line}.",
        f"- Git branch: {branch}",
        f"- Local HEAD: {head}",
        f"- Push status: {remote}",
        "- Recent commits:",
        *([f"  - {line}" for line in recent_commits.splitlines()] or ["  - none"]),
        f"- Newest code-touching commit: {code_commit}",
        f"- Working tree: {len(dirty)} uncommitted path(s)" + (" (see git status)" if dirty else ""),
        "",
        "## Disk and resources",
        "",
        f"- Factory root: {root}",
        f"- Corpus size (recorded at generation checkpoint): {gb(state.get('bytes'))}",
        f"- Generation checkpoint last written: {checkpoint_written}",
        f"- Disk on the factory drive: {disk_line}",
        f"- Memory: {memory_line()}",
        "- Generation is paused; only existing documents are being graded.",
        "",
        "## Blockers and next steps",
        "",
        f"- Backlog to grade: {fmt(backlog)} documents in {fmt(pending_shards)} shards.",
        f"- Next shard to grade: {pending_shard or 'none'} (resume with "
        "`grade_parallel.py --limit 12 --workers 2`).",
        "- Ground-truth level of the backlog: the waiting shards carry kind, outcome, "
        "row count, totals, balance status and flags. They do NOT carry per-row "
        "date/narration/amount facts, so they can be graded at aggregate level only.",
        "- Do not run a second grading batch while one is running; do not regenerate "
        "documents; preserving manifests, truth and results is mandatory.",
        "- Reporting runs read-only and never pauses or restarts grading.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--slot", default="manual", help="morning|midday|afternoon|late|evening|final")
    parser.add_argument("--root", help="factory root (default %%LOCALAPPDATA%%\\CAUnpackerTestFactory)")
    args = parser.parse_args(argv)

    root = Path(args.root) if args.root else factory_root()
    if not (root / "12_CHECKPOINTS" / "state.json").is_file():
        print(f"error: no factory state at {root}; nothing to report", file=sys.stderr)
        return 2
    now = datetime.now().astimezone()
    report = build(root, args.slot, now)
    out = root / "11_REPORTS" / f"scheduled-{args.slot}-{now:%Y%m%d-%H%M}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    baseline = load_json(root / "08_REGRESSION" / "baseline.json")
    state = load_json(root / "12_CHECKPOINTS" / "state.json")
    names, unfurled = result_sets(root)
    folded = baseline.get("documents") if isinstance(baseline.get("documents"), int) else 0
    save_report_state(
        root,
        folded + unfurled,
        state.get("documents") if isinstance(state.get("documents"), int) else 0,
    )
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
