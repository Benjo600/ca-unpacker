"""Date normalisation: the formats statements print, and dates that cannot exist.

Two defects this pins:

* ``05-Jul-2026`` was returned unchanged — the month-name parser only accepted a
  space or a dot between the day and the month — so a perfectly ordinary format
  reached Excel as text instead of a date;
* ``31/02/2026`` became ``2026-02-31`` and passed the plausibility check, which
  only looked at numeric ranges. An impossible date could therefore sit in a
  transaction row.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.parsers.bank.money import is_plausible_iso_date, normalize_date


class NormalisationTests(unittest.TestCase):
    def test_month_names_normalise_with_any_separator(self) -> None:
        for raw in ("05-Jul-2026", "05.Jul.2026", "05 Jul 2026", "5 Jul 26", "05/jul/2026"):
            with self.subTest(raw=raw):
                self.assertEqual(normalize_date(raw), "2026-07-05")

    def test_numeric_dates_stay_day_first(self) -> None:
        self.assertEqual(normalize_date("05/07/2026"), "2026-07-05")
        self.assertEqual(normalize_date("05-07-26"), "2026-07-05")
        self.assertEqual(normalize_date("05.07.2026"), "2026-07-05")
        self.assertEqual(normalize_date("2026-07-05"), "2026-07-05")

    def test_a_date_that_does_not_exist_is_not_invented(self) -> None:
        for raw in ("31/02/2026", "30/02/2026", "31/04/2026", "29/02/2026", "00/07/2026", "05/13/2026"):
            with self.subTest(raw=raw):
                result = normalize_date(raw)
                self.assertFalse(
                    is_plausible_iso_date(result),
                    f"{raw} must not become a usable date, got {result}",
                )

    def test_a_leap_day_is_kept(self) -> None:
        self.assertEqual(normalize_date("29/02/2024"), "2024-02-29")

    def test_year_bounds_are_enforced(self) -> None:
        self.assertFalse(is_plausible_iso_date("1899-12-31"))
        self.assertFalse(is_plausible_iso_date("2101-01-01"))
        self.assertTrue(is_plausible_iso_date("1990-01-01"))
        self.assertTrue(is_plausible_iso_date("2100-12-31"))


class RowLevelTests(unittest.TestCase):
    def test_a_row_dated_31_february_is_not_accepted(self) -> None:
        from apps.engine.parsers.bank.layout import rows_from_words
        from apps.engine.parsers.bank.profiles import detect_profile
        from apps.engine.pdf_extract import WordBox

        def word(text: str, x: float, y: float) -> WordBox:
            return WordBox(page=1, text=text, x=x, y=y, width=40.0, height=8.0)

        words = [
            word("Date", 40.0, 700.0),
            word("Narration", 150.0, 700.0),
            word("Withdrawal", 380.0, 700.0),
            word("Deposit", 450.0, 700.0),
            word("Balance", 520.0, 700.0),
            word("31/02/2026", 40.0, 680.0),
            word("Bad", 150.0, 680.0),
            word("Date", 190.0, 680.0),
            word("500.00", 380.0, 680.0),
            word("1,500.00", 520.0, 680.0),
        ]
        profile = detect_profile("HDFC Bank", "x.pdf")
        rows = rows_from_words(words, profile, "x.pdf")
        self.assertEqual(rows, [], "an impossible date must not produce a transaction")


if __name__ == "__main__":
    unittest.main()
