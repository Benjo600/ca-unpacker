"""Regressions for the second 19 Dec 2026 swarm polish findings (F4/F5/F9).

Covers workflow-specific unmatched explanations, local dashboard timestamps,
and party names preserved in a manual-match field comparison.
"""

from __future__ import annotations

import json
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

from apps.engine.tests.test_recon_regressions_2026_12_19 import (
    _ServiceCase,
    _gstr_row,
    _invoice_row,
    _register_row,
)

BANK_WORDS = (
    "bank",
    "cheque",
    "unpresented",
    "deposit in transit",
    "books record the payment",
    "books record the receipt",
)


class UnmatchedExplanationWordingTests(_ServiceCase):
    def _assert_neutral_explanation(self, explanation: str) -> None:
        lowered = explanation.lower()
        for word in BANK_WORDS:
            self.assertNotIn(word, lowered, explanation)
        self.assertIn("counterpart", lowered, explanation)
        self.assertIn("different period", lowered, explanation)

    def test_purchase_invoice_register_unmatched_uses_neutral_wording(self) -> None:
        from apps.engine.recon_service import get_exceptions, get_run_rows

        invoice_file = self.add_file("Tax_Invoice_Acme.pdf", "invoice")
        self.add_row(
            invoice_file,
            "invoice",
            _invoice_row(
                invoice_number="ACME/26-27/0142",
                supplier_name="Acme Traders",
                invoice_date="2026-07-12",
                invoice_value=11800,
                taxable_value=10000,
                igst=1800,
            ),
        )
        register_file = self.add_file("Tally_Daybook.xml", "tally")
        self.add_row(
            register_file,
            "tally",
            _register_row(
                invoice_number="PUR-88",
                gstin="29AABCR9603R1ZM",
                party_name="Acme Traders",
                invoice_date="2026-07-12",
                amount=11800,
                taxable_value=10000,
                igst=1800,
                voucher_type="Purchase",
                source="Tally_Daybook.xml",
            ),
        )
        run = self.run_workflow("invoices_purchase_register")
        self.assertTrue(run["available"])

        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        register_row = next(
            row
            for row in rows
            if any(record.get("reference") == "PUR-88" for record in row.get("right", []))
        )
        explanation = register_row["explanation"]
        self._assert_neutral_explanation(explanation)
        self.assertIn("timing_difference", register_row["exception_categories"])

        exceptions = [
            item
            for item in get_exceptions({"run_id": run["id"]})["exceptions"]
            if "PUR-88" in (item.get("title") or "")
        ]
        self.assertTrue(exceptions)
        for item in exceptions:
            self.assertEqual(item["description"], explanation)
            self._assert_neutral_explanation(item["description"])

    def test_gst_purchase_register_unmatched_uses_neutral_wording(self) -> None:
        from apps.engine.recon_service import get_exceptions, get_run_rows

        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        self.add_row(gstr_file, "gstr_2b", _gstr_row(invoice_number="ONLY2B/001"))
        tally_file = self.add_file("Tally_July.xml", "tally")
        self.add_row(
            tally_file,
            "tally",
            _register_row(
                gstin="27AABCM1234A1Z2",
                party_name="Mehta Supplies",
                invoice_number="ONLYBOOKS/9",
                invoice_date="2026-07-25",
                amount=3540,
                taxable_value=3000,
                igst=None,
            ),
        )
        run = self.run_workflow("gst_2b_purchase_register")
        self.assertTrue(run["available"])

        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        register_row = next(
            row
            for row in rows
            if any(record.get("reference") == "ONLYBOOKS/9" for record in row.get("right", []))
        )
        explanation = register_row["explanation"]
        self._assert_neutral_explanation(explanation)
        self.assertIn("timing_difference", register_row["exception_categories"])

        exceptions = [
            item
            for item in get_exceptions({"run_id": run["id"]})["exceptions"]
            if "ONLYBOOKS/9" in (item.get("title") or "")
        ]
        self.assertTrue(exceptions)
        for item in exceptions:
            self.assertEqual(item["description"], explanation)
            self._assert_neutral_explanation(item["description"])

    def test_bank_workflow_keeps_bank_specific_unmatched_wording(self) -> None:
        from apps.engine.recon_service import get_exceptions, get_run_rows

        bank_file = self.add_file("Bank_July.pdf", "bank")
        self.add_row(
            bank_file,
            "bank",
            {
                "date": "2026-07-20",
                "description": "UPI OTHER PAYMENT",
                "debit": 999,
                "credit": None,
                "source": "Bank_July.pdf",
            },
        )
        tally_file = self.add_file("Tally.xml", "tally")
        self.add_row(
            tally_file,
            "tally",
            {
                "date": "2026-07-12",
                "cheque_ref": "CHQ-1001",
                "party_name": "Acme Traders",
                "amount": 5000,
                "voucher_type": "Payment",
                "source": "Tally.xml",
            },
        )
        run = self.run_workflow("bank_accounting")
        self.assertTrue(run["available"])

        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        ledger_row = next(
            row
            for row in rows
            if any(record.get("reference") == "CHQ-1001" for record in row.get("right", []))
        )
        explanation = ledger_row["explanation"]
        self.assertIn("bank", explanation.lower())
        self.assertIn("unpresented cheque", explanation.lower())
        self.assertIn("timing_difference", ledger_row["exception_categories"])

        exceptions = [
            item
            for item in get_exceptions({"run_id": run["id"]})["exceptions"]
            if "CHQ-1001" in (item.get("title") or "")
        ]
        self.assertTrue(exceptions)
        for item in exceptions:
            self.assertEqual(item["description"], explanation)
            self.assertIn("unpresented cheque", item["description"].lower())


