"""Regressions for the second 19 Dec 2026 swarm (recon-owned findings).

Covers GSTR-1 HSN summary exclusion from reconciliation datasets, partition-safe
run counts/proposed records, workbook decision timestamp presentation, and
strict rule-set validation plus legacy poisoned config sanitisation.
"""

from __future__ import annotations

import json
import re
import unittest
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import load_workbook

from apps.engine.tests.test_recon_regressions_2026_12_19 import (
    _ServiceCase,
    _gstr_row,
    _register_row,
)

OTHER_GSTIN = "29AABCR9603R1ZM"


class Gstr1HsnSummaryExclusionTests(_ServiceCase):
    def _gstr1_fixture(self) -> Path:
        payload = {
            "gstin": OTHER_GSTIN,
            "fp": "072026",
            "b2b": [
                {
                    "ctin": "27AAPFU0939F1ZV",
                    "inv": [
                        {
                            "inum": "BN/101",
                            "idt": "12-07-2026",
                            "val": 5000,
                            "pos": "27",
                            "itms": [
                                {
                                    "itm_det": {
                                        "txval": 4237.29,
                                        "iamt": 762.71,
                                        "camt": 0,
                                        "samt": 0,
                                        "csamt": 0,
                                    }
                                }
                            ],
                        }
                    ],
                }
            ],
            "hsn": {
                "data": [
                    {
                        "hsn_sc": "9983",
                        "desc": "Professional services",
                        "uqc": "OTH",
                        "qty": 0,
                        "txval": 4500,
                        "iamt": 0,
                        "camt": 0,
                        "samt": 0,
                        "csamt": 0,
                    }
                ]
            },
        }
        folder = Path(self._tmp.name) / "fixtures"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "GSTR1_July.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_hsn_summary_stays_out_of_gstr1_reconciliation_and_keeps_its_sheet(self) -> None:
        from apps.engine.pack.gstr_xlsx import write_gstr_1
        from apps.engine.parsers.gstr import parse_gstr_file
        from apps.engine.recon_datasets import datasets_for_period

        fixture = self._gstr1_fixture()
        parsed = parse_gstr_file(fixture, "gstr_1", filename="GSTR1_July.json")
        self.assertNotIn("error", parsed, parsed.get("error"))
        rows = parsed["rows"]
        self.assertEqual(len(rows), 2)
        self.assertEqual([row.get("document_type") for row in rows], ["B2B", "HSN"])
        # HSN summary stays in the GSTR-1 workbook.
        pack_path = Path(self._tmp.name) / "GSTR_1_Formatted.xlsx"
        write_gstr_1(
            pack_path,
            rows,
            meta={"client_name": "Acme", "period_label": "Jul 2026"},
        )
        book = load_workbook(pack_path, data_only=True)
        try:
            self.assertIn("HSN", book.sheetnames)
            hsn_values = [
                cell
                for row in book["HSN"].iter_rows(values_only=True)
                for cell in row
                if cell is not None
            ]
            normalized = [
                int(v)
                if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit())
                else v
                for v in hsn_values
            ]
            self.assertIn(9983, normalized)
        finally:
            book.close()

        gstr_file = self.add_file("GSTR1_July.json", "gstr_1")
        for row in rows:
            self.add_row(gstr_file, "gstr_1", row)
        # Confirm the HSN summary really is stored on the file.
        from apps.engine.db import ExtractedRow, get_session

        session = get_session()
        try:
            self.assertEqual(
                session.query(ExtractedRow)
                .filter(ExtractedRow.file_id == gstr_file)
                .count(),
                2,
            )
        finally:
            session.close()

        datasets = datasets_for_period(self.period["id"])
        self.assertEqual(len(datasets["gstr_1"]), 1)
        self.assertEqual(datasets["gstr_1"][0]["invoice_number"], "BN/101")

        sales = self.add_file("Tally.xml", "tally")
        self.add_row(
            sales,
            "tally",
            _register_row(
                gstin="27AAPFU0939F1ZV",
                invoice_number="BN-101",
                invoice_date="2026-07-12",
                taxable_value=4237.29,
                igst=762.71,
                amount=5000,
                party_name="Acme Traders",
                voucher_type="Sales",
                register="sales",
                source="Tally.xml",
            ),
        )
        run = self.run_workflow("gstr_1_sales_register")
        self.assertTrue(run["available"])
        self.assertEqual(run["counts"]["total"], 1)
        self.assertEqual(run["counts"]["matched"], 1)
        self.assertEqual(run["counts"]["unmatched"], 0)
        from apps.engine.recon_service import get_run_rows

        stored_rows = get_run_rows(run["id"], {"page_size": 100})
        self.assertEqual(stored_rows["total"], 1)
        blob = json.dumps(stored_rows, default=str)
        self.assertIn("BN/101", blob)
        self.assertNotIn("9983", blob)
        self.assertNotIn("HSN summary", blob)


