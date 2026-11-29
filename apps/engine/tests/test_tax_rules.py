"""Tax rules as data: thresholds, the profile they produce, and the advisory flags."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from apps.engine import tax_rules
from apps.engine.folder_health import analyse
from apps.engine.packs import PACKS, infer_traits


def profile(pack_key: str = "small_regular", scheme: str = "regular", sector: str = "goods", turnover: float = 1_000_000.0):
    traits = infer_traits({"invoice_total": turnover, "hsn_codes": 1 if sector == "goods" else 0, "sac_codes": 1 if sector == "services" else 0})
    return tax_rules.profile_for(PACKS[pack_key], traits, {"scheme": scheme})


class ThresholdTests(unittest.TestCase):
    def test_registration_thresholds(self) -> None:
        self.assertEqual(tax_rules.registration_threshold("goods"), 4_000_000)
        self.assertEqual(tax_rules.registration_threshold("goods", "Arunachal Pradesh"), 2_000_000)
        self.assertEqual(tax_rules.registration_threshold("services"), 2_000_000)
        self.assertEqual(tax_rules.registration_threshold("services", "Mizoram"), 1_000_000)

    def test_composition_limits(self) -> None:
        self.assertEqual(tax_rules.composition_limit("goods"), 15_000_000)
        self.assertEqual(tax_rules.composition_limit("goods", "Sikkim"), 7_500_000)
        self.assertEqual(tax_rules.composition_limit("services"), 5_000_000)


class ProfileTests(unittest.TestCase):
    def test_regular_profile_carries_the_law_and_its_sources(self) -> None:
        result = profile().to_dict()
        self.assertEqual(result["scheme"], "regular")
        self.assertEqual(result["rules_as_of"], tax_rules.RULES_AS_OF)
        self.assertTrue(result["sources"])

    def test_composition_rate_depends_on_the_sector(self) -> None:
        goods = profile(scheme="composition", sector="goods")
        services = profile(scheme="composition", sector="services")
        self.assertAlmostEqual(goods.composition_rate, 0.01)
        self.assertAlmostEqual(services.composition_rate, 0.06)

    def test_large_turnover_turns_on_e_invoicing(self) -> None:
        self.assertFalse(profile(turnover=10_000_000).e_invoicing)
        self.assertTrue(profile(turnover=60_000_000).e_invoicing)


class CompositionTests(unittest.TestCase):
    def test_charging_tax_under_composition_is_serious(self) -> None:
        findings = tax_rules.assess(
            profile(scheme="composition"),
            {"invoice_total": 3_000_000, "invoices_with_tax": 4},
        )
        codes = {finding["code"] for finding in findings}
        self.assertIn("composition_charges_tax", codes)
        self.assertEqual(
            next(f for f in findings if f["code"] == "composition_charges_tax")["severity"], "high"
        )

    def test_interstate_and_credit_and_limit(self) -> None:
        findings = tax_rules.assess(
            profile(scheme="composition"),
            {
                "invoice_total": 20_000_000,
                "interstate": True,
                "purchase_tax": 45_000,
                "invoices_with_tax": 0,
            },
        )
        codes = {finding["code"] for finding in findings}
        self.assertIn("composition_interstate", codes)
        self.assertIn("composition_no_credit", codes)
        self.assertIn("composition_over_limit", codes)


class RegularTests(unittest.TestCase):
    def test_unregistered_above_the_threshold_is_high(self) -> None:
        findings = tax_rules.assess(
            profile(), {"invoice_total": 5_000_000, "registered": False, "invoices_with_tax": 0}
        )
        codes = {finding["code"] for finding in findings}
        self.assertIn("registration_likely_required", codes)

    def test_tax_below_the_threshold_is_only_a_prompt(self) -> None:
        findings = tax_rules.assess(
            profile(), {"invoice_total": 500_000, "registered": True, "invoices_with_tax": 2}
        )
        codes = {finding["code"] for finding in findings}
        self.assertIn("tax_charged_below_threshold", codes)

    def test_e_invoicing_and_blocked_credit_and_reverse_charge(self) -> None:
        findings = tax_rules.assess(
            profile(turnover=60_000_000),
            {
                "invoice_total": 60_000_000,
                "registered": True,
                "invoices_with_tax": 6,
                "irn_present": 0,
                "blocked_credit_tax": 9000,
                "blocked_credit_heads": ["motor vehicle"],
                "reverse_charge_tax": 1800,
                "largest_supplier_total": 6_000_000,
            },
        )
        codes = {finding["code"] for finding in findings}
        self.assertIn("e_invoicing_missing", codes)
        self.assertIn("blocked_credit", codes)
        self.assertIn("reverse_charge", codes)
        self.assertIn("purchase_tds", codes)

    def test_a_clean_folder_raises_nothing(self) -> None:
        findings = tax_rules.assess(
            profile(),
            {
                "invoice_total": 5_000_000,
                "registered": True,
                "invoices_with_tax": 3,
                "invoices_without_tax": 0,
            },
        )
        self.assertEqual(findings, [])


class WordTests(unittest.TestCase):
    def test_blocked_heads_are_named_from_the_lines(self) -> None:
        heads = tax_rules.blocked_credit_heads(
            ["Car purchase - motor vehicle", "Business consulting", "Hotel stay for audit"]
        )
        self.assertIn("motor vehicle", heads)
        self.assertIn("food and beverages", heads)
        self.assertNotEqual(heads, ["business consulting"])

    def test_reverse_charge_words(self) -> None:
        self.assertTrue(tax_rules.looks_like_reverse_charge("Goods transport agency charges"))
        self.assertTrue(tax_rules.looks_like_reverse_charge("Legal service fees"))
        self.assertFalse(tax_rules.looks_like_reverse_charge("Consulting services"))


class IntegrationTests(unittest.TestCase):
    def test_the_pack_chooses_the_tax_profile_in_a_real_folder(self) -> None:
        from apps.engine.tests.test_office_documents import write_docx

        with tempfile.TemporaryDirectory() as tmp:
            write_docx(
                Path(tmp) / "invoice.docx",
                [
                    "Tax Invoice",
                    "Invoice No: INV-1",
                    "Invoice Date: 02/07/2026",
                    "Supplier GSTIN: 29ABCDE1234F1Z5",
                ],
                [["Description", "HSN", "Amount"], ["Consulting", "998221", "2,500.00"]],
            )

            result = analyse(Path(tmp), answers={"scheme": "composition"})

            self.assertEqual(result["tax"]["scheme"], "composition")
            self.assertEqual(result["tax"]["rules_as_of"], tax_rules.RULES_AS_OF)
            self.assertEqual(result["pack"]["key"], "micro_proprietor")
            self.assertIn("tax", result)


if __name__ == "__main__":
    unittest.main()
