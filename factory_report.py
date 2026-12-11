"""Aggregate the document factory's graded results into quality metrics.

    .venv\\Scripts\\python.exe factory_report.py                 # aggregate what is graded
    .venv\\Scripts\\python.exe factory_report.py --baseline      # compare with the previous run

Reads every per-shard grade CSV in ``07_RESULTS`` of the factory root
(default ``%LOCALAPPDATA%\\CAUnpackerTestFactory``), computes module-wise
accuracy, stores a baseline snapshot in ``08_REGRESSION`` and writes a human
report into ``11_REPORTS``.

Skipped cases (missing OCR engine, for example) are excluded from the accuracy
denominator but always reported separately, so the denominator is never
silently shrunk.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from tools.docfactory.field_accuracy import FIELD_LABELS, REPORT_FIELDS, summarize_fields

REPO_ROOT = Path(__file__).resolve().parent

try:
    from tools.docfactory.config import default_root
except ImportError:  # run from the repo root without the package importable
    def default_root() -> Path:
        import os
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "CAUnpackerTestFactory"

RESULTS_DIR = "07_RESULTS"
REGRESSION_DIR = "08_REGRESSION"
REPORTS_DIR = "11_REPORTS"
BASELINE_FILE = "baseline.json"
SUPERVISOR_FILE = "SUPERVISOR.json"
PASS, FAIL, WARN, SKIP = "pass", "fail", "warn", "skip"


def load_rows(results_dir: Path) -> list[dict]:
    rows: list[dict] = []
    for path in sorted(results_dir.glob("*.csv")):
        with path.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                row["shard"] = path.stem
                rows.append(row)
    return rows


def load_all_rows(root: Path) -> list[dict]:
    """Every graded document exactly once, fresh results winning.

    Graded CSVs are rotated into ``08_REGRESSION`` after each report, and a
    shard can be graded again later (older tooling did).  Merging both
    folders keeps the cumulative picture honest: one row per document, with
    the newest grade of its shard standing in when a shard was graded twice.
    """
    fresh = load_rows(root / RESULTS_DIR)
    newest = {row["shard"] for row in fresh}
    merged = list(fresh)
    archive = root / REGRESSION_DIR
    if archive.exists():
        for row in load_rows(archive):
            if row["shard"] not in newest:
                merged.append(row)
    # Guard against the same document appearing twice under one shard key.
    # The notes join the key: one archive can honestly yield two members
    # described under the same path ("member 1 of 2", "member 2 of 2").
    seen: set[tuple[str, str, str]] = set()
    unique = []
    for row in merged:
        key = (
            row["shard"],
            row.get("path") or row.get("file") or "",
            row.get("notes") or "",
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(row)
    return unique


def summarise(rows: list[dict], key: str) -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row.get(key) or "unknown", []).append(row)
    summary = []
    for name, group in sorted(groups.items()):
        counts = Counter(row["result"] for row in group)
        asserted = len(group) - counts.get(SKIP, 0)
        summary.append(
            {
                key: name,
                "documents": len(group),
                "pass": counts.get(PASS, 0),
                "fail": counts.get(FAIL, 0),
                "warn": counts.get(WARN, 0),
                "skip": counts.get(SKIP, 0),
                "accuracy": round(counts.get(PASS, 0) / asserted, 6) if asserted else None,
            }
        )
    return summary


def failure_reasons(rows: list[dict]) -> list[dict]:
    reasons = Counter()
    for row in rows:
        if row["result"] != FAIL:
            continue
        detail = (row.get("detail") or "").strip()
        # Keep the first mismatch clause; it names the field that disagreed.
        head = detail.split(";")[0][:120] if detail else "(no detail)"
        reasons[head] += 1
    return [{"reason": reason, "count": count} for reason, count in reasons.most_common(20)]


def _row_measurements(rows):
    for row in rows:
        try:
            measurement = json.loads(row.get("field_accuracy") or "null")
        except (TypeError, ValueError):
            measurement = None
        yield measurement or {
            "family": row.get("family") or "unknown",
            "truth_origin": "unlabelled",
            "status": "not_annotated",
        }


def build_snapshot(rows: list[dict]) -> dict:
    counts = Counter(row["result"] for row in rows)
    asserted = len(rows) - counts.get(SKIP, 0)
    return {
        "graded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "documents": len(rows),
        "pass": counts.get(PASS, 0),
        "fail": counts.get(FAIL, 0),
        "warn": counts.get(WARN, 0),
        "skip": counts.get(SKIP, 0),
        "accuracy": round(counts.get(PASS, 0) / asserted, 6) if asserted else None,
        "by_family": summarise(rows, "family"),
        "by_kind": summarise(rows, "expected_kind"),
        "field_accuracy": summarize_fields(_row_measurements(rows)),
        "failure_reasons": failure_reasons(rows),
    }


def _fmt(value: float | None) -> str:
    """Accuracy for the report: never round a real failure up to 100%."""
    if value is None:
        return "n/a"
    percent = value * 100
    return f"{percent:.2f}%" if abs(percent - 100) < 0.0005 else f"{percent:.3f}%"


def _table(rows: list[dict], key: str) -> str:
    head = f"| {key} | documents | pass | fail | warn | skip | accuracy |"
    rule = "|---|---:|---:|---:|---:|---:|---:|"
    body = "\n".join(
        "| {name} | {documents:,} | {pass:,} | {fail:,} | {warn:,} | {skip:,} | {accuracy} |".format(
            name=str(row[key]).replace("|", "\\|"),
            accuracy=_fmt(row["accuracy"]),
            **{k: row[k] for k in ("documents", "pass", "fail", "warn", "skip")},
        )
        for row in rows
    )
    return "\n".join((head, rule, body)) if body else "(no graded documents yet)"


def _field_table(report: dict) -> str:
    headings = ("Family", "Truth origin", "Documents with field scores / total",
                *(FIELD_LABELS[field] for field in REPORT_FIELDS),
                "Missing rows", "Extra rows", "Ambiguous truth rows", "No OCR")
    lines = [
        "| " + " | ".join(headings) + " |",
        "|---|---|" + "---:|" * (len(headings) - 2),
    ]
    for row in report.get("families", []):
        fields = []
        for field in REPORT_FIELDS:
            score = row["fields"].get(field, {})
            expected = score.get("expected", 0)
            fields.append(
                f"{score['correct']:,}/{expected:,} ({_fmt(score['accuracy'])})"
                if expected else "not measured"
            )
        cells = (
            str(row["family"]).replace("|", "\\|"), str(row["truth_origin"]).replace("|", "\\|"),
            f"{row['measured_documents']:,}/{row['documents']:,}", *fields,
            f"{row['missing_rows']:,}", f"{row['extra_rows']:,}",
            f"{row['ambiguous_truth_rows']:,}", f"{row['ocr_unavailable_documents']:,}",
        )
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def write_report(root: Path, snapshot: dict, previous: dict | None) -> Path:
    lines = [
        "# Factory grade report",
        "",
        f"Graded {snapshot['documents']:,} documents from shards completed so far.",
        f"Generated {snapshot['graded_at']}.",
        "",
        "## Overall",
        "",
        "| documents | pass | fail | advisory | not asserted | accuracy (asserted) |",
        "|---:|---:|---:|---:|---:|---:|",
        "| {documents:,} | {pass:,} | {fail:,} | {warn:,} | {skip:,} | {accuracy} |".format(
            accuracy=_fmt(snapshot["accuracy"]), **{k: snapshot[k] for k in ("documents", "pass", "fail", "warn", "skip")}
        ),
        "",
        "## Accuracy by document family",
        "",
        _table(snapshot["by_family"], "family"),
        "",
        "## Accuracy by expected kind",
        "",
        _table(snapshot["by_kind"], "expected_kind"),
        "",
    ]
    field_report = snapshot.get("field_accuracy") or {}
    if field_report.get("families"):
        lines += [
            "## Field accuracy against row truth",
            "",
            field_report["denominator"],
            field_report["caveat"],
            "",
            _field_table(field_report),
            "",
        ]
    if snapshot["failure_reasons"]:
        lines += ["## Top failure reasons", "", "| occurrences | reason |", "|---:|---|"]
        lines += [f"| {item['count']} | {item['reason']} |" for item in snapshot["failure_reasons"]]
        lines.append("")
    if previous:
        lines += [
            "## Change against the previous baseline",
            "",
            f"Previous run graded {previous.get('documents', 0):,} documents at "
            f"{_fmt(previous.get('accuracy'))} accuracy ({previous.get('graded_at')}).",
            "",
        ]
        by_family_before = {row["family"]: row for row in previous.get("by_family", [])}
        moved = []
        for row in snapshot["by_family"]:
            before = by_family_before.get(row["family"])
            if before and before["accuracy"] is not None and row["accuracy"] is not None:
                delta = row["accuracy"] - before["accuracy"]
                if abs(delta) > 0.0005:
                    moved.append(f"- {row['family']}: {_fmt(before['accuracy'])} -> {_fmt(row['accuracy'])}")
        lines += moved or ["- no family moved by more than 0.05 percentage points", ""]
    reports = root / REPORTS_DIR
    reports.mkdir(parents=True, exist_ok=True)
    path = reports / "latest.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def update_supervisor(root: Path, snapshot: dict, generation_state: dict | None) -> None:
    state = {
        "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "graded_documents": snapshot["documents"],
        "grade_accuracy": snapshot["accuracy"],
        "open_failures": snapshot["fail"],
        "generation": generation_state or {},
        "next_recommended_action": (
            "investigate top failure reasons and add regression tests"
            if snapshot["fail"]
            else "continue generation and grade fresh shards"
        ),
    }
    path = root / SUPERVISOR_FILE
    existing: dict = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            existing = {}
    history = existing.get("history", [])
    history.append({"at": state["updated"], "accuracy": snapshot["accuracy"], "graded": snapshot["documents"], "fail": snapshot["fail"]})
    state["history"] = history[-50:]
    path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def read_generation_state(root: Path) -> dict | None:
    path = root / "state.json"
    if not path.exists():
        return None
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None
    return {
        "documents": state.get("documents", 0),
        "shards": state.get("shards_done", 0),
        "failures": state.get("shards_failed", 0),
        "bytes": state.get("bytes", 0),
    }


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:  # pragma: no cover
        pass
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", help="factory root (default: %%LOCALAPPDATA%%\\CAUnpackerTestFactory)")
    parser.add_argument("--keep-results", action="store_true", help="do not rotate graded CSVs into 08_REGRESSION")
    parser.add_argument(
        "--no-publish",
        action="store_true",
        help="skip the automatic checkpoint commit and push (only for debugging)",
    )
    args = parser.parse_args(argv)

    root = Path(args.root).expanduser().resolve() if args.root else default_root().resolve()
    results = root / RESULTS_DIR
    if not results.exists() or not list(results.glob("*.csv")):
        print(f"No graded shards in {results}; run 'python -m tools.docfactory grade' first.")
        return 2

    rows = load_all_rows(root)
    snapshot = build_snapshot(rows)
    regression = root / REGRESSION_DIR
    regression.mkdir(parents=True, exist_ok=True)
    baseline_path = regression / BASELINE_FILE
    previous: dict | None = None
    if baseline_path.exists():
        try:
            previous = json.loads(baseline_path.read_text(encoding="utf-8"))
        except ValueError:
            previous = None

    counts = Counter(row["result"] for row in rows)
    print(f"graded {snapshot['documents']:,} documents: "
          f"{counts.get(PASS, 0):,} pass, {counts.get(FAIL, 0):,} fail, "
          f"{counts.get(WARN, 0):,} advisory, {counts.get(SKIP, 0):,} not asserted; "
          f"accuracy {_fmt(snapshot['accuracy'])}")
    for row in snapshot["by_family"]:
        print(f"  {row['family']:<20} {row['documents']:>8,} docs  accuracy {_fmt(row['accuracy'])}  "
              f"({row['fail']:,} fail, {row['skip']:,} not asserted)")

    report_path = write_report(root, snapshot, previous)
    print(f"Report: {report_path}")

    stamped = regression / ("baseline-" + datetime.now().strftime("%Y%m%d-%H%M%S") + ".json")
    stamped.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    baseline_path.write_text(json.dumps(snapshot, indent=2), encoding="utf-8")
    update_supervisor(root, snapshot, read_generation_state(root))

    if not args.keep_results:
        for csv_path in results.glob("*.csv"):
            shutil.move(str(csv_path), str(regression / csv_path.name))
        print(f"Rotated graded CSVs into {regression}")

    # A fold is never the end of the work: the checkpoint is committed and
    # pushed here, automatically, and only a verified remote SHA counts.  A
    # publishing failure must not fail the fold (the queue keeps running), so
    # the publisher reports through its own status file and its exit code.
    if not args.no_publish and root == default_root().resolve():
        publish = REPO_ROOT / "publish_checkpoint.py"
        if publish.is_file():
            completed = subprocess.run(
                [sys.executable, str(publish), "--root", str(root), "--quiet"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
            )
            tail = (completed.stdout + completed.stderr).strip().splitlines()
            summary = tail[-1] if tail else f"exit {completed.returncode}"
            print(f"publish: {summary}")
    return 0 if not snapshot["fail"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