class DashboardTimestampPresentationTests(_ServiceCase):
    def test_dashboard_recent_activity_and_latest_reconciliation_present_local_time(self) -> None:
        from apps.engine.dashboard import get_dashboard
        from apps.engine.db import Job, ReconRun, get_session

        self.add_file("Tax_Invoice_Acme.pdf", "invoice")
        self.add_file("Tally_Daybook.xml", "tally")

        fixed_created = datetime(2026, 12, 19, 10, 20, 0)  # DB stores UTC
        fixed_finished = datetime(2026, 12, 19, 10, 22, 19)
        fixed_completed = datetime(2026, 12, 19, 10, 33, 18)
        session = get_session()
        try:
            job = session.get(Job, self.job["id"])
            self.assertIsNotNone(job)
            job.status = "done_with_warnings"
            job.created_at = fixed_created
            job.finished_at = fixed_finished
            run = ReconRun(
                run_uuid="dashboardlocal1234567890abcdef",
                client_id=self.client["id"],
                period_id=self.period["id"],
                workflow_id="invoices_purchase_register",
                workflow_label="Purchase Invoices vs Purchase Register",
                client_name="Acme",
                period_label="Jul 2026",
                financial_year="2026-27",
                status="completed",
                completion_status="completed_with_exceptions",
                counts_json="{}",
                totals_json=json.dumps(
                    {
                        "matched_records": 0,
                        "unmatched_records": 2,
                        "records_processed": 2,
                        "match_rate": 0.0,
                    }
                ),
                completed_at=fixed_completed,
                created_at=fixed_completed,
            )
            session.add(run)
            session.commit()
            run_id = run.id
        finally:
            session.close()

        ist = timezone(timedelta(hours=5, minutes=30))

        def fake_as_local(value=None):
            if value is None:
                value = datetime.now(timezone.utc)
            if isinstance(value, date) and not isinstance(value, datetime):
                value = datetime(value.year, value.month, value.day)
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            return value.astimezone(ist)

        with patch("apps.engine.timestamps.as_local", fake_as_local):
            dashboard = get_dashboard()

        activity = next(
            item for item in dashboard["recent_activity"] if item["job_id"] == self.job["id"]
        )
        self.assertEqual(activity["client_name"], "Acme")
        self.assertEqual(activity["period_label"], "Jul 2026")
        self.assertEqual(activity["created_at"], "2026-12-19T15:50:00+05:30")
        self.assertEqual(activity["finished_at"], "2026-12-19T15:52:19+05:30")
        self.assertNotEqual(activity["finished_at"], "2026-12-19T10:22:19")

        latest = dashboard["latest_reconciliation"]
        self.assertTrue(latest["available"])
        self.assertEqual(latest["run_id"], run_id)
        self.assertEqual(latest["workflow_label"], "Purchase Invoices vs Purchase Register")
        self.assertEqual(latest["generated_at"], "2026-12-19T16:03:18+05:30")
        self.assertNotEqual(latest["generated_at"], "2026-12-19T10:33:18")


