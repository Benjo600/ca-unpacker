"""Daily progress report for the document factory run.

Self-contained and offline: no network access anywhere in this script.  It
reads the factory root (default ``%LOCALAPPDATA%\\CAUnpackerTestFactory``,
overridable with ``--factory-root`` or the ``CA_FACTORY_ROOT`` environment
variable) and writes one markdown report:

    python daily_report.py [--factory-root PATH] [--out PATH] [--git-days N]

Sections: generation counters plus the planned-vs-supported allocation,
the latest grade baseline, top failure reasons, and recent git work.  The
script tolerates a missing baseline, missing individual counters and a
missing ``git`` binary, but exits non-zero when the factory root has no
state at all (no ``12_CHECKPOINTS/state.json``).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent

GENERATED_VS_PROCESSED_NOTE = (
    "> **Counting note â€” generated vs processed:** *documents generated* counts files the "
    "factory wrote to disk. *Documents successfully processed (graded)* counts only the "
    "documents the engine actually graded in the regression run. A generated document can "
    "still fail grading, so these two numbers measure different stages and must never be "
    "conflated."
)


def default_factory_root() -> Path:
    """Same rule as tools.docfactory.config.default_root, without the import."""
    override = os.environ.get("CA_FACTORY_ROOT")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "CAUnpackerTestFactory"


def default_out_path(factory_root: Path, now: datetime) -> Path:
    stamp = now.strftime("%Y%m%d-%H%M")
    return Path(factory_root) / "11_REPORTS" / f"daily-{stamp}.md"


def _load_json(path: Path) -> dict | None:
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _fmt(value) -> str:
    """Human value for a counter that may be missing or unreadable."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "unknown"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.2f}"


def _pct(value) -> str:
    """Percent for a baseline accuracy that may be a fraction or missing."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return "unknown"
    fraction = value * 100 if value <= 1 else value
    return f"{fraction:.2f}%"


def _bytes(value) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return "unknown"
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            return f"{size:,.1f} {unit}"
        size /= 1024
    return "unknown"


def _git(args: list[str]) -> str | None:
    """Run a git command in the repo, tolerating git absence or failure."""
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


# The full programme the factory plans for.  The state checkpoint's target is
# written when a run starts; an early short run left a small one behind, and
# reports quoting it described a 24-shard plan for a machine with 11,000+
# shards on disk.  A target smaller than the documents already generated
# cannot be the running plan.
FULL_PROGRAMME_TARGET = 20_000_000


def _effective_target(state: dict) -> tuple[int | None, str]:
    """The checkpoint's target, or the full-programme target when it is stale."""

    target = state.get("target")
    documents = state.get("documents")
    if isinstance(target, bool) or not isinstance(target, int) or target <= 0:
        return None, (
            "- Target unknown in the state checkpoint, so no allocation was computed."
        )
    if (
        isinstance(documents, int)
        and not isinstance(documents, bool)
        and documents > target
    ):
        return FULL_PROGRAMME_TARGET, (
            f"- The checkpoint's target ({target:,}) predates the current run "
            f"(it is smaller than the {documents:,} documents already on disk), so the "
            f"allocation below uses the full-programme target ({FULL_PROGRAMME_TARGET:,})."
        )
    return target, ""


def _storage_per_document(state: dict) -> str:
    """Actual storage per generated document, so growth is predictable."""

    documents = state.get("documents")
    size = state.get("bytes")
    if (
        not isinstance(documents, int)
        or isinstance(documents, bool)
        or documents <= 0
        or not isinstance(size, int)
        or size <= 0
    ):
        return "unknown"
    per_doc = size / documents
    if per_doc >= 1024:
        return f"{per_doc / 1024:.1f} KB"
    return f"{per_doc:.0f} bytes"


def _run_target_line(state: dict) -> str:
    target, note = _effective_target(state)
    if target is None:
        return "- Run target: unknown"
    checkpoint = state.get("target")
    if isinstance(checkpoint, int) and checkpoint != target:
        return f"- Run target: {target:,} (the checkpoint's {checkpoint:,} predates this run)"
    return f"- Run target: {target:,}"


def _plan_block(state: dict) -> list[str]:
    """Planned-vs-supported allocation, or a clear note when unavailable."""
    lines = ["", "### Planned vs supported allocation", ""]
    try:
        from tools.docfactory.plan import describe
    except Exception as exc:  # outside the repo, or broken plan module
        return lines + [
            f"- Allocation details not available here ({exc.__class__.__name__}: {exc})."
        ]
    target, note = _effective_target(state)
    if target is None:
        return lines + [note]
    if note:
        lines.append(note)
    kwargs: dict = {}
    shard_size = state.get("shard_size")
    if isinstance(shard_size, int) and not isinstance(shard_size, bool) and shard_size > 0:
        kwargs["shard_size"] = shard_size
    seed = state.get("seed")
    if isinstance(seed, int) and not isinstance(seed, bool):
        kwargs["seed"] = seed
    try:
        data = describe(target, **kwargs)
    except Exception as exc:
        return lines + [f"- Allocation could not be computed ({exc.__class__.__name__}: {exc})."]
    lines.append(f"- Planned grand total: {data['planned_total']:,} documents (full programme)")
    lines.append(
        f"- Supported in this run: {data['supported_total']:,} of {target:,} requested documents"
    )
    lines.append(
        f"- Shards planned: {data['shard_count']:,} (shard size {data['shard_size']}, seed {data['seed']})"
    )
    lines += [
        "",
        "| Category | Full-plan target | This run | Shards | Status |",
        "| --- | ---: | ---: | ---: | --- |",
    ]
    unsupported = []
    for category in data["categories"].values():
        if category["status"] == "supported" and category["documents"]:
            lines.append(
                f"| {category['label']} | {category['planned']:,} | "
                f"{category['documents']:,} | {category['shards']} | {category['status']} |"
            )
        else:
            unsupported.append(category)
    for category in unsupported:
        limitation = category["limitation"] or "no generator yet"
        lines.append(f"- {category['label']}: {category['status']} â€” {limitation}")
    return lines


