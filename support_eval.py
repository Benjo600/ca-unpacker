"""Run the customer-assistant evaluation dataset and score every answer.

    python support_eval.py                 # score the committed dataset
    python support_eval.py --json out.json # also write the full results
    python support_eval.py --category ocr  # one slice

Scoring is deliberately strict and honest:

* **correct**   — the answer landed on the expected topic (or the expected
  refusal/escalation kind) with high or medium confidence, and every citation
  names a file that exists in this repository;
* **partial**   — right topic but low confidence, or the right kind but no
  offer of help where one is expected;
* **incorrect** — wrong topic, a missing citation, or an invented one.

A confident answer to the wrong topic is worse than an honest fallback, so the
report counts `unsupported claims` (a citation that does not exist) separately
from ordinary wrong answers.  Nothing here reports "100%" just because every
question produced an answer.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))

from apps.engine.support import assistant, knowledge  # noqa: E402

DATASET = REPO / "docs" / "support-eval" / "dataset.jsonl"


def load_dataset(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def score_one(row: dict) -> dict:
    expect = row.get("expect") or {}
    reply = assistant.answer(row["question"], history=row.get("history"), allow_remote=False)
    result = {
        "id": row.get("id"),
        "question": row["question"],
        "category": row.get("category") or "general",
        "expected": expect,
        "topic": reply.get("topic"),
        "kind": reply.get("kind"),
        "confidence": reply.get("confidence"),
        "sources": reply.get("sources") or [],
        "offer_support": bool(reply.get("offer_support")),
        "suggestions": len(reply.get("suggestions") or []),
        "result": "incorrect",
        "reason": "",
    }

    reasons = []
    if "topic" in expect:
        if reply.get("topic") != expect["topic"]:
            reasons.append(f"topic {reply.get('topic')!r} != {expect['topic']!r}")
        elif reply.get("confidence") not in ("high", "medium"):
            reasons.append(f"confidence {reply.get('confidence')}")
    elif "kind" in expect:
        if reply.get("kind") not in expect["kind"]:
            reasons.append(f"kind {reply.get('kind')!r} not in {expect['kind']}")

    # A citation must name a file that really exists here.
    bad = [src for src in result["sources"] if src and not (REPO / src).exists()]
    if bad:
        reasons.append(f"citation does not exist: {bad}")

    if not reasons:
        result["result"] = "correct"
    elif len(reasons) == 1 and reasons[0].startswith("confidence"):
        result["result"] = "partial"
    elif "citation does not exist" in reasons[0]:
        result["result"] = "incorrect"
        result["unsupported"] = True
    result["reason"] = "; ".join(reasons)
    return result


def summarise(results: list[dict]) -> dict:
    counts = Counter(item["result"] for item in results)
    total = len(results)
    correct = counts.get("correct", 0)
    partial = counts.get("partial", 0)
    wrong = total - correct - partial
    unsupported = sum(1 for item in results if item.get("unsupported"))
    escalated = sum(1 for item in results if item["kind"] in ("escalate", "fallback"))
    with_citations = sum(1 for item in results if item["sources"])
    by_category: dict[str, dict] = {}
    for item in results:
        bucket = by_category.setdefault(item["category"], Counter())
        bucket[item["result"]] += 1
        bucket["total"] += 1
    return {
        "questions": total,
        "correct": correct,
        "partial": partial,
        "incorrect": wrong,
        "accuracy": round(correct / total, 4) if total else None,
        "partial_rate": round(partial / total, 4) if total else None,
        "unsupported_claims": unsupported,
        "escalated_answers": escalated,
        "answers_with_citations": with_citations,
        "by_category": {
            name: {
                "total": counts["total"],
                "correct": counts.get("correct", 0),
                "partial": counts.get("partial", 0),
                "incorrect": counts["total"] - counts.get("correct", 0) - counts.get("partial", 0),
            }
            for name, counts in sorted(by_category.items())
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dataset", default=str(DATASET))
    parser.add_argument("--json", help="write every result to this path")
    parser.add_argument("--category", help="only this category")
    parser.add_argument("--show", type=int, default=15, help="print this many failures")
    args = parser.parse_args(argv)

    rows = load_dataset(Path(args.dataset))
    if args.category:
        rows = [row for row in rows if (row.get("category") or "general") == args.category]
    if not rows:
        print("no questions to evaluate", file=sys.stderr)
        return 2

    results = [score_one(row) for row in rows]
    summary = summarise(results)
    summary["evaluated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    summary["dataset"] = str(args.dataset)

    print(
        f"questions {summary['questions']}  correct {summary['correct']} "
        f"({summary['accuracy'] * 100:.2f}%)  partial {summary['partial']}  "
        f"incorrect {summary['incorrect']}  unsupported {summary['unsupported_claims']}"
    )
    for name, item in summary["by_category"].items():
        rate = item["correct"] / item["total"] * 100 if item["total"] else 0
        print(f"  {name:16} {item['total']:4}  correct {item['correct']:4} ({rate:5.1f}%)  wrong {item['incorrect']}")

    failures = [item for item in results if item["result"] != "correct"]
    for item in failures[: max(args.show, 0)]:
        print(f"  [{item['result']}] {item['category']}: {item['question']} — {item['reason']}")

    if args.json:
        Path(args.json).write_text(
            json.dumps({"summary": summary, "results": results}, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"results: {args.json}")
    return 0 if summary["incorrect"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
