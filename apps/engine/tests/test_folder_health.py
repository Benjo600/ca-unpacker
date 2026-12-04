"""Folder health: inventory, duplicates, conversion and cross-document checks."""
from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from apps.engine import packs
from apps.engine.canonical import inspect_file, plan_folder, report
from apps.engine.folder_health import analyse, format_report

from apps.engine.tests.test_office_documents import write_docx

GSTIN = "29AABCR9603R1ZM"


def bank_docx(path: Path, *, closing: str = "1,11,299.50") -> Path:
    return write_docx(
        path,
        ["HDFC Bank", "Account Number: 50100123456789 IFSC: HDFC0000123"],
        [
            ["Date", "Narration", "Withdrawal", "Deposit", "Balance"],
            ["01/07/2026", "Opening Balance", "", "", "1,00,000.00"],
            ["03/07/2026", "UPI/ABC TRADERS", "2,500.00", "", "97,500.00"],
            ["05/07/2026", "NEFT RECEIVED", "", "15,000.00", "1,12,500.00"],
            ["09/07/2026", "CHEQUE CLEARED", "1,200.50", "", closing],
            ["", "Closing Balance", "", "", closing],
        ],
    )


def invoice_docx(
    path: Path, *, number: str = "INV-2026-0421", amount: str = "2,500.00", note: str = ""
) -> Path:
    paragraphs = [
        "Tax Invoice",
        f"Invoice No: {number}",
        "Invoice Date: 02/07/2026",
        f"Supplier GSTIN: {GSTIN}",
        "Place of Supply: Karnataka",
    ]
    if note:
        paragraphs.append(note)
    return write_docx(
        path,
        paragraphs,
        [
            ["Description", "HS N", "Amount"],
            ["Consulting services", "998221", amount],
        ],
    )


def gstr2b_json(path: Path, *, number: str = "INV-2026-0421", value: float = 2500.0) -> Path:
    payload = {
        "gstin": "29ZZZZZ9999Z1Z5",
        "rtnprd": "072026",
        "data": {
            "docdata": {
                "b2b": [
                    {
                        "ctin": GSTIN,
                        "inv": [
                            {
                                "inum": number,
                                "idt": "02-07-2026",
                                "val": value,
                                "txval": value,
                                "itms": [{"itm_det": {"rt": 18, "txval": value, "camt": 0, "samt": 0, "igst": 0}}],
                            }
                        ],
                    }
                ]
            }
        },
    }
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


