"""Chain-checked row re-reading: a broken balance chain triggers one targeted
re-read of the responsible printed row, and only a reading the page actually
produced *and* the printed balance confirms may replace the original.

Rules these tests pin:
  * arithmetic alone never invents an amount — every value must come back from OCR;
  * a pair is accepted only when it makes the chain tie and the amount is
    printed to the left of its balance;
  * a row whose amount *and* balance were both taken from the neighbouring line
    (a one-row column shift) is corrected as a pair, balance included;
  * two plausible pairs are ambiguous and leave the row (and its bridge) alone;
  * a genuine missing transaction keeps its bridge;
  * readable statements pay nothing and change nothing;
  * the original readings, the corrected readings, the coordinates and the page
    stay on the row as an audit record.
"""

from __future__ import annotations

import sys
import unittest
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine.parsers.bank.parser import (  # noqa: E402
    _chain_checked_reading,
    _finish_in_order,
)

# The Kotak row from shard-000740, exactly as the parser had it before the fix.
ROW = {
    "date": "2026-07-25",
    "description": "UPI merchant SUNRISE ELE Withdrawal",
    "debit": 2292.5,
    "credit": None,
    "balance": 767061.0,
    "source_page": 1,
    "source_bbox": "58.0,719.0,825.0,27.0",
    "source": "statement.png#p1@58.0,719.0,825.0,27.0",
    "raw_text": "25/07/2026 UPI merchant SUNRISE ELE Withdrawal 2292.50 767061.00",
    "flags": [],
}
RUNNING = Decimal("768218.25")
PROFILE = SimpleNamespace(label="Test Bank")


def reread_returning(*tokens: tuple[str, float]):
    """A fake row-strip reader: tokens laid out left to right in printed order."""

    def _reread(bbox):
        return [(text, confidence, 10.0 * (index + 1)) for index, (text, confidence) in enumerate(tokens)]

    return _reread


