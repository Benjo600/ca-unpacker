"""Independent review: adversarial financial-accuracy cases.

Review artifact only — not part of the test suite. Exercises the digit
repair, locale parsing, Dr/Cr evidence, negatives and currency edges with
hostile inputs and checks the guarantees: evidence-backed repairs, original
values preserved, no silent sign flips.
"""

from __future__ import annotations

import io
import sys
from decimal import Decimal

ROOT = __import__("pathlib").Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from apps.engine.parsers.bank.money import (  # noqa: E402
    AmountEvidence,
    annotated_txn_direction,
    parse_amount,
    parse_amount_with_evidence,
    repair_ocr_digits,
)
from apps.engine.parsers.bank.profiles import detect_profile  # noqa: E402
from apps.engine.parsers.bank.layout import _debit_credit  # noqa: E402

PROFILE = detect_profile("", "")
results: list[tuple[str, str, bool]] = []


def check(name: str, actual, expected) -> None:
    ok = actual == expected
    results.append((name, f"{actual!r} vs expected {expected!r}", ok))
    print(f"{'PASS' if ok else 'FAIL'}  {name}: {actual!r}" + ("" if ok else f"  (expected {expected!r})"))


print("== 1. Reference numbers must never be repaired ==")
check("ref with letters 12AB3", parse_amount_with_evidence("12AB3").value, None)
check("ref 2OOO stays unparseable (not 2)", parse_amount("2OOO"), None)
check("pure word NIFTY 50", parse_amount_with_evidence("NIFTY 50").value, None)
check("INV-12O5 (invoice number)", parse_amount_with_evidence("INV-12O5").value, None)
# 9405 is a legitimate plain-integer amount for parse_amount (HSN exclusion is
# the caller's job via _HSN_TOKEN_RE) — pre-existing, intended behaviour.
check("HSN-like 9405 stays a plain integer", parse_amount_with_evidence("9405").value, Decimal("9405"))
check("unknown 3-letter code XYZ 500", parse_amount_with_evidence("XYZ 500").value, None)

print("== 2. Confirmed repairs carry evidence and preserve the original ==")
e = parse_amount_with_evidence("1O5,OOO.OO")
check("repaired value", e.value, Decimal("105000.00"))
check("repaired_from preserved", e.repaired_from, "1O5,OOO.OO")
check("raw preserved", e.raw, "1O5,OOO.OO")
check("repair flag", e.repaired, True)
e2 = parse_amount_with_evidence("(l,234.56)")
check("parenthesised repair keeps negative", e2.value, Decimal("-1234.56"))
check("parenthesised repair evidence", e2.repaired_from, "(l,234.56)")
e3 = parse_amount_with_evidence("-1O,OOO.50")
check("signed repair keeps negative", e3.value, Decimal("-10000.50"))
check("clean values report no repair", parse_amount_with_evidence("1,25,000.50").repaired, False)

print("== 3. Locale-aware parsing unchanged ==")
check("indian grouping", parse_amount("1,25,000.50"), Decimal("125000.50"))
check("indian 12,34,567", parse_amount("12,34,567"), Decimal("1234567"))
check("european 1.234,56", parse_amount("1.234,56"), Decimal("1234.56"))
check("french space 1 234,56", parse_amount("1 234,56"), Decimal("1234.56"))
check("swiss apostrophe 1'234.56", parse_amount("1'234.56"), Decimal("1234.56"))
check("trailing minus 1,234.56-", parse_amount("1,234.56-"), Decimal("-1234.56"))
check("parentheses (25,000.00)", parse_amount("(25,000.00)"), Decimal("-25000.00"))
check("ambiguous 1.234 stays None", parse_amount("1.234"), None)
check("thousands 1,234", parse_amount("1,234"), Decimal("1234"))
check("ISO known currency INR", parse_amount("INR 1,234.56"), Decimal("1234.56"))
check("symbol ₹500.00", parse_amount("₹500.00"), Decimal("500.00"))
check("suffix USD", parse_amount("1,234.56 USD"), Decimal("1234.56"))

print("== 4. Dr/Cr directional evidence ==")
check("spaced Dr", annotated_txn_direction("NEFT 25,000 Dr 975,000"), ("dr", Decimal("25000")))
check("glued Dr", annotated_txn_direction("ATM WDL 5,000.00Dr"), ("dr", Decimal("5000.00")))
check("spaced Cr", annotated_txn_direction("CASH DEP 40,000 Cr 140,000"), ("cr", Decimal("40000")))
check("glued Cr with period", annotated_txn_direction("5,000Cr."), ("cr", Decimal("5000")))
check("balance-only Dr ignored (2 tokens)", annotated_txn_direction("NEFT 25,000 975,000 Dr"), None)
check("conflicting Dr and Cr -> no evidence", annotated_txn_direction("25,000 Dr 25,000 Cr"), None)
check("Dr without preceding number ignored", annotated_txn_direction("REF DR CHG 500.00"), None)
check("title Dr. Smith ignored", annotated_txn_direction("Dr. Smith visited"), None)

print("== 5. Adversarial: Dr marker after a bare reference number ==")
# A reference number (not a money token) followed by 'DR' must not hijack
# the transaction direction or amount: the positional heuristic knows
# 500.00 is the debit.  The annotation guard must reject the bare integer.
line = "REF 12345 DR CHG 500.00 975,000.00"
check("annotated direction rejects bare ref", annotated_txn_direction(line), None)
d, c = _debit_credit(
    [Decimal("500.00"), Decimal("975000.00")], line, PROFILE
)
check("debit survives reference+DR line", d, Decimal("500.00"))
check("credit empty on reference+DR line", c, None)

print("== 6. Debit/credit assignment sanity ==")
d, c = _debit_credit([Decimal("25000"), Decimal("975000")], "NEFT 25,000 Dr 975,000", PROFILE)
check("Dr annotation sets debit", (d, c), (Decimal("25000"), None))
d, c = _debit_credit([Decimal("40000"), Decimal("140000")], "CASH DEP 40,000 Cr 140,000", PROFILE)
check("Cr annotation sets credit", (d, c), (None, Decimal("40000")))

print("== 7. Zero/O inside ordinary text is untouched ==")
check("plain sentence with O", parse_amount_with_evidence("HELLO WORLD").value, None)
# Repair only applies to pure amount tokens, never prose: letters that stay
# letters block the repair (the caller passes word-level tokens).
check("prose-wrapped amount not repaired", parse_amount_with_evidence("totalling 1,5OO.5O INR").value, None)
check("word-level token repairs", parse_amount_with_evidence("1,5OO.5O").value, Decimal("1500.50"))

print("== 8. Repair refuses impossible repairs ==")
check("letters that stay letters", parse_amount_with_evidence("12XY.34").value, None)
check("garbage stays None", parse_amount_with_evidence("1,2,3,4,5.6.7").value, None)
check("empty string", parse_amount_with_evidence("").value, None)
check("lone separator", parse_amount_with_evidence(".").value, None)

failed = [r for r in results if not r[2]]
print(f"\n{len(results) - len(failed)}/{len(results)} passed")
if failed:
    print("FAILURES:")
    for name, detail, _ok in failed:
        print(f"  - {name}: {detail}")
    sys.exit(1)
print("ADVERSARIAL REVIEW PASSED")
