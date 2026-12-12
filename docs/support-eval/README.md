# Support assistant evaluation dataset

One JSON object per line. The evaluator (`support_eval.py`) reads this file,
runs every question through the real assistant and scores it.

| field | meaning |
|---|---|
| `id` | stable id (`q0001`) |
| `question` | exactly what a customer types |
| `category` | slice for reporting (uploads, ocr, billing, …) |
| `expect` | either `{"topic": "<entry id>"}` or `{"kind": ["escalate", "fallback"]}` |
| `source` | `knowledge:<entry>`, `hand-written`, `multi-turn` or `policy` |
| `history` | optional turns before the question, for multi-turn cases |

Scoring is strict: **correct** means the expected topic (or refusal kind) with
high/medium confidence and every citation naming a file that exists in this
repository; **partial** means the right topic at low confidence; **incorrect**
includes a citation to a file that does not exist.

Rules for adding questions:

1. Write the question the way a customer would, not a reworded entry title.
2. Set `expect` from the entry that should answer it — verified by reading that
   entry, not by copying whatever the assistant currently replies.
3. A question the product cannot answer honestly expects `escalate` or
   `fallback`; never invent an expectation that needs a claim the repository
   does not support.
4. Keep the file free of duplicates; the dataset test fails on repeated text.

Milestones: 500 → 2,000 → 5,000 → 10,000 questions. The current file holds 541
questions (first milestone reached; 2,000 is the next); every improvement cycle should
add questions in the categories that failed, and fix the assistant rather than
the expectation when the assistant is wrong.