class ChainCheckedReadingTests(unittest.TestCase):
    def test_a_reading_the_balance_confirms_replaces_the_original(self) -> None:
        fixed = _chain_checked_reading(
            ROW, RUNNING, reread_returning(("1157.25", 0.9999), ("2292.50", 1.0), ("767061.00", 1.0))
        )

        self.assertIsNotNone(fixed)
        assert fixed is not None
        self.assertEqual(fixed["debit"], 1157.25)
        self.assertIsNone(fixed["credit"])
        self.assertEqual(fixed["balance"], 767061.0)
        self.assertIn("ocr_amount_reread", fixed["flags"])
        audit = fixed["ocr_reread"]
        self.assertEqual(audit["original"], 2292.5)
        self.assertEqual(audit["corrected"], 1157.25)
        self.assertEqual(audit["side"], "debit")
        self.assertFalse(audit["balance_changed"])
        self.assertEqual(audit["bbox"], ROW["source_bbox"])
        self.assertEqual(audit["page"], 1)
        self.assertGreaterEqual(audit["confidence"], 0.9999)

    def test_no_reading_ties_so_nothing_is_claimed(self) -> None:
        self.assertIsNone(
            _chain_checked_reading(ROW, RUNNING, reread_returning(("2292.50", 1.0), ("767061.00", 1.0)))
        )

    def test_arithmetic_alone_never_invents_an_amount(self) -> None:
        # 1157.25 is exactly what the balance implies, but a reader that does not
        # return it anywhere must produce no correction at all.
        self.assertIsNone(
            _chain_checked_reading(ROW, RUNNING, reread_returning(("99.00", 1.0), ("767061.00", 1.0)))
        )
        self.assertIsNone(_chain_checked_reading(ROW, RUNNING, reread_returning()))

    def test_two_plausible_pairs_are_left_for_a_person(self) -> None:
        row = dict(ROW, debit=100.0, balance=900.0)
        ambiguous = _chain_checked_reading(
            row, Decimal("1000"), reread_returning(("100.00", 1.0), ("900.00", 1.0), ("1100.00", 1.0))
        )
        self.assertIsNone(ambiguous)

    def test_the_same_reading_twice_is_not_ambiguous(self) -> None:
        fixed = _chain_checked_reading(
            ROW,
            RUNNING,
            reread_returning(("1157.25", 1.0), ("1157.25", 0.9), ("767061.00", 1.0)),
        )
        self.assertIsNotNone(fixed)

    def test_a_credit_reading_is_accepted_on_its_own_side(self) -> None:
        row = dict(ROW, debit=None, credit=723.25, balance=2468366.5)
        fixed = _chain_checked_reading(
            row,
            Decimal("2457149.00"),
            reread_returning(("723.25", 1.0), ("11217.50", 1.0), ("2468366.50", 1.0)),
        )
        assert fixed is not None
        self.assertEqual(fixed["credit"], 11217.5)
        self.assertIsNone(fixed["debit"])
        self.assertEqual(fixed["ocr_reread"]["side"], "credit")

    def test_a_shifted_balance_is_corrected_with_the_amount(self) -> None:
        # Shard 001124: the row's amount is right but its balance belongs to the
        # neighbouring line, so no amount could ever tie the stated balance.
        row = {
            "date": "2026-07-19",
            "description": "NEFT CR ACME",
            "debit": None,
            "credit": 3414.5,
            "balance": 2423266.0,
            "source_page": 1,
            "source_bbox": "59.0,786.0,824.0,30.0",
            "source": "statement.png#p1@59.0,786.0,824.0,30.0",
            "raw_text": "",
            "flags": [],
        }
        fixed = _chain_checked_reading(
            row,
            Decimal("2423266.00"),
            reread_returning(
                ("3414.50", 1.0), ("2426680.50", 1.0), ("2425204.25", 1.0), ("1476.25", 1.0)
            ),
        )
        assert fixed is not None
        self.assertEqual(fixed["credit"], 3414.5)
        self.assertEqual(fixed["balance"], 2426680.5)
        audit = fixed["ocr_reread"]
        self.assertTrue(audit["balance_changed"])
        self.assertEqual(audit["original_balance"], 2423266.0)
        self.assertEqual(audit["corrected_balance"], 2426680.5)

    def test_a_row_without_a_printed_balance_is_never_rewritten(self) -> None:
        row = dict(ROW, balance=None)
        self.assertIsNone(
            _chain_checked_reading(row, RUNNING, reread_returning(("1157.25", 1.0), ("767061.00", 1.0)))
        )

    def test_a_row_carrying_both_columns_is_left_alone(self) -> None:
        row = dict(ROW, credit=100.0)
        self.assertIsNone(
            _chain_checked_reading(row, RUNNING, reread_returning(("1157.25", 1.0), ("767061.00", 1.0)))
        )


def _row(day: str, debit, credit, balance) -> dict:
    return {
        "date": day,
        "description": f"txn {day}",
        "debit": debit,
        "credit": credit,
        "balance": balance,
        "source_page": 1,
        "source_bbox": "10,10,100,20",
        "source": "statement.png#p1@10,10,100,20",
        "raw_text": "",
        "flags": [],
    }


class BridgeBehaviourTests(unittest.TestCase):
    def test_a_genuine_missing_transaction_keeps_its_bridge(self) -> None:
        raw = [_row("2026-07-01", None, 100.0, 1100.0), _row("2026-07-03", 200.0, None, 700.0)]
        rows = _finish_in_order(
            raw, Decimal("1000"), None, None, PROFILE, reread=reread_returning(("77.00", 1.0))
        )
        bridges = [row for row in rows if "inferred_from_balance" in (row.get("flags") or [])]
        self.assertEqual(len(bridges), 1)
        self.assertEqual(len(rows), 3)

    def test_a_readable_statement_pays_nothing_and_changes_nothing(self) -> None:
        calls: list[str | None] = []

        def reread(bbox):
            calls.append(bbox)
            return [("1234.00", 1.0, 10.0)]

        raw = [_row("2026-07-01", None, 100.0, 1100.0), _row("2026-07-02", 200.0, None, 900.0)]
        rows = _finish_in_order(raw, Decimal("1000"), None, None, PROFILE, reread=reread)
        self.assertEqual(calls, [])
        self.assertEqual(len(rows), 2)
        self.assertEqual([row["debit"] for row in rows], [None, 200.0])

    def test_a_text_statement_with_no_rereader_still_bridges(self) -> None:
        raw = [_row("2026-07-01", None, 100.0, 1100.0), _row("2026-07-03", 200.0, None, 700.0)]
        rows = _finish_in_order(raw, Decimal("1000"), None, None, PROFILE)
        self.assertEqual(len(rows), 3)


