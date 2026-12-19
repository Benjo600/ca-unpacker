"""Regressions for accuracy stress findings (2026-12-19): F1, F2, F4."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "stress2_accuracy"
BIG = FIXTURES / "Tax_Invoice_Big_30_lines.pdf"
HIGH = FIXTURES / "Tax_Invoice_HighValue_lakh.pdf"
VAR_A = FIXTURES / "VarA_QtyNumericDesc.pdf"
VAR_B = FIXTURES / "VarB_NoNameTraders.pdf"
VAR_C = FIXTURES / "VarC_YearDescQty2.pdf"
VAR_D = FIXTURES / "VarD_MissingAmount.pdf"
VAR_E = FIXTURES / "VarE_GarbageHsnRow.pdf"
VAR_F = FIXTURES / "VarF_4digitHsn.pdf"
VAR_G = FIXTURES / "VarG_HsnInMoney.pdf"
VAR_H = FIXTURES / "VarH_8digitHsn.pdf"
VAR_I = FIXTURES / "VarI_WeirdQty.pdf"
VAR_J = FIXTURES / "VarJ_ProfMalformed.pdf"
VAR_K = FIXTURES / "VarK_ProfValid.pdf"
VAR_L = FIXTURES / "VarL_LongDescHsn.pdf"
WHOLE_1 = FIXTURES / "Whole1_Consulting.pdf"
WHOLE_2 = FIXTURES / "Whole2_Retainer.pdf"
WHOLE_3 = FIXTURES / "Whole3_Small.pdf"
WHOLE_4 = FIXTURES / "Whole4_Decimal.pdf"
TALLY_BUSY = FIXTURES / "Tally_Daybook_busy.xml"
TALLY_XML = FIXTURES / "Tally_Daybook.xml"
ZOHO_40 = FIXTURES / "Zoho_Books_40rows.csv"
ZOHO_1 = FIXTURES / "Zoho_Books_Invoices.csv"

LAWYER_PROFILE = {
    "profession_key": "lawyer",
    "entity_type": "proprietorship",
    "gst_registered": True,
}


def _sheet_rows(path: str | Path, sheet_name: str) -> list[dict]:
    book = load_workbook(path)
    sheet = book[sheet_name]
    headers = [cell.value for cell in sheet[1]]
    rows = [
        dict(zip(headers, values))
        for values in sheet.iter_rows(min_row=2, values_only=True)
    ]
    book.close()
    return rows


class AccuracyStressRegressionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="caunpacker_accuracy_stress_")
        self._old_local = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        if self._old_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = self._old_local
        self._tmp.cleanup()

    def _import(
        self,
        paths: list[Path],
        *,
        profile: dict | None = None,
        period_name: str = "Jul 2026",
        client_gstin: str = "29AABCR9603R1ZM",
    ) -> dict:
        from apps.engine.clients import create_client
        from apps.engine.dump import ingest_paths, start_job
        from apps.engine.firm import save_firm
        from apps.engine.periods import create_period
        from apps.engine.pipeline import get_period_pack

        save_firm("Accuracy test firm")
        kwargs = {"gstin": client_gstin}
        if profile is not None:
            kwargs["profile"] = profile
        client = create_client("Accuracy Client", **kwargs)
        period = create_period(client["id"], period_name)
        job = start_job(period["id"])
        result = ingest_paths(job["id"], [str(path) for path in paths])
        self.assertEqual(result.get("status"), "done", result)
        pack = get_period_pack(period["id"])
        self.assertIsNotNone(pack)
        return pack

    def test_f1_big_invoice_line_items_reconcile_and_do_not_inflate_treatment(self) -> None:
        pack = self._import([BIG, HIGH, TALLY_BUSY], profile=LAWYER_PROFILE)
        self.assertFalse(pack.get("blocked"), pack.get("error"))
        outputs = {item["key"]: item for item in pack["outputs"]}
        self.assertIn("purchase", outputs)

        invoices = {
            row["Invoice no"]: row for row in _sheet_rows(outputs["purchase"]["path"], "Invoices")
        }
        big_invoice = invoices["BIG/26-27/0030"]
        self.assertEqual(big_invoice["Supplier"], "Mehta Exports Pvt Ltd")
        self.assertAlmostEqual(big_invoice["Invoice value"], 110585.0, places=2)
        self.assertAlmostEqual(big_invoice["Taxable"], 93716.10, places=2)

        line_rows = _sheet_rows(outputs["purchase"]["path"], "Line items")
        big_items = [row for row in line_rows if row["Invoice no"] == "BIG/26-27/0030"]
        self.assertEqual(len(big_items), 30)

        first = big_items[0]
        self.assertEqual(first["Description"], "Design sprint block 1")
        self.assertEqual(first["HSN"], "998314")
        self.assertEqual(first["Qty"], 1.0)
        self.assertAlmostEqual(first["Rate"], 1137.37, places=2)
        self.assertAlmostEqual(first["Taxable"], 1137.37, places=2)
        self.assertAlmostEqual(first["Tax"], 204.73, places=2)
        self.assertAlmostEqual(first["Amount"], 1342.10, places=2)

        last = big_items[-1]
        self.assertEqual(last["Description"], "Design sprint block 30")
        self.assertEqual(last["HSN"], "998314")
        self.assertEqual(last["Qty"], 1.0)
        self.assertAlmostEqual(last["Rate"], 5110.37, places=2)
        self.assertAlmostEqual(last["Taxable"], 5110.37, places=2)
        self.assertAlmostEqual(last["Amount"], 6030.24, places=2)

        self.assertEqual([row["Qty"] for row in big_items], [1.0] * 30)
        self.assertEqual({row["HSN"] for row in big_items}, {"998314"})
        for row in big_items:
            self.assertNotIn("item_layout_uncertain", str(row["Flags"] or ""))
        self.assertAlmostEqual(
            sum(row["Taxable"] for row in big_items), 93716.10, places=2
        )
        self.assertAlmostEqual(
            sum(row["Amount"] for row in big_items), 110585.10, places=2
        )

        treatment = pack["treatment"]
        self.assertEqual(treatment["unmapped"]["count"], 31)
        self.assertAlmostEqual(treatment["unmapped"]["amount"], 3060585.10, places=2)
        for head in treatment["expense_heads"]:
            self.assertLess(head["amount"], 3000000.0, head)

    def test_f2_high_value_invoice_has_no_supplier_name_from_item_line(self) -> None:
        pack = self._import([BIG, HIGH, TALLY_BUSY], profile=LAWYER_PROFILE)
        outputs = {item["key"]: item for item in pack["outputs"]}
        invoices = {
            row["Invoice no"]: row for row in _sheet_rows(outputs["purchase"]["path"], "Invoices")
        }
        high = invoices["HIGH/26-27/0001"]
        self.assertIsNone(high["Supplier"])
        self.assertEqual(high["Supplier GSTIN"], "27AAPFU0939F1ZV")
        self.assertIn("supplier_missing", str(high["Flags"] or ""))
        self.assertNotIn("Enterprise", str(high))
        self.assertNotIn("retainer", str(high))
        self.assertAlmostEqual(high["Invoice value"], 2950000.0, places=2)

        # The item itself is still read correctly; it just must never become
        # the supplier name.
        lines = _sheet_rows(outputs["purchase"]["path"], "Line items")
        item = next(row for row in lines if row["Invoice no"] == "HIGH/26-27/0001")
        self.assertEqual(item["Description"], "Enterprise retainer")
        self.assertEqual(item["HSN"], "998314")
        self.assertEqual(item["Qty"], 1.0)
        self.assertAlmostEqual(item["Taxable"], 2500000.0, places=2)
        self.assertAlmostEqual(item["Amount"], 2950000.0, places=2)

        checks = (pack.get("file_review") or {}).get("checks") or []
        identity = next(check for check in checks if check.get("area") == "Supplier identity")
        detail = identity["detail"].lower()
        self.assertIn("27aapfu0939f1zv", detail)
        self.assertIn("acme traders", detail)
        self.assertIn("mehta exports pvt ltd", detail)
        self.assertNotIn("enterprise", detail)
        self.assertNotIn("retainer", detail)
        self.assertEqual(identity["observed"]["name_count"], 2)

    def test_f1_malformed_hsn_row_withholds_numbers_and_treatment_ignores_it(self) -> None:
        pack = self._import([VAR_E, HIGH], profile=LAWYER_PROFILE)
        outputs = {item["key"]: item for item in pack["outputs"]}
        lines = _sheet_rows(outputs["purchase"]["path"], "Line items")
        garbage = next(row for row in lines if row["Invoice no"] == "GARBAGE/26-27/0005")
        self.assertEqual(garbage["Description"], "Mystery")
        for column in (
            "Qty",
            "Rate",
            "Gross",
            "Discount",
            "Taxable",
            "CGST",
            "SGST",
            "IGST",
            "Tax",
            "Tax rate %",
            "Amount",
        ):
            self.assertIsNone(garbage[column], column)
        flags = str(garbage["Flags"] or "")
        self.assertIn("item_layout_uncertain", flags)
        self.assertIn("item_values_withheld", flags)

        treatment = pack["treatment"]
        self.assertEqual(treatment["unmapped"]["count"], 1)
        self.assertAlmostEqual(treatment["unmapped"]["amount"], 2950000.0, places=2)
        samples = treatment["unmapped"]["samples"]
        self.assertTrue(samples)
        self.assertTrue(all("Mystery" not in str(sample) for sample in samples))
        for head in treatment["expense_heads"]:
            self.assertNotIn("Mystery", str(head))

    def test_valid_whole_rupee_packed_rows_are_not_withheld(self) -> None:
        pack = self._import(
            [WHOLE_1, WHOLE_2, WHOLE_3, WHOLE_4, VAR_L, VAR_K],
            profile=LAWYER_PROFILE,
        )
        self.assertFalse(pack.get("blocked"), pack.get("error"))
        outputs = {item["key"]: item for item in pack["outputs"]}
        lines = _sheet_rows(outputs["purchase"]["path"], "Line items")
        expected = {
            "WHOLE/26-27/0001": ("Consulting", 1.0, 5000.0, 5000.0, 900.0, 5900.0),
            "WHOLE/26-27/0002": ("Annual retainer", 1.0, 100000.0, 100000.0, 18000.0, 118000.0),
            "WHOLE/26-27/0003": ("Stationery", 1.0, 500.0, 500.0, 90.0, 590.0),
            "WHOLE/26-27/0004": ("Consulting", 1.0, 5000.0, 5000.0, 900.0, 5900.0),
            "VARL/26-27/0012": (
                "Enterprise 2026 support block 12",
                2.0,
                1500.0,
                3000.0,
                540.0,
                3540.0,
            ),
            "VARK/26-27/0011": ("Professional fees", 1.0, 10000.0, 10000.0, 1800.0, 11800.0),
        }
        for invoice_no, (description, qty, rate, taxable, tax, amount) in expected.items():
            row = next(item for item in lines if item["Invoice no"] == invoice_no)
            self.assertEqual(row["Description"], description, invoice_no)
            self.assertEqual(row["HSN"], "998314", invoice_no)
            self.assertEqual(row["Qty"], qty, invoice_no)
            self.assertAlmostEqual(row["Rate"], rate, places=2, msg=invoice_no)
            self.assertAlmostEqual(row["Taxable"], taxable, places=2, msg=invoice_no)
            self.assertAlmostEqual(row["Tax"], tax, places=2, msg=invoice_no)
            self.assertAlmostEqual(row["Amount"], amount, places=2, msg=invoice_no)
            flags = str(row["Flags"] or "")
            self.assertNotIn("item_layout_uncertain", flags, invoice_no)
            self.assertNotIn("item_values_withheld", flags, invoice_no)

        treatment = pack["treatment"]
        counted = sum(head["count"] for head in treatment["expense_heads"])
        counted += treatment["unmapped"]["count"]
        total = sum(head["amount"] for head in treatment["expense_heads"])
        total += treatment["unmapped"]["amount"]
        self.assertEqual(counted, 6)
        self.assertAlmostEqual(total, 145730.0, places=2)

    def test_earlier_valid_and_missing_field_variants_still_parse(self) -> None:
        pack = self._import([VAR_A, VAR_B, VAR_C, VAR_D], profile=LAWYER_PROFILE)
        outputs = {item["key"]: item for item in pack["outputs"]}
        lines = _sheet_rows(outputs["purchase"]["path"], "Line items")
        by_invoice: dict[str, list[dict]] = {}
        for row in lines:
            by_invoice.setdefault(row["Invoice no"], []).append(row)

        var_a = by_invoice["VAR/26-27/0001"]
        self.assertEqual(
            [(row["Description"], row["Qty"], row["Amount"]) for row in var_a],
            [
                ("Enterprise supplies block 12", 2.0, 2360.0),
                ("Cloud seat licence 998", 3.0, 1770.0),
                ("Support retainer", 4.0, 1180.0),
            ],
        )
        self.assertTrue(all(not str(row["Flags"] or "") for row in var_a))

        var_b = by_invoice["HIGH2/26-27/0002"][0]
        self.assertAlmostEqual(var_b["Amount"], 2950000.0, places=2)
        self.assertFalse(str(var_b["Flags"] or ""))
        invoices = {
            row["Invoice no"]: row for row in _sheet_rows(outputs["purchase"]["path"], "Invoices")
        }
        self.assertIsNone(invoices["HIGH2/26-27/0002"]["Supplier"])
        self.assertIn("supplier_missing", str(invoices["HIGH2/26-27/0002"]["Flags"] or ""))

        var_c = by_invoice["VAR/26-27/0003"][0]
        self.assertEqual(var_c["Description"], "Annual plan 2026")
        self.assertEqual(var_c["Qty"], 2.0)
        self.assertAlmostEqual(var_c["Amount"], 2360.0, places=2)
        self.assertFalse(str(var_c["Flags"] or ""))

        var_d = by_invoice["MALFORM/26-27/0004"][0]
        self.assertEqual(var_d["Description"], "Mystery item")
        self.assertEqual(var_d["Qty"], 1.0)
        self.assertIsNone(var_d["Rate"])
        self.assertAlmostEqual(var_d["Taxable"], 1000.0, places=2)
        self.assertAlmostEqual(var_d["Amount"], 1000.0, places=2)
        flags_d = str(var_d["Flags"] or "")
        self.assertIn("item_layout_uncertain", flags_d)
        self.assertNotIn("item_values_withheld", flags_d)

        treatment = pack["treatment"]
        self.assertEqual(treatment["unmapped"]["count"], 6)
        self.assertAlmostEqual(treatment["unmapped"]["amount"], 2958670.0, places=2)

    def test_all_malformed_hsn_like_variants_withheld_and_excluded_from_treatment(self) -> None:
        pack = self._import(
            [VAR_E, VAR_F, VAR_G, VAR_H, VAR_I, VAR_J, VAR_K],
            profile=LAWYER_PROFILE,
        )
        self.assertFalse(pack.get("blocked"), pack.get("error"))
        outputs = {item["key"]: item for item in pack["outputs"]}
        lines = _sheet_rows(outputs["purchase"]["path"], "Line items")
        malformed = {
            "GARBAGE/26-27/0005": "Mystery",
            "VARF/26-27/0006": "Mystery",
            "VARG/26-27/0007": "Gadget",
            "VARH/26-27/0008": "Mystery",
            "VARI/26-27/0009": "Gadget",
            "VARJ/26-27/0010": "Professional fees",
        }
        numeric_columns = (
            "Qty",
            "Rate",
            "Gross",
            "Discount",
            "Taxable",
            "CGST",
            "SGST",
            "IGST",
            "Tax",
            "Tax rate %",
            "Amount",
        )
        for invoice_no, description in malformed.items():
            row = next(item for item in lines if item["Invoice no"] == invoice_no)
            self.assertEqual(row["Description"], description, invoice_no)
            for column in numeric_columns:
                self.assertIsNone(row[column], f"{invoice_no} {column}")
            flags = str(row["Flags"] or "")
            self.assertIn("item_layout_uncertain", flags, invoice_no)
            self.assertIn("item_values_withheld", flags, invoice_no)

        valid = next(item for item in lines if item["Invoice no"] == "VARK/26-27/0011")
        self.assertAlmostEqual(valid["Amount"], 11800.0, places=2)
        self.assertFalse(str(valid["Flags"] or ""))

        treatment = pack["treatment"]
        counted = sum(head["count"] for head in treatment["expense_heads"])
        counted += treatment["unmapped"]["count"]
        total = sum(head["amount"] for head in treatment["expense_heads"])
        total += treatment["unmapped"]["amount"]
        self.assertEqual(counted, 1)
        self.assertAlmostEqual(total, 11800.0, places=2)
        samples = []
        for head in treatment["expense_heads"]:
            samples.extend(head.get("samples") or [])
        samples.extend(treatment["unmapped"].get("samples") or [])
        for sample in samples:
            self.assertNotIn(str(sample.get("party", "")), {"Mystery", "Gadget"})
            self.assertIn(sample.get("amount"), (None, 11800.0))

    def test_treatment_expense_heads_skip_withheld_rows_but_keep_usable_uncertain(self) -> None:
        from apps.engine.treatment import evaluate_treatment
        from apps.engine.tests.test_treatment import make_profile

        rows = [
            {"description": "Recovered uncertain item", "amount": 1000.0, "flags": ["item_layout_uncertain"]},
            {
                "description": "Unusable forged row",
                "amount": None,
                "taxable": None,
                "flags": ["item_layout_uncertain", "item_values_withheld"],
            },
            {"description": "Ordinary item", "amount": 2000.0, "flags": []},
        ]
        treatment = evaluate_treatment(profile=make_profile(), line_item_rows=rows)
        self.assertEqual(treatment["expense_heads"], [])
        self.assertEqual(treatment["unmapped"]["count"], 2)
        self.assertAlmostEqual(treatment["unmapped"]["amount"], 3000.0, places=2)
        narrations = " ".join(str(sample["narration"]) for sample in treatment["unmapped"]["samples"])
        self.assertIn("recovered uncertain item", narrations.lower())
        self.assertIn("ordinary item", narrations.lower())
        self.assertNotIn("unusable forged row", narrations.lower())

    def test_f4_zoho_book_rows_carry_source_identity_and_amounts(self) -> None:
        pack = self._import([ZOHO_40, ZOHO_1, TALLY_XML], period_name="Aug 2026")
        self.assertFalse(pack.get("blocked"), pack.get("error"))
        outputs = {item["key"]: item for item in pack["outputs"]}
        self.assertIn("books", outputs)
        self.assertIn("sales", outputs)

        books = _sheet_rows(outputs["books"]["path"], "Books")
        self.assertEqual(len(books), 42)
        zoho_rows = [row for row in books if "zoho" in str(row["Source"] or "").lower()]
        self.assertEqual(len(zoho_rows), 41)
        for row in zoho_rows:
            self.assertEqual(row["Type"], "Sales")
            self.assertEqual(row["Number"], row["Invoice no"])
            self.assertTrue(row["Number"])
            self.assertIsNotNone(row["Date"])
            self.assertTrue(row["Party"])
            self.assertEqual(row["GSTIN"], "27AAPFU0939F1ZV")
            self.assertAlmostEqual(row["Amount"], row["Invoice value"], places=2)
            self.assertGreater(row["Amount"], 0)

        by_source_number = {(row["Source"], row["Number"]): row for row in zoho_rows}
        self.assertIn(("Zoho_Books_40rows.csv", "INV-204"), by_source_number)
        self.assertIn(("Zoho_Books_Invoices.csv", "INV-204"), by_source_number)
        self.assertEqual(by_source_number[("Zoho_Books_40rows.csv", "INV-201")]["Party"], "North Retail, Andheri")
        self.assertEqual(by_source_number[("Zoho_Books_40rows.csv", "INV-201")]["Amount"], 607.0)
        self.assertEqual(by_source_number[("Zoho_Books_40rows.csv", "INV-204")]["Party"], "South Spices, Warje")
        self.assertEqual(by_source_number[("Zoho_Books_40rows.csv", "INV-204")]["Amount"], 658.0)
        self.assertEqual(by_source_number[("Zoho_Books_Invoices.csv", "INV-204")]["Party"], "North Retail")
        self.assertEqual(by_source_number[("Zoho_Books_Invoices.csv", "INV-204")]["Amount"], 5900.0)
        self.assertAlmostEqual(sum(row["Amount"] for row in zoho_rows), 43440.0, places=2)
        self.assertAlmostEqual(
            sum(row["Invoice value"] for row in zoho_rows), 43440.0, places=2
        )

        tally_rows = [row for row in books if str(row["Source"] or "") == "Tally_Daybook.xml"]
        self.assertEqual(len(tally_rows), 1)
        tally = tally_rows[0]
        self.assertEqual(tally["Type"], "Purchase")
        self.assertEqual(tally["Number"], "PUR-88")
        self.assertEqual(tally["Party"], "Acme Traders")
        self.assertIsNotNone(tally["Date"])
        self.assertAlmostEqual(tally["Amount"], 11800.0, places=2)
        self.assertEqual(tally["Invoice no"], "PUR-88")
        self.assertAlmostEqual(tally["Invoice value"], 11800.0, places=2)
        self.assertAlmostEqual(sum(row["Amount"] for row in books), 55240.0, places=2)

        sales = _sheet_rows(outputs["sales"]["path"], "Sales register")
        self.assertEqual(len(sales), 41)
        self.assertAlmostEqual(
            sum(row["Invoice value"] for row in sales), 43440.0, places=2
        )
        self.assertEqual({row["Invoice no"] for row in sales}, {number for _source, number in by_source_number})
        for row in sales:
            self.assertTrue(row["Party"])
            self.assertEqual(row["Party GSTIN"], "27AAPFU0939F1ZV")
            self.assertIsNotNone(row["Date"])
            book_row = by_source_number[(row["Source"], row["Invoice no"])]
            self.assertAlmostEqual(row["Invoice value"], book_row["Amount"], places=2)


if __name__ == "__main__":
    unittest.main()
