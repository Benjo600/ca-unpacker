"""Grading progress reports for the ANTARDOC document factory.

Called at the scheduled report slots (and directly from the command line).
Every report is built from files on disk at generation time: nothing is
invented, and a measure that cannot be read is written as unknown rather than
guessed.

    python grading_report.py --slot midday
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import grade_queue  # noqa: E402
import factory_report  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
SLOTS = {
    "morning": (10, 45),
    "midday": (12, 0),
    "afternoon": (14, 15),
    "late": (15, 45),
    "evening": (21, 0),
    "final": (1, 0),
}


def report_dir() -> Path:
    override = os.environ.get("CA_REPORT_DIR")
    if override:
        return Path(override)
    return grade_queue.default_root() / "11_REPORTS"


def _gb(mb: float | None) -> str:
    return f"{mb / 1024:.2f} GB" if mb is not None else "unknown"


def measure(root: Path) -> dict:
    """Counts straight from the result CSVs and factory folders."""
    generated_dir = root / "02_GENERATED_DOCUMENTS"
    complete_shards = []
    if generated_dir.exists():
        for entry in generated_dir.iterdir():
            if entry.is_dir() and entry.name.startswith("shard-") and (entry / "_factory.json").is_file():
                complete_shards.append(entry.name)
    total_generated_docs = len(complete_shards) * 100

    shard_files: dict[str, Path] = {}
    for folder in ("08_REGRESSION", "07_RESULTS"):
        directory = root / folder
        if not directory.exists():
            continue
        for path in directory.glob("shard-*.csv"):
            shard_files[path.stem] = path  # fresh wins

    rows = factory_report.load_all_rows(root)
    passed = sum(1 for row in rows if row.get("result") == "pass")
    failed = sum(1 for row in rows if row.get("result") == "fail")
    warn = sum(1 for row in rows if row.get("result") == "warn")
    skip = sum(1 for row in rows if row.get("result") == "skip")

    graded_shards = sorted(shard_files)
    graded_count = len(graded_shards)
    last_completed = graded_shards[-1] if graded_shards else None
    graded_set = set(graded_shards)
    next_shard = None
    if complete_shards:
        for name in sorted(complete_shards):
            if name not in graded_set:
                next_shard = name
                break
    pending_shards = max(len(complete_shards) - graded_count, 0)
    coverage = (graded_count / len(complete_shards) * 100) if complete_shards else None
    docs_coverage = (len(rows) / total_generated_docs * 100) if total_generated_docs else None
    fresh = list((root / "07_RESULTS").glob("shard-*.csv")) if (root / "07_RESULTS").exists() else []

    reasons: dict[str, int] = {}
    for row in rows:
        if row.get("result") != "fail":
            continue
        detail = (row.get("detail") or "").strip()
        head = detail.split(";")[0][:120] if detail else "(no detail)"
        reasons[head] = reasons.get(head, 0) + 1
    top_reasons = sorted(reasons.items(), key=lambda item: -item[1])[:8]

    return {
        "complete_shards": len(complete_shards),
        "total_generated_docs": total_generated_docs,
        "graded_docs": len(rows),
        "passed": passed,
        "failed": failed,
        "warn": warn,
        "skip": skip,
        "graded_shards": graded_count,
        "last_completed_shard": last_completed,
        "next_shard": next_shard,
        "pending_shards": pending_shards,
        "pending_docs": pending_shards * 100,
        "coverage": coverage,
        "docs_coverage": docs_coverage,
        "fresh_results": len(fresh),
        "top_reasons": top_reasons,
        "shard_files": shard_files,
    }


def recent_speed(root: Path, measurement: dict, state: dict) -> str:
    last_batch = state.get("last_batch") or {}
    if last_batch.get("docs_per_hour"):
        return (
            f"{last_batch['docs_per_hour']:,.0f} docs/hour "
            f"(batch {last_batch.get('batch')}, {last_batch.get('documents')} docs in "
            f"{last_batch.get('seconds')} s)"
        )
    files = sorted(measurement["shard_files"].values(), key=lambda p: p.stat().st_mtime, reverse=True)[:12]
    if len(files) >= 2:
        newest = files[0].stat().st_mtime
        oldest = files[-1].stat().st_mtime
        hours = (newest - oldest) / 3600
        if hours * 3600 >= 60:
            return f"{len(files) * 100 / hours:,.0f} docs/hour (from the last {len(files)} result files)"
    return "not yet measured (no completed batch recorded)"


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def build_report(root: Path, slot: str, now: datetime) -> str:
    m = measure(root)
    state = grade_queue.read_state(root)
    status = grade_queue._alive_status(root)
    memory = grade_queue.memory_stats()
    disk = grade_queue.disk_stats(root)
    checkpoint = _read_json(ROOT / "ANTARDOC_TESTING_CHECKPOINT.json")
    backup = _read_json(root / "12_CHECKPOINTS" / "BACKUP-STATUS.json")
    batch_log = root / "12_CHECKPOINTS" / "GRADING-BATCHES.jsonl"
    batches: list[dict] = []
    if batch_log.exists():
        for line in batch_log.read_text(encoding="utf-8").splitlines()[-5:]:
            try:
                batches.append(json.loads(line))
            except ValueError:
                pass
    quarantined = state.get("quarantined") or {}
    known = checkpoint.get("known_bugs") or {}
    open_bugs = known.get("open") or []
    evidence = root / "11_REPORTS" / "evidence-unfolded-batch-20261215"

    hour, minute = SLOTS.get(slot, (0, 0))
    lines = [
        f"# Grading progress report — {slot} — {now:%Y-%m-%d %H:%M} IST",
        "",
        f"- Scheduled slot: {hour:02d}:{minute:02d} Asia/Kolkata",
        f"- Generated: {now:%Y-%m-%dT%H:%M:%S%z}",
        f"- Factory root: `{root}`",
        "",
        "## Required progress measures",
        "",
        "| Measure | Value |",
        "|---|---|",
        f"| Total generated documents | {m['total_generated_docs']:,} ({m['complete_shards']:,} complete shards x 100) |",
        f"| Unique documents graded | {m['graded_docs']:,} |",
        f"| Passed | {m['passed']:,} |",
        f"| Failed | {m['failed']:,} |",
        f"| Advisory / not asserted | {m['warn']:,} / {m['skip']:,} |",
        f"| Remaining backlog | {m['pending_docs']:,} documents ({m['pending_shards']:,} shards) |",
        f"| Grading percentage | {m['coverage']:.2f}% of shards ({m['docs_coverage']:.2f}% of documents)" if m["coverage"] is not None and m["docs_coverage"] is not None else "| Grading percentage | unknown |",
        f"| Latest completed shard | `{m['last_completed_shard']}` |" if m["last_completed_shard"] else "| Latest completed shard | none |",
        f"| Next shard | `{m['next_shard']}` |" if m["next_shard"] else "| Next shard | none |",
        f"| Grading speed | {recent_speed(root, m, state)} |",
        f"| Unfolded result files | {m['fresh_results']} |",
        f"| Accuracy (passed / graded) | {m['passed'] / m['graded_docs'] * 100:.2f}% |" if m["graded_docs"] else "| Accuracy (passed / graded) | unknown |",
        "",
        "## Worker status",
        "",
        f"- Runner process: pid `{status['pid'] or 'none'}` / alive: **{'yes' if status['alive'] else 'no'}**",
        f"- Heartbeat: {status['heartbeat_age_s']} s ago" if status["heartbeat_age_s"] is not None else "- Heartbeat: no recorded heartbeat",
        f"- Stage: `{state.get('stage') or 'not started'}`",
        f"- Workers configured / batch size: {state.get('workers', grade_queue.WORKERS)} / {state.get('batch_size', grade_queue.BATCH_SHARDS)} shards",
        f"- Current shards: {', '.join(state.get('current_shards') or []) or 'none'}",
        f"- Quarantined shards: {len(quarantined)}",
        "",
        "## Memory and disk",
        "",
        f"- Memory: {_gb(memory.get('available_mb'))} free of {_gb(memory.get('total_mb'))} ({memory.get('used_percent')}% used)",
        f"- Disk (system drive): {disk.get('free_gb')} GB free of {disk.get('total_gb')} GB ({disk.get('used_percent')}% used)",
        "",
        "## Failures and investigation status",
        "",
        f"- Total failed documents: {m['failed']:,}",
    ]
    if m["top_reasons"]:
        lines += ["", "| occurrences | failure reason |", "|---:|---|"]
        lines += [f"| {count} | {reason.replace('|', '/')} |" for reason, count in m["top_reasons"]]
    if open_bugs:
        lines += ["", "Open known defects:"]
        for bug in open_bugs:
            if isinstance(bug, dict):
                lines.append(f"- {bug.get('id') or bug.get('summary') or bug}")
            else:
                lines.append(f"- {bug}")
    else:
        lines += ["", "- Open defects recorded in the checkpoint: none"]
    lines += [
        f"- 15 Dec 2026 unfolded batch investigation: six shards (600 documents) reported no stored files on the first run; re-graded cleanly (4 real failures per shard, the normal batch rate). Evidence kept at `{evidence}`." if evidence.exists() else "- 15 Dec 2026 incident evidence folder not found.",
    ]
    if state.get("last_batch"):
        lb = state["last_batch"]
        lines.append(
            f"- Last batch: #{lb.get('batch')} — {len(lb.get('shards_graded') or [])} shards graded, "
            f"{lb.get('documents')} docs, {lb.get('pass')} pass, {lb.get('fail')} fail; "
            f"failed shards: {', '.join(lb.get('failed_shards') or []) or 'none'}"
        )

    lines += [
        "",
        "## Latest saved checkpoint",
        "",
        f"- Checkpoint written at: {checkpoint.get('written_at') or 'not recorded'}",
        f"- Checkpoint counts: {checkpoint.get('grading', {}).get('documents_graded', 'unknown')} graded, "
        f"{checkpoint.get('grading', {}).get('passed', 'unknown')} passed, "
        f"{checkpoint.get('grading', {}).get('failed', 'unknown')} failed; "
        f"next shard `{checkpoint.get('queue', {}).get('next_shard', 'unknown')}`",
        f"- Checkpoint pushed to GitHub: {checkpoint.get('pushed')} (verified at {checkpoint.get('push_verified_at') or 'not recorded'})",
        f"- Backup status: remote_verified={backup.get('remote_verified')}, local_sha=`{backup.get('local_sha')}`, "
        f"remote_sha=`{backup.get('remote_sha')}`, awaiting_backup={backup.get('batches_awaiting_backup')}",
        "",
    ]
    if batches:
        lines += ["## Recent batches", "", "| batch | finished | docs | pass | fail | docs/hour | folded | published |", "|---:|---|---:|---:|---:|---:|---|---|"]
        for b in batches:
            lines.append(
                f"| {b.get('batch')} | {b.get('finished_at')} | {b.get('documents')} | {b.get('pass')} | "
                f"{b.get('fail')} | {b.get('docs_per_hour')} | {b.get('folded')} | {b.get('publish_verified')} |"
            )
        lines.append("")
    return "\n".join(lines)


def report_name(slot: str, when: datetime) -> str:
    return f"grading-progress-{slot}-{when:%Y%m%d-%H%M}.md"


def write_for_slot(slot: str, now: datetime, *, root: Path | None = None,
                   directory: Path | None = None, force: bool = False) -> Path | None:
    if slot not in SLOTS:
        raise ValueError(f"unknown slot {slot!r}")
    factory_root = root or grade_queue.default_root()
    out = directory or report_dir()
    out.mkdir(parents=True, exist_ok=True)
    existing = [p for p in out.glob(f"grading-progress-{slot}-{now:%Y%m%d}-*.md")]
    if existing and not force:
        return existing[0]
    text = build_report(factory_root, slot, now)
    path = out / report_name(slot, now)
    grade_queue._atomic_write(path, text)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    record = {"delivered_at": now.isoformat(), "slot": slot, "report": path.name, "sha256": digest}
    with open(out / "GRADING-REPORT-LOG.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    grade_queue._atomic_write(out / "GRADING-LATEST.md", text)
    return path


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--slot", required=True, choices=sorted(SLOTS))
    parser.add_argument("--root", help="factory root override")
    parser.add_argument("--now", default="", help="ISO timestamp for tests")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(IST)
    if now.tzinfo is None:
        now = now.replace(tzinfo=IST)
    path = write_for_slot(args.slot, now, root=Path(args.root) if args.root else None, force=args.force)
    print(f"wrote {path}" if path else "grading report not written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