class ReconCountsConsistencyTests(_ServiceCase):
    def test_engine_counts_partition_rows_and_separate_proposed_and_reversal(self) -> None:
        from apps.engine.recon_engine import match_records

        left = [
            _gstr_row(invoice_number="INV/001"),
            _gstr_row(invoice_number="AMB-1"),
            _gstr_row(
                invoice_number="CN/9",
                invoice_value=590,
                taxable=500,
                igst=90,
                document_type="CREDIT NOTE",
            ),
        ]
        right = [
            _register_row(invoice_number="INV-1"),
            _register_row(invoice_number="AMB-1-A"),
            _register_row(invoice_number="AMB-1-B"),
            _register_row(
                invoice_number="CN-9",
                amount=590,
                taxable_value=500,
                igst=90,
            ),
        ]
        result = match_records(left, right)
        counts = result["counts"]
        self.assertEqual(counts["total"], len(result["rows"]))
        self.assertEqual(
            sum(value for key, value in counts.items() if key != "total"),
            len(result["rows"]),
        )
        self.assertEqual(counts["matched"], 1)
        self.assertEqual(counts["proposed"], 1)
        self.assertEqual(counts["reversal_candidate"], 1)
        self.assertEqual(counts["unmatched"], 2)
        self.assertEqual(counts["exact"], 0)
        self.assertEqual(counts["review"], 0)
        totals = result["totals"]
        self.assertEqual(totals["proposed_records"], 1)
        self.assertEqual(totals["reversal_records"], 2)
        self.assertEqual(
            totals["matched_records"]
            + totals["unmatched_records"]
            + totals["proposed_records"]
            + totals["duplicate_records"]
            + totals["reversal_records"],
            totals["left_rows"] + totals["right_rows"],
        )

    def test_persisted_run_counts_rows_totals_and_control_centre_agree(self) -> None:
        from apps.engine.recon_report import export_reconciliation
        from apps.engine.recon_service import (
            control_centre,
            get_run,
            get_run_rows,
        )

        gstr_file = self.add_file("GSTR-2B_July.json", "gstr_2b")
        for row in (
            _gstr_row(invoice_number="INV/001"),
            _gstr_row(invoice_number="AMB-1"),
            _gstr_row(
                invoice_number="CN/9",
                invoice_value=590,
                taxable=500,
                igst=90,
                document_type="CREDIT NOTE",
            ),
        ):
            self.add_row(gstr_file, "gstr_2b", row)
        tally_file = self.add_file("Tally.xml", "tally")
        for row in (
            _register_row(invoice_number="INV-1"),
            _register_row(invoice_number="AMB-1-A"),
            _register_row(invoice_number="AMB-1-B"),
            _register_row(
                invoice_number="CN-9",
                amount=590,
                taxable_value=500,
                igst=90,
            ),
        ):
            self.add_row(tally_file, "tally", row)

        run = self.run_workflow("gst_2b_purchase_register")
        stored = get_run(run["id"])
        counts = stored["counts"]
        totals = stored["totals"]
        rows = get_run_rows(run["id"], {"page_size": 100})["rows"]
        self.assertEqual(len(rows), 5)
        self.assertEqual(counts["total"], len(rows))
        self.assertEqual(
            sum(value for key, value in counts.items() if key != "total"),
            len(rows),
        )
        status_histogram = Counter(row["status"] for row in rows)
        self.assertEqual(
            {
                key: value
                for key, value in counts.items()
                if value and key != "total"
            },
            dict(status_histogram),
        )
        proposed_records = sum(
            len(row["left"]) + len(row["right"])
            for row in rows
            if row["status"] == "proposed"
        )
        reversal_records = sum(
            len(row["left"]) + len(row["right"])
            for row in rows
            if row["status"] == "reversal_candidate"
        )
        self.assertEqual(totals["proposed_records"], proposed_records)
        self.assertEqual(totals["proposed_records"], 1)
        self.assertEqual(totals["reversal_records"], reversal_records)
        self.assertEqual(totals["reversal_records"], 2)
        self.assertEqual(
            totals["matched_records"]
            + totals["unmatched_records"]
            + totals["proposed_records"]
            + totals["duplicate_records"]
            + totals["reversal_records"],
            totals["records_processed"],
        )
        self.assertEqual(totals["records_processed"], 7)
        self.assertEqual(totals["matched_records"], 2)
        self.assertEqual(totals["unmatched_records"], 2)
        self.assertEqual(totals["duplicate_records"], 0)

        centre = control_centre({})
        metrics = centre["metrics"]
        self.assertEqual(metrics["records_processed"], totals["records_processed"])
        self.assertEqual(metrics["matched_records"], totals["matched_records"])
        self.assertEqual(metrics["unmatched_records"], totals["unmatched_records"])
        self.assertEqual(metrics["duplicate_records"], totals["duplicate_records"])
        recent = next(item for item in centre["recent_runs"] if item["id"] == run["id"])
        self.assertEqual(recent["counts"], counts)
        self.assertEqual(recent["totals"]["proposed_records"], 1)
        self.assertEqual(recent["totals"]["reversal_records"], 2)

        exported = export_reconciliation(run["id"])
        book = load_workbook(exported["xlsx"], read_only=True, data_only=True)
        try:
            summary = {
                str(row[0]).strip(): row[1]
                for row in book["Executive Summary"].iter_rows(min_row=1, max_col=2, values_only=True)
                if row and row[0] is not None and len(row) > 1
            }
        finally:
            book.close()
        self.assertEqual(int(summary["Total records processed"]), 7)
        self.assertEqual(int(summary["Matched records"]), 2)
        self.assertEqual(int(summary["Unmatched records"]), 2)
        # One proposed record plus two reversal-candidate records.
        self.assertEqual(int(summary["Requiring investigation"]), 3)


