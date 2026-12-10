"""Command line for the synthetic document factory.

    python -m tools.docfactory plan      --target 500
    python -m tools.docfactory generate  --target 500 --shard-size 100 --workers 2
    python -m tools.docfactory status
    python -m tools.docfactory verify    --hashes --limit 5
    python -m tools.docfactory export
    python -m tools.docfactory grade     --limit 1

Nothing is written into the repository: the default root is
``%LOCALAPPDATA%\\CAUnpackerTestFactory``.
"""

from __future__ import annotations

import argparse
import csv
import json
import multiprocessing
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import REPO_ROOT
from .config import (
    DEFAULT_SEED,
    DEFAULT_SHARD_SIZE,
    DEFAULT_MIN_FREE_BYTES,
    PLANNED_TOTAL,
    default_root,
)
from .generate import NotEnoughSpace, generate_shard, marker_matches_spec, pool_result_action, verify_shard, worker_job
from .plan import describe, plan, shard_dir
from .state import (
    DOCUMENTS_INDEX,
    FactoryBusy,
    FactoryLock,
    MARKER_NAME,
    initial_state,
    load_state,
    read_index,
    record_failure,
    record_shard,
    shard_marker,
)


def _root(args: argparse.Namespace) -> Path:
    return Path(args.root).expanduser().resolve() if args.root else default_root().resolve()


def _human(number: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if number < 1024 or unit == "TB":
            return f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.1f} TB"


def cmd_plan(args: argparse.Namespace) -> int:
    info = describe(args.target, shard_size=args.shard_size, seed=args.seed)
    print(f"Target {info['target']:,} of {info['planned_total']:,} planned documents")
    print(
        f"Supported allocation: {info['supported_total']:,} documents in "
        f"{info['shard_count']:,} shards of up to {info['shard_size']} "
        f"(seed {info['seed']})"
    )
    print()
    print(f"{'category':<24}{'status':<12}{'documents':>12}{'shards':>9}  limitation")
    for key, row in info["categories"].items():
        print(
            f"{key:<24}{row['status']:<12}{row['documents']:>12,}{row['shards']:>9}  "
            f"{row['limitation'][:60]}"
        )
    if args.json:
        print()
        print(json.dumps(info, indent=2))
    return 0


def _pending(root: Path, target: int, shard_size: int, seed: int) -> list:
    specs = plan(target, shard_size=shard_size, seed=seed)
    pending = []
    for spec in specs:
        marker = shard_marker(shard_dir(root, spec))
        if marker is None:
            pending.append(spec)
        elif not marker_matches_spec(marker, spec):
            raise ValueError(f"{spec.name} already exists with different plan settings; use a new factory root.")
    return pending


def cmd_generate(args: argparse.Namespace) -> int:
    root = _root(args)
    root.mkdir(parents=True, exist_ok=True)
    min_free = int(args.min_free_gb * 1024**3)

    with FactoryLock(root):
        state = load_state(root)
        if state is None:
            state = initial_state(seed=args.seed, shard_size=args.shard_size, target=args.target, root=root)
        else:
            if any(state.get(key) != getattr(args, key) for key in ("seed", "shard_size", "target")):
                print(
                    f"{root} holds a run with seed {state.get('seed')}, shard size "
                    f"{state.get('shard_size')} and target {state.get('target')}; use those values or a new --root.",
                    file=sys.stderr,
                )
                return 2
            if args.new_run:
                print(f"--new-run ignored: {root} already holds {state.get('documents', 0):,} documents")
                return 2

        try:
            pending = _pending(root, args.target, args.shard_size, args.seed)
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 2
        if args.limit:
            pending = pending[: args.limit]
        if not pending:
            print(f"Nothing to do: all planned shards in {root} are complete.")
            _print_totals(state)
            return 0

        started = time.perf_counter()
        done = 0
        failed = 0
        if args.workers > 1:
            jobs = [(str(root), spec, min_free) for spec in pending]
            context = multiprocessing.get_context("spawn")
            with context.Pool(args.workers) as pool:
                for result in pool.imap_unordered(worker_job, jobs):
                    action = pool_result_action(result)
                    if action == "stop":
                        print(f"Stopping: {result['error']}", file=sys.stderr)
                        pool.terminate()
                        break
                    if action == "done":
                        marker = result["marker"]
                        record_shard(root, state, marker)
                        done += 1
                        _progress(done, len(pending), marker, started)
                    else:
                        record_failure(root, state, shard=result["shard"], error=result["error"])
                        failed += 1
                        print(f"FAILED {result['shard']}: {result['error']}", file=sys.stderr)
        else:
            for spec in pending:
                try:
                    marker = generate_shard(root, spec, min_free_bytes=min_free)
                except NotEnoughSpace as exc:
                    print(f"Stopping: {exc}", file=sys.stderr)
                    break
                except Exception as exc:  # noqa: BLE001 - one shard must not stop the run
                    record_failure(root, state, shard=spec.name, error=f"{type(exc).__name__}: {exc}")
                    failed += 1
                    print(f"FAILED {spec.name}: {type(exc).__name__}: {exc}", file=sys.stderr)
                    continue
                record_shard(root, state, marker)
                done += 1
                _progress(done, len(pending), marker, started)

    elapsed = time.perf_counter() - started
    print()
    print(
        f"Generated {done} shard(s) in {elapsed:.1f}s "
        f"({state.get('documents', 0):,} documents, {_human(state.get('bytes', 0))} total)"
    )
    if failed:
        print(f"{failed} shard(s) failed; see state.json", file=sys.stderr)
    return 1 if failed else 0


