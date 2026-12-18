"""Scheduled progress reports for the ANTARDOC security programme.

Runs as a plain shell command from an automation, with no chat session and no
network. Writes one Markdown report per slot, copies it to LATEST.md, and
appends a timestamped delivery line with the report's SHA-256 so a missed or
repeated delivery is visible rather than assumed.

Slots (Asia/Kolkata, as configured by the automations):
    morning 10:45, midday 12:00, afternoon 14:15, late 15:45,
    evening 21:00, final 01:00

A run first backfills any earlier slot today that has no report, marked
"backfilled", so a closed app or a sleeping machine leaves a gap that is
recorded rather than hidden. Nothing here invents test results: the Tests
section quotes docs/VERIFICATION-LOG.md, and says so when it is absent.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
REPO = Path(__file__).resolve().parent
SLOTS = {
    "morning": (10, 45),
    "midday": (12, 0),
    "afternoon": (14, 15),
    "late": (15, 45),
    "evening": (21, 0),
    "final": (1, 0),
}
PHASES = (
    ("Phase 1", "commit 8619b4e", [
        "docs/INTEGRITY-VERIFICATION-EVIDENCE.md",
        "docs/SIGNING-KEY-REQUIREMENTS.md",
    ]),
    ("Phase 2", "commit b54c816", [
        "docs/AUTH-THREAT-MODEL.md",
    ]),
    ("Phase 3", "commit 61cfade", [
        "docs/PARSER-ISOLATION-REVIEW.md",
    ]),
    ("Phase 4", "commit 3c668a4", [
        "docs/API-DATA-SECURITY.md",
    ]),
    ("Phase 5", "encryption and data protection", [
        "docs/ENCRYPTION-DATA-PROTECTION-AUDIT.md",
    ]),
    ("Phase 6", "final verification and evidence", [
        "docs/VERIFICATION-LOG.md",
        "docs/LIVE-ENCRYPTION-MIGRATION-PLAN.md",
    ]),
)


def tracker() -> dict:
    """Read the committed cybersecurity queue without inventing state."""
    path = REPO / "docs" / "TASK-QUEUE.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def completed_tasks() -> str:
    data = tracker()
    completed = data.get("completed") or []
    pending = [
        item for item in (data.get("pending") or [])
        if isinstance(item, dict) and item.get("status") == "done"
    ]
    rows = []
    seen = set()
    for item in [*completed, *pending]:
        if not isinstance(item, dict):
            continue
        label = item.get("task") or item.get("summary") or item.get("id") or "task"
        commit = str(item.get("commit") or "").strip()
        key = (commit, label)
        if key in seen:
            continue
        seen.add(key)
        rows.append(f"- `{commit}` {label}" if commit else f"- {label}")
    if not rows:
        return "No cybersecurity task record is available in docs/TASK-QUEUE.json."
    return "\n".join(rows)


def active_task() -> str:
    data = tracker()
    pending = [
        item for item in (data.get("pending") or [])
        if isinstance(item, dict) and item.get("status") in {"in_progress", "pending"}
    ]
    if not pending:
        return "No pending cybersecurity task is recorded."
    current = next((item for item in pending if item.get("status") == "in_progress"), pending[0])
    status = current.get("status") or "pending"
    return f"**{current.get('task') or current.get('id') or 'task'}** (`{status}`)"


def next_task() -> str:
    data = tracker()
    pending = [
        item for item in (data.get("pending") or [])
        if isinstance(item, dict) and item.get("status") in {"in_progress", "pending"}
    ]
    if not pending:
        return "No pending cybersecurity task is recorded."
    current = next((item for item in pending if item.get("status") == "in_progress"), pending[0])
    following = next(
        (
            item for item in pending
            if item is not current
        ),
        None,
    )
    if following is None:
        return f"Finish the current task: {current.get('task') or current.get('id')}."
    return (
        f"Continue **{current.get('task') or current.get('id')}**, then "
        f"**{following.get('task') or following.get('id')}**."
    )


def commit_push_verification() -> str:
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    head = git("rev-parse", "HEAD")
    remote = git("rev-parse", f"origin/{branch}")
    status = git("status", "--short")
    changed = len([line for line in status.splitlines() if line.strip()])
    if not head or not remote:
        verdict = "**Not verified** (local or remote commit could not be read)"
    elif head == remote:
        verdict = f"**Verified equal** (`{head[:7]}` on local and origin/{branch})"
    else:
        verdict = f"**Mismatch** (local `{head[:7]}`, origin/{branch} `{remote[:7]}`)"
    return "\n".join([
        f"- Branch: `{branch}`",
        f"- Local HEAD: `{head[:7] if head else 'unknown'}`",
        f"- origin/{branch}: `{remote[:7] if remote else 'not fetched'}`",
        f"- Verification: {verdict}",
        f"- Uncommitted/changed entries: {changed}",
    ])


def risk_items() -> str:
    data = tracker()
    items = data.get("outstanding_risks") or []
    if not isinstance(items, list) or not items:
        items = [
            "Release signing key and Authenticode certificate are not provisioned (needs Ben).",
            "Hosted edge functions and cross-tenant isolation have not been run against staging (needs Ben).",
            "Check the committed tracker for current open security items.",
        ]
    return "\n".join(f"- {item}" for item in items if str(item).strip())


def human_validation_items() -> str:
    data = tracker()
    items = data.get("human_validation_required") or []
    if not isinstance(items, list) or not items:
        return "- None recorded in docs/TASK-QUEUE.json; verify before claiming completion."
    return "\n".join(f"- {item}" for item in items if str(item).strip())


def report_dir() -> Path:
    override = os.environ.get("CA_REPORT_DIR")
    if override:
        return Path(override)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "CAUnpackerTestFactory" / "11_REPORTS"


def git(*args: str) -> str:
    try:
        run = subprocess.run(
            ["git", *args], cwd=str(REPO), capture_output=True, text=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return run.stdout.strip() if run.returncode == 0 else ""


def machine() -> str:
    if os.environ.get("COMPUTERNAME"):
        return os.environ["COMPUTERNAME"]
    getter = getattr(os, "uname", None)
    if getter is not None:
        return getter().nodename
    return "unknown"


def section(title: str) -> str:
    return f"\n## {title}\n"


def git_state() -> str:
    branch = git("rev-parse", "--abbrev-ref", "HEAD") or "unknown"
    head = git("rev-parse", "HEAD")
    subject = git("log", "-1", "--format=%s")
    remote = git("rev-parse", "origin/darshan-branch")
    ahead = git("rev-list", "--count", "origin/darshan-branch..HEAD")
    behind = git("rev-list", "--count", "HEAD..origin/darshan-branch")
    status = git("status", "--short")
    changed = len([line for line in status.splitlines() if line.strip()])
    lines = [
        "| Measure | Value |",
        "|---|---|",
        f"| Branch | `{branch}` |",
        f"| HEAD | `{head[:7]}` {subject} |",
        f"| Remote darshan-branch | `{remote[:7] if remote else 'not fetched'}` |",
        f"| Ahead / behind remote | {ahead or '0'} / {behind or '0'} |",
        f"| Working tree entries | {changed} |",
    ]
    if head and remote and head != remote:
        lines.append("| Sync | **local and remote differ** |")
    return "\n".join(lines)


def recent_commits(limit: int = 5) -> str:
    raw = git("log", f"-{limit}", "--format=%h %ad %s", "--date=short")
    if not raw:
        return "No commits readable."
    return "\n".join(f"- `{line}`" for line in raw.splitlines())


def phase_state() -> str:
    rows = ["| Phase | Recorded work | Evidence document | Evidence present |",
            "|---|---|---|---|"]
    for name, work, docs in PHASES:
        present = [doc for doc in docs if (REPO / doc).is_file()]
        rows.append(
            f"| {name} | {work} | {', '.join(docs)} | "
            f"{'yes' if present else 'no'} |"
        )
    return "\n".join(rows)


def verification_evidence() -> str:
    path = REPO / "docs" / "VERIFICATION-LOG.md"
    if not path.is_file():
        return ("No verification log is committed yet. A test count is therefore "
                "*not* reported here; do not read this section as a pass.")
    text = path.read_text(encoding="utf-8", errors="replace")
    blocks = [block.strip() for block in text.split("\n## ") if block.strip()]
    if not blocks:
        return "The verification log is empty; no test count is reported."
    latest = blocks[-1]
    if latest.startswith("# "):
        latest = latest[2:]
    return "\n".join(latest.splitlines()[:20])


def open_items() -> str:
    return risk_items()


def build_report(slot: str, now: datetime, backfilled: bool) -> str:
    hour, minute = SLOTS[slot]
    scheduled = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    title = f"{slot.capitalize()} progress report — {now:%Y-%m-%d %H:%M} IST"
    if backfilled:
        title += " (backfilled)"
    parts = [
        f"# {title}",
        "",
        f"Scheduled slot: {hour:02d}:{minute:02d} Asia/Kolkata. Generated by "
        f"`scheduled_report.py` with no chat session and no network.",
        "",
        f"- Machine: `{machine()}`",
        f"- Generated: {now:%Y-%m-%dT%H:%M:%S%z}",
        f"- Scheduled for: {scheduled:%Y-%m-%dT%H:%M:%S%z}",
        "",
        section("Completed security tasks"),
        completed_tasks(),
        section("Current active task"),
        active_task(),
        section("Tests passed and failed"),
        verification_evidence(),
        section("Commit and push verification"),
        commit_push_verification(),
        section("Repository state"),
        git_state(),
        section("Latest commits"),
        recent_commits(),
        section("Programme status"),
        phase_state(),
        section("Outstanding security risks"),
        risk_items(),
        section("Human or Windows validation still required"),
        human_validation_items(),
        section("Next task and expected action"),
        next_task(),
        "",
    ]
    return "\n".join(parts)


def write_with_retry(path: Path, text: str, attempts: int = 3) -> None:
    last: Exception | None = None
    for _ in range(attempts):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            return
        except OSError as exc:
            last = exc
            time.sleep(0.5)
    raise OSError(f"could not write {path}: {last}")


def deliver(path: Path, slot: str, now: datetime) -> str:
    directory = path.parent
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    record = {
        "delivered_at": now.isoformat(),
        "slot": slot,
        "report": path.name,
        "sha256": digest,
    }
    with open(directory / "DELIVERY-LOG.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    latest = directory / "LATEST.md"
    write_with_retry(latest, path.read_text(encoding="utf-8"))
    return digest


def report_name(slot: str, when: datetime) -> str:
    return f"scheduled-{slot}-{when:%Y%m%d-%H%M}.md"


def run(slot: str, now: datetime, catch_up: bool, force: bool = False) -> list[Path]:
    directory = report_dir()
    written: list[Path] = []
    today = [p for p in directory.glob(f"scheduled-{slot}-{now:%Y%m%d}-*.md")
             if "MISSED" not in p.name]
    if today and not force:
        print(f"already delivered for {slot} today: {today[0].name}")
        return written
    wanted = [(slot, now, False)]
    missed: list[tuple[str, datetime]] = []
    if catch_up:
        for earlier, (hour, minute) in SLOTS.items():
            due = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if earlier == "final" and now.hour < hour:
                due = due - timedelta(days=1)
            if due >= now or earlier == slot:
                continue
            pattern = f"scheduled-{earlier}-{due:%Y%m%d}-*.md"
            if list(directory.glob(pattern)):
                continue
            missed.append((earlier, due))
    for name, when, _ in wanted:
        path = directory / report_name(name, when)
        write_with_retry(path, build_report(name, when, False))
        deliver(path, name, when)
        written.append(path)
    for name, due in missed:
        # A missed slot gets a short record of the miss, never a fabricated report.
        path = directory / f"scheduled-{name}-{due:%Y%m%d-%H%M}-MISSED.md"
        write_with_retry(path, missed_note(name, due, now))
        deliver(path, f"{name}-missed", now)
        written.append(path)
    return written


def missed_note(slot: str, scheduled: datetime, now: datetime) -> str:
    hour, minute = SLOTS[slot]
    lines = [
        f"# Missed report — {slot} slot, {scheduled:%Y-%m-%d} {hour:02d}:{minute:02d} IST",
        "",
        "This slot has no progress report because none was generated at the time.",
        "No historical report has been invented.",
        "",
        f"- Detected: {now:%Y-%m-%dT%H:%M:%S%z}",
        "- Likely cause: the OpenCode application was not running when the slot "
        "was due, so the scheduled command was deferred; or the slot was not "
        "configured at all.",
        "- Recovery: this record is a placeholder. The next scheduled slot "
        "generates a full report.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slot", required=True, choices=sorted(SLOTS))
    parser.add_argument("--no-catch-up", action="store_true")
    parser.add_argument("--now", default="", help="ISO timestamp for tests")
    parser.add_argument("--force", action="store_true", help="write even if today's slot exists")
    args = parser.parse_args(argv)
    try:
        now = datetime.fromisoformat(args.now) if args.now else datetime.now(IST)
    except ValueError:
        print("REPORT FAILED: --now must be an ISO timestamp", file=sys.stderr)
        return 2
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    try:
        written = run(args.slot, now, not args.no_catch_up, args.force)
    except OSError as exc:
        print(f"REPORT FAILED: {exc}", file=sys.stderr)
        return 1
    for path in written:
        print(f"wrote {path}")
    try:
        import grading_report

        grading_path = grading_report.write_for_slot(args.slot, now, force=args.force)
        if grading_path:
            print(f"wrote {grading_path}")
    except Exception as exc:  # noqa: BLE001 - the security report is still delivered
        print(f"grading report failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
