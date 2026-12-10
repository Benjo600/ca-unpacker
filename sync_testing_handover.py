"""Render or check the tracked QA handover snapshot without touching factory data."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

START = "<!-- checkpoint-snapshot:start -->"
END = "<!-- checkpoint-snapshot:end -->"
ROOT = Path(__file__).resolve().parent


def render(checkpoint):
    corpus = checkpoint["corpus"]
    grading = checkpoint["grading"]
    queue = checkpoint["queue"]
    baseline_at = datetime.fromisoformat(grading["baseline_written_at_utc"])
    if baseline_at.utcoffset() is None:
        raise ValueError("baseline timestamp must include a UTC offset")
    rows = [
        ("Grade baseline recorded at", baseline_at.isoformat(timespec="seconds")),
        ("Complete corpus shards", f'{corpus["shards_complete_on_disk"]:,}'),
        ("Documents generated", f'{corpus["documents_generated_verified"]:,}'),
        ("Documents graded (includes pilot)", f'{grading["documents_graded"]:,}'),
        ("Passed / failed", f'{grading["passed"]:,} / {grading["failed"]:,}'),
        ("Accuracy under the recorded grading checks", f'{grading["accuracy"]:.2%}'),
        ("Corpus shards graded", f'{grading["shards_graded"]:,}'),
        ("Pending corpus shards", f'{queue["pending_shards"]:,}'),
        ("Pending corpus documents", f'{queue["pending_documents"]:,}'),
        ("Corpus shard coverage", f'{queue["coverage_graded_shards_over_complete_shards"]:.2%}'),
        ("Next corpus shard", f'`{queue["next_shard"]}`'),
        ("Documents independently field-verified", "Not recorded in this checkpoint"),
    ]
    return "\n".join([
        START,
        "| Measure | Recorded value |",
        "|---|---:|",
        *(f"| {label} | {value} |" for label, value in rows),
        END,
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--write", action="store_true")
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "ANTARDOC_TESTING_CHECKPOINT.json")
    parser.add_argument("--handover", type=Path, default=ROOT / "ANTARDOC_TESTING_HANDOVER.md")
    args = parser.parse_args()
    try:
        snapshot = render(json.loads(args.checkpoint.read_text(encoding="utf-8")))
        handover = args.handover.read_text(encoding="utf-8")
        if handover.count(START) != 1 or handover.count(END) != 1:
            raise ValueError("expected exactly one snapshot marker pair in the handover")
        start = handover.index(START)
        end = handover.index(END) + len(END)
        if end - len(END) <= start:
            raise ValueError("snapshot end marker precedes the start marker")
        output = handover[:start] + snapshot + handover[end:]
        if handover != output:
            if args.check:
                print("Handover snapshot differs from the checkpoint; rerun with --write.", file=sys.stderr)
                return 1
            args.handover.write_text(output, encoding="utf-8")
    except (OSError, KeyError, ValueError, TypeError) as error:
        print(f"Cannot sync handover: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