def _progress(position: int, total: int, marker: dict, started: float) -> None:
    elapsed = max(time.perf_counter() - started, 0.001)
    rate = position / elapsed
    remaining = (total - position) / rate if rate else 0
    print(
        f"[{position}/{total}] {marker['shard']} {marker['category']:<18} "
        f"{marker['count']:>4} docs {_human(marker['bytes']):>9} "
        f"{marker['duration_s']:>6.2f}s  {rate * 60:.0f} docs/min  eta {remaining / 60:.1f} min",
        flush=True,
    )


def _print_totals(state: dict) -> None:
    print(
        f"documents {state.get('documents', 0):,}  shards {state.get('shards_done', 0):,}  "
        f"size {_human(state.get('bytes', 0))}  failures {state.get('shards_failed', 0)}"
    )


def cmd_status(args: argparse.Namespace) -> int:
    root = _root(args)
    state = load_state(root)
    if state is None:
        print(f"No factory run in {root}.")
        return 2
    _print_totals(state)
    print(f"seed {state['seed']}  shard size {state['shard_size']}  target {state['target']:,}")
    print(f"last shard {state.get('last_shard')}  updated {state.get('updated')}")
    documents = root / "02_GENERATED_DOCUMENTS"
    if documents.exists():
        used = sum(path.stat().st_size for path in documents.rglob("*") if path.is_file())
        print(f"on disk {_human(used)} in {documents}")
        free = shutil.disk_usage(root).free
        print(f"free space {_human(free)}")
    counts: dict[str, int] = {}
    for record in read_index(root):
        counts[record["category"]] = counts.get(record["category"], 0) + int(record.get("count") or 0)
    for category, count in sorted(counts.items()):
        print(f"  {category:<24}{count:>12,}")
    if state.get("failures"):
        print("recent failures:")
        for failure in state["failures"][-5:]:
            print(f"  {failure['shard']}: {failure['error']}")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    root = _root(args)
    records = read_index(root)
    if args.limit:
        records = records[: args.limit]
    if not records:
        print(f"No completed shards in {root}.")
        return 2
    problems: list[str] = []
    checked = 0
    for record in records:
        directory = root / record["path"]
        problems.extend(verify_shard(directory, hashes=args.hashes))
        checked += int(record.get("count") or 0)
    print(f"Checked {len(records)} shard(s), {checked:,} documents, hashes={'yes' if args.hashes else 'no'}")
    if problems:
        for problem in problems[:50]:
            print(f"  {problem}", file=sys.stderr)
        print(f"{len(problems)} problem(s)", file=sys.stderr)
        return 1
    print("Every file matches its manifest.")
    return 0


def cmd_export(args: argparse.Namespace) -> int:
    root = _root(args)
    records = read_index(root)
    target = root / DOCUMENTS_INDEX
    target.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with target.open("w", encoding="utf-8") as handle:
        for record in records:
            manifest = root / record["path"] / "manifest.json"
            if not manifest.exists():
                continue
            payload = json.loads(manifest.read_text(encoding="utf-8"))
            for entry in payload.get("files") or []:
                handle.write(json.dumps(entry, sort_keys=True) + "\n")
                written += 1
    print(f"Wrote {written:,} document records to {target}")
    return 0


def report_is_current(destination: Path, marker: Path) -> bool:
    """True when a shard already has a report newer than its completion marker.

    Re-grading a long batch must pick up where it stopped, not start over, so a
    finished report counts as done unless the shard itself changed afterwards.
    """
    try:
        return destination.stat().st_mtime >= marker.stat().st_mtime
    except OSError:
        return False