class DecisionTimestampPresentationTests(_ServiceCase):
    def _recon(self) -> dict:
        local_iso = datetime(2026, 12, 19, 15, 46, 58).astimezone().replace(microsecond=0).isoformat()
        row = {
            "status": "amount_mismatch",
            "reason": "Amounts differ by 20.00.",
            "party": "Acme Traders",
            "gstin": "27AAPFU0939F1ZV",
            "invoice_2b": "INV/001",
            "invoice_books": "INV-1",
            "date_2b": "2026-07-12",
            "date_books": "2026-07-12",
            "amount_2b": 1180.0,
            "amount_books": 1200.0,
            "amount_diff": 20.0,
            "decision": "accepted",
            "decision_label": "Accepted",
            "decision_reason": "Rate difference agreed",
            "decision_note": "",
            "decision_by": "partner@firm.in",
            "decision_at": local_iso,
            "source_2b": "GSTR-2B_July.json#b2b[0]",
            "source_books": "Tally.xml#row[0]",
        }
        return {
            "rows": [row],
            "counts": {"amount_mismatch": 1},
            "totals": {},
            "decisions": {
                "counts": {"accepted": 1, "rejected": 0, "noted": 0, "undecided": 0, "new": 0},
            },
            "mixed_currencies": False,
            "tolerances": {"days": 7, "amount": 2.0},
        }

    def test_exceptions_and_summary_and_master_grid_use_display_timestamp(self) -> None:
        from apps.engine.pack.recon_xlsx import write_master_grid
        from apps.engine.recon_exports import write_audit_summary, write_exceptions_workbook

        recon = self._recon()
        folder = Path(self._tmp.name) / "exports"
        folder.mkdir(parents=True, exist_ok=True)
        expected = "19-12-2026 15:46"

        exceptions = write_exceptions_workbook(
            folder / "Exceptions_Only.xlsx",
            client_name="Acme",
            period_label="Jul 2026",
            recon=recon,
        )
        book = load_workbook(exceptions, data_only=True)
        try:
            sheet = book["Exceptions"]
            rows = list(sheet.iter_rows())
            header_index, headers = next(
                (index, [cell.value for cell in row])
                for index, row in enumerate(rows)
                if row and row[0].value == "Status"
            )
            col = headers.index("Decided on") + 1
            value = next(
                row[col - 1].value
                for row in rows[header_index + 1 :]
                if row and row[0].value == "Amount mismatch"
            )
        finally:
            book.close()
        self.assertEqual(value, expected)
        self.assertRegex(str(value), r"^\d{2}-\d{2}-\d{4} \d{2}:\d{2}$")
        self.assertNotIn("T", str(value))

        summary = write_audit_summary(
            folder / "Reconciliation_Summary.xlsx",
            client_name="Acme",
            period_label="Jul 2026",
            recon=recon,
        )
        book = load_workbook(summary, data_only=True)
        try:
            sheet = book["Summary"]
            rows = list(sheet.iter_rows())
            header_index, headers = next(
                (index, [cell.value for cell in row])
                for index, row in enumerate(rows)
                if row and row[0].value == "GSTIN" and row[1].value == "Invoice"
            )
            col = headers.index("Decided on") + 1
            value = next(
                row[col - 1].value
                for row in rows[header_index + 1 :]
                if row and row[0].value == "27AAPFU0939F1ZV"
            )
        finally:
            book.close()
        self.assertEqual(value, expected)

        master = write_master_grid(
            folder / "Master.xlsx",
            recon,
            {"client": "Acme", "period": "Jul 2026", "firm": "Test firm"},
        )
        book = load_workbook(master, data_only=True)
        try:
            sheet = book["Grid"]
            headers = [cell.value for cell in next(sheet.iter_rows(min_row=1, max_row=1))]
            col = headers.index("Decided on") + 1
            value = sheet.cell(row=2, column=col).value
        finally:
            book.close()
        self.assertEqual(value, expected)