class ManualMatchComparisonTests(_ServiceCase):
    def test_manual_match_comparison_keeps_party_from_both_sources(self) -> None:
        from apps.engine.recon_service import get_match_detail, get_run_rows, manual_match

        invoice_file = self.add_file("Tax_Invoice_Acme.pdf", "invoice")
        self.add_row(
            invoice_file,
            "invoice",
            _invoice_row(
                invoice_number="ACME/26-27/0142",
                supplier_name="Acme Traders",
                invoice_value=11800,
                taxable_value=10000,
                igst=1800,
            ),
        )
        register_file = self.add_file("Tally_Daybook.xml", "tally")
        self.add_row(
            register_file,
            "tally",
            _register_row(
                invoice_number="PUR-88",
                party_name="Acme Traders",
                amount=12000,
                taxable_value=10000,
                igst=1800,
                source="Tally_Daybook.xml",
            ),
        )
        run = self.run_workflow("invoices_purchase_register")
        self.assertTrue(run["available"])

        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        left = next(item for item in rows if item["left"])
        right = next(item for item in rows if item["right"])
        self.assertEqual(left["left"][0]["party"], "Acme Traders")
        self.assertEqual(right["right"][0]["party"], "Acme Traders")

        matched = manual_match(
            {
                "run_id": run["id"],
                "left_ids": [left["left"][0]["row_id"]],
                "right_ids": [right["right"][0]["row_id"]],
                "reason": "Supplier confirmed the invoice and register entry",
            },
            "partner@firm.in",
        )
        detail = get_match_detail(matched["id"])
        fields = {item["field"]: item for item in detail["match"]["matched_fields"]}
        self.assertIn("Party", fields)
        self.assertEqual(fields["Party"]["left"], "Acme Traders")
        self.assertEqual(fields["Party"]["right"], "Acme Traders")
        self.assertIs(fields["Party"]["matched"], True)


class ManualMatchExplanationTests(_ServiceCase):
    def test_manual_match_explanation_joins_reason_punctuation_cleanly(self) -> None:
        from apps.engine.db import ReconMatch, get_session
        from apps.engine.recon_service import get_match_detail, get_run_rows, manual_match

        invoice_file = self.add_file("Tax_Invoice_Acme.pdf", "invoice")
        register_file = self.add_file("Tally_Daybook.xml", "tally")
        cases = [
            ("Verified against signed invoice.", "Verified against signed invoice."),
            ("Verified against signed invoice!", "Verified against signed invoice!"),
            ("Verified against signed invoice?", "Verified against signed invoice?"),
            ("Verified against signed invoice", "Verified against signed invoice."),
        ]
        for index, _ in enumerate(cases, start=1):
            self.add_row(
                invoice_file,
                "invoice",
                _invoice_row(
                    invoice_number=f"ACME/26-27/{index:04d}",
                    supplier_name="Acme Traders",
                    invoice_date="2026-07-12",
                    invoice_value=11800,
                    taxable_value=10000,
                    igst=1800,
                ),
            )
            self.add_row(
                register_file,
                "tally",
                _register_row(
                    invoice_number=f"PUR-{index}",
                    party_name=f"Vendor {index}",
                    invoice_date="2026-07-12",
                    amount=2000 + index * 100,
                    taxable_value=1700 + index * 85,
                    igst=306 + index * 15,
                    voucher_type="Purchase",
                    source="Tally_Daybook.xml",
                ),
            )
        run = self.run_workflow("invoices_purchase_register")
        self.assertTrue(run["available"])
        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]

        for index, (reason, expected_reason) in enumerate(cases, start=1):
            with self.subTest(reason=reason):
                left = next(
                    row
                    for row in rows
                    if any(
                        record.get("reference") == f"ACME/26-27/{index:04d}"
                        for record in row.get("left", [])
                    )
                )
                right = next(
                    row
                    for row in rows
                    if any(
                        record.get("reference") == f"PUR-{index}"
                        for record in row.get("right", [])
                    )
                )
                matched = manual_match(
                    {
                        "run_id": run["id"],
                        "left_ids": [left["left"][0]["row_id"]],
                        "right_ids": [right["right"][0]["row_id"]],
                        "reason": reason,
                    },
                    "partner@firm.in",
                )
                expected_explanation = (
                    f"Manually matched by partner@firm.in. Reason: {expected_reason} "
                    "Source values were not modified."
                )
                self.assertEqual(matched["explanation"], expected_explanation)
                self.assertEqual(matched["decision_reason"], reason)
                self.assertNotIn("..", matched["explanation"])

                session = get_session()
                try:
                    stored = session.get(ReconMatch, matched["id"])
                    self.assertIsNotNone(stored)
                    self.assertEqual(stored.explanation, expected_explanation)
                    self.assertEqual(stored.decision_reason, reason)
                finally:
                    session.close()

                detail = get_match_detail(matched["id"])
                self.assertEqual(detail["match"]["explanation"], expected_explanation)
                self.assertEqual(detail["match"]["decision_reason"], reason)
                audit = next(
                    event for event in detail["audit"] if event["action"] == "manual_match"
                )
                self.assertEqual(audit["reason"], reason)


if __name__ == "__main__":
    unittest.main()