def cmd_grade(args: argparse.Namespace) -> int:
    root = _root(args)
    records = read_index(root)
    if args.shard:
        wanted = set(args.shard)
        records = [record for record in records if record["shard"] in wanted]
    if args.limit:
        records = records[: args.limit]
    if not records:
        print(f"No completed shards in {root}.")
        return 2
    results = root / "07_RESULTS"
    results.mkdir(parents=True, exist_ok=True)
    failures = 0
    graded = 0
    skipped = 0
    for record in records:
        directory = root / record["path"]
        destination = results / f"{record['shard']}.csv"
        field_destination = results / f"{record['shard']}.field-accuracy.json"
        marker = directory / MARKER_NAME
        if (
            not args.force
            and destination.exists()
            and marker.exists()
            and report_is_current(destination, marker)
            and report_is_current(field_destination, marker)
        ):
            # A finished report is as good as a finished shard: re-grading a
            # long batch must pick up where it stopped, not start over.
            skipped += 1
            continue
        # ``--timeout`` is the per-folder ceiling inside corpus_run, which
        # records a hang against that folder and moves on.  Reusing it as the
        # ceiling for the whole shard killed the run before the report was
        # written, so one slow OCR-heavy folder lost every other shard too.
        command = [
            sys.executable,
            str(REPO_ROOT / "corpus_run.py"),
            "--out",
            str(directory),
            "--timeout",
            str(args.timeout),
        ]
        try:
            completed = subprocess.run(
                command, cwd=str(REPO_ROOT), capture_output=True, text=True
            )
            stdout = completed.stdout or ""
            stderr = completed.stderr or ""
            code = completed.returncode
        except OSError as error:  # the interpreter itself could not start
            stdout, stderr, code = "", f"{type(error).__name__}: {error}", 1
        report = directory / "corpus_report.csv"
        if report.exists():
            shutil.move(str(report), destination)
        field_report = directory / "corpus_field_accuracy.json"
        if field_report.exists():
            shutil.move(str(field_report), field_destination)
        # corpus_run also writes an HTML gallery into the folder it graded; the
        # shard folder should hold documents and truth, nothing else.
        (directory / "corpus_report.html").unlink(missing_ok=True)
        tail = stdout.strip().splitlines()[-1:] or [stderr.strip()[-200:]]
        print(f"{record['shard']}: exit {code} {tail[0] if tail else ''}", flush=True)
        graded += 1
        if code != 0:
            failures += 1
    print(
        f"Graded {graded} shard(s); {failures} reported a failure; "
        f"{skipped} already had a report",
        flush=True,
    )
    return 1 if failures else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="docfactory", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subparsers = parser.add_subparsers(dest="command", required=True)

    def common(sub: argparse.ArgumentParser) -> None:
        sub.add_argument("--root", help="factory root (default: %%LOCALAPPDATA%%\\CAUnpackerTestFactory)")
        sub.add_argument("--seed", type=int, default=DEFAULT_SEED)

    plan_parser = subparsers.add_parser("plan", help="show the allocation and shard count")
    common(plan_parser)
    plan_parser.add_argument("--target", type=int, default=PLANNED_TOTAL)
    plan_parser.add_argument("--shard-size", type=int, default=DEFAULT_SHARD_SIZE)
    plan_parser.add_argument("--json", action="store_true")
    plan_parser.set_defaults(func=cmd_plan)

    generate_parser = subparsers.add_parser("generate", help="generate pending shards")
    common(generate_parser)
    generate_parser.add_argument("--target", type=int, default=PLANNED_TOTAL)
    generate_parser.add_argument("--shard-size", type=int, default=DEFAULT_SHARD_SIZE)
    generate_parser.add_argument("--limit", type=int, default=0, help="stop after N shards")
    generate_parser.add_argument("--workers", type=int, default=1)
    generate_parser.add_argument("--min-free-gb", type=float, default=DEFAULT_MIN_FREE_BYTES / 1024**3)
    generate_parser.add_argument("--new-run", action="store_true")
    generate_parser.set_defaults(func=cmd_generate)

    status_parser = subparsers.add_parser("status", help="counters, disk use and failures")
    common(status_parser)
    status_parser.set_defaults(func=cmd_status)

    verify_parser = subparsers.add_parser("verify", help="check files against their manifests")
    common(verify_parser)
    verify_parser.add_argument("--hashes", action="store_true")
    verify_parser.add_argument("--limit", type=int, default=0)
    verify_parser.set_defaults(func=cmd_verify)

    export_parser = subparsers.add_parser("export", help="stream every document record to one JSONL")
    common(export_parser)
    export_parser.set_defaults(func=cmd_export)

    grade_parser = subparsers.add_parser("grade", help="run the engine over completed shards")
    common(grade_parser)
    grade_parser.add_argument("--shard", action="append", default=[])
    grade_parser.add_argument("--limit", type=int, default=0)
    grade_parser.add_argument("--timeout", type=float, default=900.0)
    grade_parser.add_argument(
        "--force", action="store_true", help="re-grade shards that already have a report"
    )
    grade_parser.set_defaults(func=cmd_grade)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # pragma: no cover - consoles without reconfigure
        pass
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except FactoryBusy as exc:
        print(str(exc), file=sys.stderr)
        return 3


if __name__ == "__main__":
    raise SystemExit(main())
