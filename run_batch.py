"""One batch, end to end: grade a slice, fold it, publish the checkpoint.

    python run_batch.py [--limit 12] [--workers 2]

This is the only supported way to advance the queue.  It exists because a day
of grading once ran without its checkpoint ever reaching GitHub: folding and
publishing are now one command, so a completed batch cannot stop halfway.

Exit codes: 0 batch graded and checkpoint verified on the remote; 1 the batch
reported a document failure (the checkpoint is still published); 2 the
checkpoint could not be verified on GitHub (grading is unaffected and the queue
may continue, but the backup status file names the error).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent


def run(command: list[str]) -> int:
    print(f"+ {' '.join(command[1:])}", flush=True)
    return subprocess.run(command, cwd=str(REPO)).returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=12, help="shards in this batch")
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--root", help="factory root (default: %%LOCALAPPDATA%%\\CAUnpackerTestFactory)")
    args = parser.parse_args(argv)

    grade = [sys.executable, "grade_parallel.py", "--limit", str(args.limit), "--workers", str(args.workers)]
    if args.root:
        grade += ["--root", args.root]
    graded = run(grade)

    fold = [sys.executable, "factory_report.py"]
    if args.root:
        fold += ["--root", args.root]
    folded = run(fold)

    if folded not in (0, 1):
        print("fold failed; checkpoint not published", file=sys.stderr)
        return 2
    if graded != 0 and graded != 1:
        print(f"grading exited {graded}; results that finished were still folded", file=sys.stderr)
    return 0 if graded == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