class InventoryTests(unittest.TestCase):
    def test_exact_duplicate_is_collapsed_to_one_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            original = invoice_docx(Path(tmp) / "invoice.docx")
            copy = Path(tmp) / "invoice (1).docx"
            copy.write_bytes(original.read_bytes())

            plan = plan_folder([Path(tmp)])
            names = {item.path.name: item for item in plan.items}
            self.assertIsNotNone(names["invoice (1).docx"].duplicate_of)
            self.assertIsNone(names["invoice.docx"].duplicate_of)
            self.assertEqual(plan.summary()["duplicates"], 1)

    def test_same_invoice_rescanned_is_grouped_as_near_duplicate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invoice_docx(Path(tmp) / "invoice.docx")
            # A rescan is a fresh file, not a byte-for-byte copy: it carries the
            # same printed facts on different bytes.
            invoice_docx(Path(tmp) / "invoice_rescan.docx", note="Scanned from the office printer")

            plan = plan_folder([Path(tmp)])

            self.assertEqual(len(plan.canonical), 1)
            duplicate = plan.duplicates[0]
            self.assertIn("same invoice identity", duplicate.duplicate_reason)

    def test_unusable_format_says_what_to_ask_for(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pages = Path(tmp) / "board_pack.pages"
            pages.write_bytes(b"not really a pages file")

            item = inspect_file(pages)

            self.assertIsNotNone(item.error)
            self.assertIn("export it as PDF", item.error)

    def test_report_lists_duplicates_and_unreadable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invoice_docx(Path(tmp) / "invoice.docx")
            (Path(tmp) / "notes.msg").write_bytes(b"email")
            plan = plan_folder([Path(tmp)])

            payload = report(plan)

            self.assertEqual(payload["unreadable"][0]["path"].endswith("notes.msg"), True)


class FolderHealthTests(unittest.TestCase):
    def test_clean_folder_links_invoice_to_bank_and_2b(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bank_docx(Path(tmp) / "hdfc_statement_july.docx")
            invoice_docx(Path(tmp) / "invoice.docx")
            gstr2b_json(Path(tmp) / "GSTR-2B_July.json")

            result = analyse(Path(tmp))

            kinds = {link["kind"] for link in result["links"]}
            self.assertIn("invoice_paid", kinds)
            self.assertIn("invoice_in_2b", kinds)
            self.assertFalse([f for f in result["findings"] if f["severity"] == "high"])
            self.assertIn("GSTR-3B", " ".join(m["document"] for m in result["missing"]))

    def test_balance_that_does_not_add_up_is_high_severity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bank_docx(Path(tmp) / "hdfc_statement_july.docx", closing="99,999.00")

            result = analyse(Path(tmp))

            codes = {finding["code"] for finding in result["findings"]}
            self.assertIn("balance_chain", codes)
            high = [f for f in result["findings"] if f["severity"] == "high"]
            self.assertTrue(high)

    def test_same_invoice_number_with_two_values_is_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invoice_docx(Path(tmp) / "invoice_a.docx", number="INV-77", amount="2,500.00")
            invoice_docx(Path(tmp) / "invoice_b.docx", number="INV-77", amount="3,100.00")

            result = analyse(Path(tmp))

            codes = {finding["code"] for finding in result["findings"]}
            self.assertIn("invoice_conflict", codes)

    def test_invoice_missing_from_2b_is_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invoice_docx(Path(tmp) / "invoice.docx", number="INV-2026-0421")
            gstr2b_json(Path(tmp) / "GSTR-2B_July.json", number="INV-2026-0999")

            result = analyse(Path(tmp))

            codes = {finding["code"] for finding in result["findings"]}
            self.assertIn("invoice_not_in_2b", codes)

    def test_pack_is_chosen_from_the_documents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invoice_docx(Path(tmp) / "invoice.docx")
            result = analyse(Path(tmp))

            self.assertEqual(result["traits"]["sector"], "services")
            self.assertEqual(result["pack"]["key"], "services_professional")

    def test_answers_override_the_guess_and_are_reflected_in_the_pack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            invoice_docx(Path(tmp) / "invoice.docx")

            result = analyse(Path(tmp), answers={"scheme": "composition"})

            self.assertEqual(result["pack"]["key"], "micro_proprietor")
            self.assertFalse([q for q in result["questions"] if q["id"] == "scheme"])

    def test_report_is_readable_text(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bank_docx(Path(tmp) / "hdfc_statement_july.docx", closing="99,999.00")
            text = format_report(analyse(Path(tmp)))

            self.assertIn("# Folder health", text)
            self.assertIn("Findings", text)


class PackTests(unittest.TestCase):
    def test_turnover_bands(self) -> None:
        traits = packs.infer_traits({"invoice_total": 500_000})
        self.assertEqual(traits.turnover_band, "micro")
        traits = packs.infer_traits({"invoice_total": 5_000_000})
        self.assertEqual(traits.turnover_band, "small")
        traits = packs.infer_traits({"invoice_total": 50_000_000})
        self.assertEqual(traits.turnover_band, "large")

    def test_company_name_is_recognised_and_settles_the_entity_question(self) -> None:
        traits = packs.infer_traits({"names": ["Sunrise Traders Private Limited"]})
        self.assertEqual(traits.entity, "company")
        self.assertNotIn("entity", [q["trait"] for q in packs.questions(traits)])

    def test_unproven_traits_become_questions_with_a_guess(self) -> None:
        traits = packs.infer_traits({})
        asked = packs.questions(traits)
        self.assertIn("scheme", [q["trait"] for q in asked])
        self.assertIn("cash_heavy", [q["trait"] for q in asked])

    def test_proven_traits_are_not_asked_about(self) -> None:
        traits = packs.infer_traits(
            {"invoice_total": 900_000, "invoices_with_tax": 4, "invoices_without_tax": 0}
        )
        self.assertEqual(traits.scheme, "regular")
        self.assertNotIn("scheme", [q["trait"] for q in packs.questions(traits)])

    def test_composition_answer_picks_the_tolerant_pack(self) -> None:
        traits = packs.infer_traits({})
        pack = packs.resolve_pack(traits, {"scheme": "composition"})
        self.assertEqual(pack.key, "micro_proprietor")
        self.assertGreater(pack.amount_tolerance, 1.0)


if __name__ == "__main__":
    unittest.main()