class RuleValidationAndPoisonTests(_ServiceCase):
    def test_normalise_rules_rejects_non_finite_and_drops_unknown_keys(self) -> None:
        from apps.engine.recon_engine import normalise_rules

        for payload in (
            {"amount_tolerance": float("nan")},
            {"x": float("nan")},
            {"x": float("inf")},
            {"weights": {"reference": float("nan"), "extra": float("-inf")}},
            {"ruleset": {"tolerance_amount": float("nan")}},
            {"action": "manual_match", "left": [{"x": float("nan")}]},
            {"amount_tolerance": "NaN"},
        ):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "finite"):
                    normalise_rules(payload)

        rules = normalise_rules(
            {
                "amount_tolerance": 0.5,
                "unknown_key": "drop me",
                "weights": {"reference": 40, "bogus": 5},
            }
        )
        self.assertEqual(rules["amount_tolerance"], 0.5)
        self.assertNotIn("unknown_key", rules)
        self.assertEqual(rules["weights"]["reference"], 40.0)
        self.assertNotIn("bogus", rules["weights"])
        json.dumps(rules, allow_nan=False)

    def test_save_rule_set_rejects_poisoned_payloads_without_storing(self) -> None:
        from apps.engine.recon_service import list_rule_sets, save_rule_set

        before = len(list_rule_sets()["rulesets"])
        payloads = (
            {"name": "Bad", "workflow_id": "gst_2b_purchase_register", "config": {"x": float("nan")}},
            {"name": "Bad", "workflow_id": "gst_2b_purchase_register", "config": {"x": float("inf")}},
            {
                "name": "Bad",
                "workflow_id": "gst_2b_purchase_register",
                "config": {"ruleset": {"tolerance_amount": float("nan")}},
            },
            {"action": "manual_match", "left": [{"x": float("nan")}]},
            {
                "name": "Bad",
                "workflow_id": "gst_2b_purchase_register",
                "config": {"weights": {"reference": float("-inf")}},
            },
        )
        for payload in payloads:
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "finite"):
                    save_rule_set(payload, "partner@firm.in")
        self.assertEqual(len(list_rule_sets()["rulesets"]), before)

        saved = save_rule_set(
            {
                "name": "Strict review",
                "workflow_id": "gst_2b_purchase_register",
                "config": {
                    "amount_tolerance": 0.5,
                    "x": "ignored",
                    "weights": {"reference": 40, "injected": 99},
                },
            },
            "partner@firm.in",
        )
        self.assertEqual(saved["config"]["amount_tolerance"], 0.5)
        self.assertNotIn("x", saved["config"])
        self.assertNotIn("injected", saved["config"]["weights"])
        strict = list_rule_sets("gst_2b_purchase_register")
        json.dumps(strict, allow_nan=False)
        decoded = next(item for item in strict["rulesets"] if item["id"] == saved["id"])
        self.assertEqual(decoded["config"]["amount_tolerance"], 0.5)
        self.assertNotIn("x", decoded["config_json"])
        # Extract of stored raw JSON must also be strict.
        from apps.engine.db import ReconRuleSet, get_session, reset_engine

        session = get_session()
        try:
            raw = session.get(ReconRuleSet, saved["id"]).config_json
        finally:
            session.close()
        json.loads(raw)
        json.dumps(json.loads(raw), allow_nan=False)

    def test_legacy_poisoned_db_row_reads_safe_after_restart(self) -> None:
        from apps.engine.db import ReconRuleSet, get_session, reset_engine
        from apps.engine.recon_service import get_ruleset, list_rule_sets

        poisoned = {
            "amount_tolerance": 2.5,
            "x": float("nan"),
            "ext": float("inf"),
            "wrong_type": "NaN",
            "weights": {"reference": 35, "bogus": float("-inf")},
        }
        session = get_session()
        try:
            row = ReconRuleSet(
                name="Legacy poisoned",
                workflow_id="gst_2b_purchase_register",
                client_id=None,
                version=1,
                is_default=0,
                config_json=json.dumps(poisoned),  # old writer allowed NaN/Inf
                notes="",
                created_by="legacy",
                created_at=datetime.now(timezone.utc),
            )
            session.add(row)
            session.commit()
            row_id = row.id
        finally:
            session.close()

        reset_engine()  # simulate an app restart against the same library
        listed = list_rule_sets("gst_2b_purchase_register")
        json.dumps(listed, allow_nan=False)
        decoded = next(item for item in listed["rulesets"] if item["id"] == row_id)
        config = decoded["config"]
        self.assertEqual(config["amount_tolerance"], 2.5)
        self.assertEqual(config["weights"]["reference"], 35.0)
        self.assertNotIn("x", config)
        self.assertNotIn("ext", config)
        self.assertNotIn("wrong_type", config)
        self.assertNotIn("bogus", config["weights"])
        self.assertNotIn("x", decoded["config_json"])
        self.assertNotIn("ext", decoded["config_json"])
        self.assertNotIn("wrong_type", decoded["config_json"])
        one = get_ruleset(row_id)
        json.dumps(one, allow_nan=False)
        self.assertEqual(one["config"]["amount_tolerance"], 2.5)
        self.assertNotIn("x", one["config_json"])


if __name__ == "__main__":
    unittest.main()
