"""Every record's money must be reported exactly once.

Regression for the defect where GSTR-2B and purchase/sales register rows (one
unsigned amount, no debit/credit column and no voucher marker) were silently
dropped from both the debit and credit totals, so two screens could disagree
about the same run.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

GSTIN = "27AAPFU0939F1ZV"


def unsigned_row(**overrides):
    """A GSTR-2B / register style row: one amount, no debit/credit, no marker."""

    row = {
        "supplier_gstin": GSTIN,
        "invoice_number": "INV/001",
        "invoice_date": "2026-07-12",
        "taxable_value": 1000,
        "igst": 180,
        "invoice_value": 1180,
        "supplier_name": "Acme Traders",
        "currency": "INR",
        "source": "GSTR-2B_July.json",
    }
    row.update(overrides)
    return row


def directed_row(direction: str, **overrides):
    """A bank/ledger style row that states its own debit or credit."""

    row = {
        "date": "2026-07-14",
        "description": "NEFT ACME TRADERS INV/001",
        "party_name": "Acme Traders",
        "invoice_number": "INV/001",
        "amount": 1180,
        "currency": "INR",
        "source": "HDFC.pdf",
    }
    row.update(overrides)
    amount = row.get("amount")
    if direction == "debit":
        row["debit"] = amount
    else:
        row["credit"] = amount
    return row


def _bucket_total(totals) -> float:
    return round(
        float(totals["debit_total"])
        + float(totals["credit_total"])
        + float(totals["undirected_total"]),
        2,
    )


class DirectionTotalsTests(unittest.TestCase):
    def test_run_where_every_row_has_empty_direction(self) -> None:
        from apps.engine.recon_engine import match_records

        result = match_records(
            [
                unsigned_row(),
                unsigned_row(invoice_number="INV/002", invoice_value=2200),
            ],
            [
                unsigned_row(invoice_number="INV-1"),
                unsigned_row(invoice_number="INV-2", invoice_value=2000),
            ],
        )
        totals = result["totals"]
        self.assertEqual(totals["debit_total"], 0.0)
        self.assertEqual(totals["credit_total"], 0.0)
        self.assertEqual(totals["undirected_total"], 6560.0)
        self.assertEqual(totals["records_amount_total"], 6560.0)
        self.assertEqual(totals["debit_records"], 0)
        self.assertEqual(totals["credit_records"], 0)
        self.assertEqual(totals["undirected_records"], 4)
        self.assertEqual(_bucket_total(totals), 6560.0)

    def test_run_with_a_mix_of_directed_and_undirected_rows(self) -> None:
        from apps.engine.recon_engine import match_records

        result = match_records(
            [
                unsigned_row(),
                directed_row("debit", amount=500, invoice_number="INV/777"),
            ],
            [
                unsigned_row(invoice_number="INV-1"),
                directed_row("credit", amount=700, invoice_number="INV-888"),
            ],
        )
        totals = result["totals"]
        self.assertEqual(totals["debit_total"], 500.0)
        self.assertEqual(totals["credit_total"], 700.0)
        self.assertEqual(totals["undirected_total"], 2360.0)
        self.assertEqual(totals["debit_records"], 1)
        self.assertEqual(totals["credit_records"], 1)
        self.assertEqual(totals["undirected_records"], 2)
        self.assertEqual(totals["left_amount"], 1680.0)
        self.assertEqual(totals["right_amount"], 1880.0)
        self.assertEqual(_bucket_total(totals), 3560.0)

    def test_buckets_account_for_every_record_exactly_once(self) -> None:
        from apps.engine.recon_engine import match_records

        result = match_records(
            [
                unsigned_row(),
                directed_row("debit", amount=500, invoice_number="INV/777"),
                unsigned_row(invoice_number="INV/003", invoice_value=90),
            ],
            [
                unsigned_row(invoice_number="INV-1"),
                directed_row("credit", amount=700, invoice_number="INV-888"),
                unsigned_row(invoice_number="INV/004", invoice_value=40),
            ],
        )
        totals = result["totals"]
        bucket_total = _bucket_total(totals)
        # The invariant: the direction buckets are the whole run.
        self.assertAlmostEqual(
            bucket_total,
            round(totals["left_amount"] + totals["right_amount"], 2),
            places=2,
        )
        self.assertAlmostEqual(bucket_total, totals["records_amount_total"], places=2)
        # ...and each record appears in exactly one proposal, so summing the
        # proposal payloads gives back the same money.
        records_in_rows = round(
            sum(
                float(record.get("amount") or 0)
                for row in result["rows"]
                for side in ("left", "right")
                for record in row[side]
            ),
            2,
        )
        self.assertAlmostEqual(records_in_rows, totals["records_amount_total"], places=2)
        counted_records = sum(
            len(row["left"]) + len(row["right"]) for row in result["rows"]
        )
        self.assertEqual(
            counted_records, totals["left_rows"] + totals["right_rows"]
        )
        self.assertEqual(
            totals["debit_records"]
            + totals["credit_records"]
            + totals["undirected_records"],
            totals["left_rows"] + totals["right_rows"],
        )


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
