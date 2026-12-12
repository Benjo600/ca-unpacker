"""The committed evaluation dataset must keep passing.

This is the guard against a quiet regression in ranking or in the knowledge
base: every question has an expected topic (or an expected refusal), and the
whole set must stay free of wrong answers.  It runs the same scorer the
`support_eval.py` command uses, so a local run and the suite agree.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import support_eval  # noqa: E402


class DatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        rows = support_eval.load_dataset(support_eval.DATASET)
        cls.rows = rows
        cls.results = [support_eval.score_one(row) for row in rows]

    def test_the_dataset_is_large_and_diverse(self) -> None:
        self.assertGreaterEqual(len(self.rows), 450)
        categories = {row.get("category") for row in self.rows}
        self.assertGreaterEqual(len(categories), 20, sorted(categories))

    def test_no_question_is_duplicated(self) -> None:
        questions = [" ".join(row["question"].lower().split()) for row in self.rows]
        self.assertEqual(len(questions), len(set(questions)))

    def test_every_answer_is_correct_and_cited_truthfully(self) -> None:
        wrong = [item for item in self.results if item["result"] != "correct"]
        detail = "\n".join(f"{item['question']} — {item['reason']}" for item in wrong[:10])
        self.assertEqual(wrong, [], f"{len(wrong)} wrong answers:\n{detail}")

    def test_no_answer_cites_a_file_that_does_not_exist(self) -> None:
        bad = [item for item in self.results if item.get("unsupported")]
        self.assertEqual(bad, [], bad[:5])


if __name__ == "__main__":
    unittest.main()
