"""Grade completed factory shards concurrently.

    .venv\\Scripts\\python.exe grade_parallel.py --workers 3 --limit 6

``python -m tools.docfactory grade`` runs one shard at a time.  Each shard is
graded in its own sandboxed subprocess (``corpus_run.py`` isolates
``LOCALAPPDATA`` itself), so several shards can be graded at once without
sharing state.  This script does exactly that: it picks completed shards from
the factory root that have not been graded yet, runs up to ``--workers``
``corpus_run.py`` processes concurrently, moves each ``corpus_report.csv`` into
``07_RESULTS/<shard>.csv`` and prints one line per shard.

The shard list is computed once at start, so a generation run may safely keep
adding shards while grading happens.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

try:
    from tools.docfactory import REPO_ROOT  # noqa: F401  (kept for parity with grade)
    from tools.docfactory.config import default_root
    from tools.docfactory.plan import plan, shard_dir
    from tools.docfactory.state import shard_marker
except ImportError:
    def default_root() -> Path:
        import os
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "CAUnpackerTestFactory"


RESULTS_DIR = "07_RESULTS"
REGRESSION_DIR = "08_REGRESSION"
REPORT_NAME = "corpus_report.csv"
HTML_NAME = "corpus_report.html"


def _pending(root: Path, target: int, shard_size: int, seed: int, limit: int, offset: int = 0) -> list[Path]:
    results = root / RESULTS_DIR
    archived = root / REGRESSION_DIR
    chosen: list[Path] = []
    for spec in plan(target, shard_size=shard_size, seed=seed):
        directory = shard_dir(root, spec)
        if shard_marker(directory) is None:
            continue  # not generated yet
        # Already graded now, or graded earlier and rotated into the archive:
        # re-grading either would spend the machine's time on the same answer.
        if (results / f"{spec.name}.csv").exists():
            continue
        if (archived / f"{spec.name}.csv").exists():
            continue
        chosen.append(directory)
    # The first shards in the plan may be inside a grade that is already
    # running elsewhere; --offset walks past them instead of racing it.
    if offset:
        chosen = chosen[offset:]
    if limit:
        chosen = chosen[:limit]
    return chosen


def _run_with_timeout(command: list[str], timeout: float, cwd: Path) -> tuple[int, str, str]:
    """Run a grading subprocess; on timeout, kill its whole tree.

    ``corpus_run`` may spawn worker children of its own, so the direct kill
    that ``subprocess.run(timeout=...)`` performs is not enough: orphaned
    grandchildren would keep burning CPU long after the batch moved on.
    ``taskkill /T`` reaches every descendant.
    """

    process = subprocess.Popen(
        command,
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
        )
        return 124, "", ""
    return process.returncode, stdout or "", stderr or ""


def _grade_one(directory: Path, timeout: float) -> tuple[str, int, str]:
    try:
        code, stdout, stderr = _run_with_timeout(
            [sys.executable, str(ROOT / "corpus_run.py"), "--out", str(directory)],
            timeout,
            ROOT,
        )
    except subprocess.TimeoutExpired:
        return directory.name, 124, f"timed out after {int(timeout)} s; no result written"
    except Exception as exc:  # noqa: BLE001 - one shard must not stop the batch
        return directory.name, -1, f"{type(exc).__name__}: {exc}"
    report = directory / REPORT_NAME
    destination = directory.parent.parent / RESULTS_DIR / f"{directory.name}.csv"
    tail = ""
    if report.exists():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(report), str(destination))
        tail = destination.name
    # The HTML gallery belongs to the console, not to the shard folder: the
    # shard should hold documents and truth only, exactly like cmd_grade.
    (directory / HTML_NAME).unlink(missing_ok=True)
    if code != 0:
        lines = stdout.strip().splitlines()
        tail = lines[-1] if lines else stderr.strip()[-200:]
    return directory.name, code, tail


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # pragma: no cover
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", help="factory root (default: %%LOCALAPPDATA%%\\CAUnpackerTestFactory)")
    parser.add_argument("--target", type=int, default=20_000_000)
    parser.add_argument("--shard-size", type=int, default=100)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--limit", type=int, default=0, help="stop after N shards")
    parser.add_argument("--offset", type=int, default=0, help="skip the first N ungraded shards (they may belong to a grade already running)")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=900.0, help="seconds per shard")
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser().resolve() if args.root else default_root().resolve()
    pending = _pending(root, args.target, args.shard_size, args.seed, args.limit, args.offset)
    if not pending:
        print("Nothing to grade: every generated shard already has a result.")
        return 0

    print(f"Grading {len(pending)} shard(s) with {args.workers} worker(s)")
    failures = 0
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(_grade_one, directory, args.timeout) for directory in pending]
        for future in futures:
            name, code, tail = future.result()
            print(f"{name}: exit {code} {tail}", flush=True)
            if code != 0:
                failures += 1
    print(f"Graded {len(pending)} shard(s); {failures} reported a failure")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