def _testing_block(baseline: dict | None) -> list[str]:
    lines = ["", "## Testing â€” latest grade baseline", ""]
    if baseline is None:
        lines += [
            "- Documents successfully processed (graded): unknown",
            "- Grade baseline: not found (no 08_REGRESSION/baseline.json), so accuracy is unknown.",
        ]
        return lines
    lines.append(f"- Baseline graded at: {baseline.get('graded_at') or 'unknown'}")
    lines.append(f"- Documents successfully processed (graded): {_fmt(baseline.get('documents'))}")
    lines.append(f"- Pass: {_fmt(baseline.get('pass'))}")
    lines.append(f"- Fail: {_fmt(baseline.get('fail'))}")
    lines.append(f"- Warn: {_fmt(baseline.get('warn'))}")
    lines.append(f"- Skip: {_fmt(baseline.get('skip'))}")
    lines.append(f"- Overall accuracy: {_pct(baseline.get('accuracy'))}")
    by_family = baseline.get("by_family")
    if not isinstance(by_family, list) or not by_family:
        lines.append("- Per-family accuracy: unknown (no by_family data in the baseline).")
        return lines
    lines += [
        "",
        "| Family | Graded | Pass | Fail | Warn | Skip | Accuracy |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for family in by_family:
        if not isinstance(family, dict):
            continue
        lines.append(
            "| {} | {} | {} | {} | {} | {} | {} |".format(
                family.get("family") or "?",
                _fmt(family.get("documents")),
                _fmt(family.get("pass")),
                _fmt(family.get("fail")),
                _fmt(family.get("warn")),
                _fmt(family.get("skip")),
                _pct(family.get("accuracy")),
            )
        )
    return lines


def _defects_block(baseline: dict | None) -> list[str]:
    lines = ["", "## Defects â€” top failure reasons", ""]
    reasons = (baseline or {}).get("failure_reasons")
    if not isinstance(reasons, list) or not reasons:
        lines.append("- None recorded in the baseline.")
        return lines
    ranked = sorted(
        (reason for reason in reasons if isinstance(reason, dict)),
        key=lambda reason: -(reason.get("count") or 0),
    )[:10]
    if not ranked:
        lines.append("- None recorded in the baseline.")
        return lines
    for position, reason in enumerate(ranked, 1):
        lines.append(
            f"{position}. {reason.get('reason') or 'unknown reason'} â€” "
            f"{_fmt(reason.get('count'))} document(s)"
        )
    return lines


def _recent_work_block(git_days: int, now: datetime) -> list[str]:
    lines = ["", f"## Recent work (last {git_days} day(s))", ""]
    since = (now - timedelta(days=max(0, git_days))).strftime("%Y-%m-%dT%H:%M:%S")
    log = _git(["log", "--oneline", f"--since={since}"])
    if log:
        lines += [f"- {line}" for line in log.splitlines()]
    else:
        lines.append("- No commits recorded in this window (or git is unavailable).")
    return lines


def build_report(
    factory_root: Path,
    git_days: int = 1,
    now: datetime | None = None,
    state: dict | None = None,
    baseline: dict | None = None,
) -> str:
    """Assemble the markdown report; never touches the network."""
    now = now or datetime.now().astimezone()
    root = Path(factory_root)
    if state is None:
        state = _load_json(root / "12_CHECKPOINTS" / "state.json") or {}
    if baseline is None:
        baseline = _load_json(root / "08_REGRESSION" / "baseline.json")

    branch = _git(["rev-parse", "--abbrev-ref", "HEAD"]) or "unknown"
    lines = [
        f"# Daily factory report â€” {now:%Y-%m-%d %H:%M} ({now:%Z})",
        "",
        f"- Git branch: {branch}",
        f"- Factory root: {root}",
        "",
        GENERATED_VS_PROCESSED_NOTE,
        "",
        "## Generation (files written to disk)",
        "",
        f"- Documents generated: {_fmt(state.get('documents'))}",
        f"- Shards done: {_fmt(state.get('shards_done'))}",
        f"- Shard failures: {_fmt(state.get('shards_failed'))}",
        f"- Bytes on disk: {_bytes(state.get('bytes'))}",
        f"- Storage per document: {_storage_per_document(state)}",
        _run_target_line(state),
    ]
    lines += _plan_block(state)
    lines += _testing_block(baseline)
    lines += _defects_block(baseline)
    lines += _recent_work_block(git_days, now)
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--factory-root", help="document factory root (default: CA_FACTORY_ROOT or %LOCALAPPDATA%\\CAUnpackerTestFactory)")
    parser.add_argument("--out", help="report path (default: <factory-root>/11_REPORTS/daily-<YYYYMMDD-HHMM>.md)")
    parser.add_argument("--git-days", type=int, default=1, help="days of git history to include (default: 1)")
    args = parser.parse_args(argv)

    root = Path(args.factory_root) if args.factory_root else default_factory_root()
    state_path = root / "12_CHECKPOINTS" / "state.json"
    if not state_path.is_file():
        print(f"error: no factory state found at {state_path}; nothing to report", file=sys.stderr)
        return 2

    now = datetime.now().astimezone()
    report = build_report(root, git_days=max(0, args.git_days), now=now)
    out = Path(args.out) if args.out else default_out_path(root, now)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