FIXTURES = [
    ("shard-000721", "Kotak_lowres_image_094_Jul2026.png"),
    ("shard-000740", "Kotak_lowres_image_094_Jul2026.png"),
    ("shard-000756", "Hdfc_lowres_image_095_Jul2026.png"),
    ("shard-000798", "Kotak_lowres_image_094_Jul2026.png"),
    ("shard-000813", "Hdfc_lowres_image_095_Jul2026.png"),
    ("shard-001124", "Kotak_lowres_image_094_Jul2026.png"),
]
FACTORY = Path.home() / "AppData" / "Local" / "CAUnpackerTestFactory" / "02_GENERATED_DOCUMENTS"


def _fixture_available(shard: str, name: str) -> bool:
    return (FACTORY / shard / "docs" / "banks" / name).is_file()


class RealFixtureTests(unittest.TestCase):
    """The six documents that failed in production, graded again here.

    They live in the machine's factory corpus, not in the repository, so the
    tests skip where the corpus is absent rather than silently passing.
    """

    def _parse(self, shard: str, name: str) -> dict:
        from apps.engine.ocr import ocr_available
        from apps.engine.parsers.bank.parser import parse_bank_statement

        if not ocr_available():
            self.skipTest("no local OCR engine")
        return parse_bank_statement(FACTORY / shard / "docs" / "banks" / name)

    def _check(self, shard: str, name: str) -> None:
        if not _fixture_available(shard, name):
            self.skipTest(f"fixture corpus missing: {shard}")
        import json

        manifest = json.loads((FACTORY / shard / "manifest.json").read_text(encoding="utf-8"))
        entry = next(item for item in manifest["files"] if item["path"].endswith(name))
        parsed = self._parse(shard, name)
        rows = parsed["rows"]

        self.assertEqual(len(rows), entry["rows"], f"{shard}: row count")
        self.assertEqual(
            round(sum(row.get("debit") or 0 for row in rows), 2),
            round(entry["totals"].get("debit", 0), 2),
            f"{shard}: debit total",
        )
        self.assertEqual(
            round(sum(row.get("credit") or 0 for row in rows), 2),
            round(entry["totals"].get("credit", 0), 2),
            f"{shard}: credit total",
        )
        bridges = [row for row in rows if "inferred_from_balance" in (row.get("flags") or [])]
        self.assertEqual(bridges, [], f"{shard}: no fabricated bridging row")
        audits = [row["ocr_reread"] for row in rows if row.get("ocr_reread")]
        self.assertEqual(len(audits), 1, f"{shard}: one correction, recorded")
        self.assertTrue(audits[0]["bbox"])
        self.assertEqual(audits[0]["page"], 1)

    def test_kotak_lowres_721(self) -> None:
        self._check("shard-000721", "Kotak_lowres_image_094_Jul2026.png")

    def test_kotak_lowres_740(self) -> None:
        self._check("shard-000740", "Kotak_lowres_image_094_Jul2026.png")

    def test_hdfc_lowres_756(self) -> None:
        self._check("shard-000756", "Hdfc_lowres_image_095_Jul2026.png")

    def test_kotak_lowres_798(self) -> None:
        self._check("shard-000798", "Kotak_lowres_image_094_Jul2026.png")

    def test_hdfc_lowres_813(self) -> None:
        self._check("shard-000813", "Hdfc_lowres_image_095_Jul2026.png")

    def test_kotak_pair_shift_1124(self) -> None:
        self._check("shard-001124", "Kotak_lowres_image_094_Jul2026.png")


if __name__ == "__main__":
    unittest.main()
