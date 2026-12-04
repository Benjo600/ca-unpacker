"""The "is OCR available?" probe must never build the OCR engine.

``run_scenario`` asks this question once per batch.  Building RapidOCR loads
its models and costs ten seconds of a run that may not need OCR at all, so the
answer is an existence check (a module lookup, then a Tesseract search).  A
scan that really needs OCR builds the engine at that moment instead.

The probe was measured at 14 s of a 84 s profiled books-only run on 3 Dec 2026
(`docs/PERF-NOTES-2026-12-03.md`), which is why this contract is pinned: it is
invisible in a correctness test and easy to undo by accident.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class OcrAvailabilityProbeTests(unittest.TestCase):
    def test_answering_never_builds_the_engine(self) -> None:
        from apps.engine import ocr

        with mock.patch.object(
            ocr, "_rapidocr_engine", side_effect=AssertionError("the OCR engine was built")
        ):
            self.assertIsInstance(ocr.ocr_available(), bool)

    def test_asking_twice_gives_the_same_answer(self) -> None:
        from apps.engine import ocr

        first = ocr.ocr_available()
        second = ocr.ocr_available()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
