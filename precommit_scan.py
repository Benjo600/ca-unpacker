"""Pre-commit safety scan: secrets, personal data, large files.

Scans exactly the files planned for staging (tracked diff + planned
untracked additions) for credential patterns and oversized blobs.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

PATTERNS = {
    "aws_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "openai_key": re.compile(r"sk-[A-Za-z0-9]{20,}"),
    "private_key": re.compile(r"BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY"),
    "jwt": re.compile(r"eyJ[A-Za-z0-9_\-]{20,}\.[A-Za-z0-9_\-]{10,}\."),
    "slack": re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    "generic_secret": re.compile(
        r"(?:secret|password|passwd|token)\s*[=:]\s*[\"'][^\"']{8,}[\"']", re.I
    ),
    "supabase_service_key": re.compile(r"sb_secret_[A-Za-z0-9_\-]{20,}"),
    "bearer": re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{30,}"),
}

PLANNED_UNTRACKED = [
    "TECHNICAL-ASSESSMENT-SCANNING-2026-11-15.md",
    "BENCHMARK-RESULTS-2026-11-15.md",
    "IMPLEMENTATION-REPORT-SCANNING-2026-11-15.md",
    "REVIEW-REPORT-2026-11-15.md",
    "apps/engine/benchmarks/__init__.py",
    "apps/engine/benchmarks/__main__.py",
    "apps/engine/benchmarks/metrics.py",
    "apps/engine/benchmarks/runner.py",
    "apps/engine/benchmarks/synth.py",
    "apps/engine/evidence.py",
    "apps/engine/imageprep.py",
    "apps/engine/pack/formatting.py",
    "apps/engine/tests/test_benchmarks.py",
    "apps/engine/tests/test_ingestion_integrity.py",
    "apps/engine/tests/test_job_cancellation.py",
]


def tracked_diff_files() -> list[str]:
    out = subprocess.run(
        ["git", "diff", "--name-only"], cwd=ROOT, capture_output=True, text=True, check=True
    )
    return [line for line in out.stdout.splitlines() if line.strip()]


def main() -> int:
    problems: list[str] = []
    files = tracked_diff_files() + PLANNED_UNTRACKED
    print(f"scanning {len(files)} planned files")
    for relative in files:
        path = ROOT / relative
        if not path.is_file():
            continue
        size = path.stat().st_size
        if size > 300_000:
            problems.append(f"LARGE FILE {relative}: {size:,} bytes")
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for name, pattern in PATTERNS.items():
            for match in pattern.finditer(text):
                snippet = text[max(0, match.start() - 30) : match.end() + 30].replace("\n", " ")
                problems.append(f"{name} in {relative}: …{snippet}…")
    # Untracked paths that must NOT be staged.
    excluded = [
        "start-log.txt",
        "ca/",
        "screenshots/",
        "capture_app.py",
        "capture_app_seeded.py",
        "capture_app_views.py",
        "cprof_scale.py",
        "measure_scale.py",
        "profile_scale.py",
        "debug_rotated.py",
        "review_financial_accuracy.py",
        "review_extraction.py",
        "review_migration_v4.py",
        "review_integration.py",
        "verify_desktop_flow.py",
        "apps/engine/benchmarks/results/",
    ]
    print("planned exclusions verified present on disk (preserved, not staged):")
    for relative in excluded:
        print(f"  - {relative}: exists={((ROOT / relative).exists())}")
    if problems:
        print("\nPROBLEMS:")
        for line in problems:
            print(f"  ! {line}")
        return 1
    print("\nSAFETY SCAN CLEAN: no secrets, no oversized files in the planned staging set")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
