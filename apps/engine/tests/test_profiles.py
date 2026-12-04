from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest.mock import patch

from apps.engine.profiles import (
    CUSTOM_KEY,
    ENTITY_TYPES,
    PROFESSIONS,
    entity_type_options,
    normalize_profile,
    presumptive_allowed,
    profile_options,
    profession_options,
    resolve_profile,
)


class ProfileCatalogTests(unittest.TestCase):
    def test_catalog_keys_are_unique_and_slugged(self) -> None:
        keys = [profession.key for profession in PROFESSIONS]
        self.assertEqual(len(keys), len(set(keys)))
        for key in keys:
            self.assertRegex(key, r"^[a-z][a-z0-9_]*$")

    def test_every_profession_carries_a_usable_rule_pack(self) -> None:
        for profession in PROFESSIONS:
            with self.subTest(profession=profession.key):
                self.assertTrue(profession.summary)
                self.assertTrue(profession.expense_heads)
                self.assertTrue(profession.capital_hint)
                self.assertTrue(profession.watch)
                self.assertTrue(profession.gst.typical_rate)
                self.assertTrue(profession.gst.note)
                self.assertTrue(profession.tds)
                for rule in profession.tds:
                    self.assertIn(rule.code, {"194J", "194C", "194H", "194I"})
                    self.assertGreater(rule.threshold, 0)
                    self.assertTrue(rule.law_ref)

    def test_options_are_json_serialisable_for_the_desktop_bridge(self) -> None:
        payload = profile_options()
        json.dumps(payload)
        self.assertEqual(len(payload["professions"]), len(PROFESSIONS))
        self.assertEqual(len(payload["entity_types"]), len(ENTITY_TYPES))
        self.assertTrue(payload["as_of"])

    def test_option_helpers_match_the_catalog(self) -> None:
        self.assertEqual(len(profession_options()), len(PROFESSIONS))
        self.assertEqual(len(entity_type_options()), len(ENTITY_TYPES))


class NormalizeProfileTests(unittest.TestCase):
    def test_empty_profile_is_allowed(self) -> None:
        profile = normalize_profile(None)
        self.assertEqual(profile["profession_key"], "")
        self.assertIsNone(profile["gst_registered"])
        self.assertEqual(profile["banks"], [])

    def test_catalog_profession_takes_the_catalog_label(self) -> None:
        profile = normalize_profile(
            {"profession_key": "doctor", "profession_label": "ignored"}
        )
        self.assertEqual(profile["profession_key"], "doctor")
        self.assertEqual(profile["profession_label"], "Doctor / clinic")

    def test_unknown_profession_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "not in the list"):
            normalize_profile({"profession_key": "astronaut"})

    def test_custom_profession_needs_a_label(self) -> None:
        with self.assertRaisesRegex(ValueError, "Describe the profession"):
            normalize_profile({"profession_key": CUSTOM_KEY})

    def test_custom_label_alone_becomes_a_custom_profile(self) -> None:
        profile = normalize_profile({"profession_label": "Veterinary practice"})
        self.assertEqual(profile["profession_key"], CUSTOM_KEY)
        self.assertEqual(profile["profession_label"], "Veterinary practice")

    def test_gst_flag_accepts_words_and_booleans(self) -> None:
        self.assertIs(normalize_profile({"gst_registered": "yes"})["gst_registered"], True)
        self.assertIs(normalize_profile({"gst_registered": "No"})["gst_registered"], False)
        self.assertIsNone(normalize_profile({"gst_registered": ""})["gst_registered"])
        with self.assertRaisesRegex(ValueError, "registered for GST"):
            normalize_profile({"gst_registered": "maybe"})

    def test_unknown_entity_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "entity type"):
            normalize_profile({"entity_type": "cooperative"})

    def test_banks_are_cleaned_and_deduped(self) -> None:
        profile = normalize_profile({"banks": "HDFC, SBI; hdfc / ICICI"})
        self.assertEqual(profile["banks"], ["HDFC", "SBI", "ICICI"])

    def test_long_notes_are_cut_not_rejected(self) -> None:
        profile = normalize_profile({"notes": "x" * 900})
        self.assertEqual(len(profile["notes"]), 500)


class ResolveProfileTests(unittest.TestCase):
    def test_legacy_client_without_profile_fields_does_not_crash(self) -> None:
        resolved = resolve_profile({"id": 1, "name": "Acme", "gstin": None})
        self.assertFalse(resolved["is_set"])
        self.assertEqual(resolved["summary"], "No profile set")
        self.assertEqual(resolved["rules"]["key"], CUSTOM_KEY)

    def test_profile_summary_and_rules_are_built_from_columns(self) -> None:
        resolved = resolve_profile(
            {
                "id": 2,
                "name": "Dr Mehta",
                "gstin": None,
                "profession_key": "doctor",
                "profession_label": "Doctor / clinic",
                "entity_type": "proprietorship",
                "gst_registered": 0,
                "profile_json": '{"books": "Tally", "banks": ["HDFC"]}',
            }
        )
        self.assertTrue(resolved["is_set"])
        self.assertIn("Doctor / clinic", resolved["summary"])
        self.assertIn("Not GST registered", resolved["summary"])
        self.assertEqual(resolved["rules"]["presumptive"]["section"], "44ADA")
        self.assertEqual(resolved["details"]["books"], "Tally")

    def test_custom_profession_uses_the_generic_pack(self) -> None:
        resolved = resolve_profile(
            {"profession_key": CUSTOM_KEY, "profession_label": "Veterinary practice"}
        )
        self.assertTrue(resolved["custom"])
        self.assertEqual(resolved["rules"]["label"], "Veterinary practice")
        self.assertIsNone(resolved["rules"]["presumptive"])

    def test_broken_stored_json_falls_back_instead_of_raising(self) -> None:
        resolved = resolve_profile(
            {"profession_key": "doctor", "profile_json": "{not json"}
        )
        self.assertTrue(resolved["is_set"])
        self.assertEqual(resolved["details"]["banks"], [])

    def test_presumptive_gate_follows_entity_type(self) -> None:
        self.assertTrue(presumptive_allowed("proprietorship"))
        self.assertTrue(presumptive_allowed("partnership"))
        self.assertTrue(presumptive_allowed(""))
        self.assertFalse(presumptive_allowed("llp"))
        self.assertFalse(presumptive_allowed("pvt_ltd"))


class DefaultProfessionTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, {"LOCALAPPDATA": directory.name})
        env.start()
        self.addCleanup(env.stop)

    def test_setting_round_trip_and_reset(self) -> None:
        from apps.engine.settings import get_default_profession, load_settings, save_settings, set_default_profession

        save_settings({"keep_me": True})
        self.assertEqual(get_default_profession(), "")
        self.assertEqual(set_default_profession(" doctor "), "doctor")
        self.assertEqual(get_default_profession(), "doctor")
        self.assertEqual(set_default_profession(""), "")
        self.assertEqual(get_default_profession(), "")
        self.assertTrue(load_settings()["keep_me"])
        self.assertFalse(resolve_profile({})["is_set"])

    def test_rejects_invalid_values_and_ignores_corrupt_saved_values(self) -> None:
        from apps.engine.settings import get_default_profession, save_settings, set_default_profession

        set_default_profession("doctor")
        for invalid in ("unknown", CUSTOM_KEY, None, ["doctor"]):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    set_default_profession(invalid)
                self.assertEqual(get_default_profession(), "doctor")
                save_settings({"default_profession": invalid})
                self.assertEqual(get_default_profession(), "")
                self.assertFalse(resolve_profile({})["is_set"])
                set_default_profession("doctor")

    def test_default_keeps_client_details_and_affects_treatment(self) -> None:
        from apps.engine.settings import set_default_profession
        from apps.engine.treatment import evaluate_treatment

        client = {
            "entity_type": "llp",
            "gst_registered": False,
            "profile_json": '{"books": "Tally", "banks": ["HDFC"], "notes": "Keep this"}',
        }
        rows = [{"tax": 180.0, "invoice_value": 1180.0}]
        self.assertEqual(resolve_profile(client)["profession_key"], "")

        set_default_profession("doctor")
        inherited = resolve_profile(client)
        self.assertEqual(inherited["profession_key"], "doctor")
        self.assertIn("(default)", inherited["summary"])
        self.assertEqual(inherited["entity_type"], "llp")
        self.assertIs(inherited["gst_registered"], False)
        self.assertEqual(inherited["details"]["books"], "Tally")
        self.assertEqual(inherited["details"]["banks"], ["HDFC"])
        self.assertEqual(inherited["details"]["notes"], "Keep this")
        treatment = evaluate_treatment(profile=inherited, sales_rows=rows)
        self.assertIn("gst_tax_on_exempt", {flag["code"] for flag in treatment["flags"]})

        set_default_profession("ca_firm")
        inherited = resolve_profile(client)
        self.assertEqual(inherited["profession_key"], "ca_firm")
        treatment = evaluate_treatment(profile=inherited, sales_rows=rows)
        codes = {flag["code"] for flag in treatment["flags"]}
        self.assertNotIn("gst_tax_on_exempt", codes)
        self.assertIn("gst_registration_review", codes)

    def test_client_specific_professions_always_take_precedence(self) -> None:
        from apps.engine.settings import set_default_profession

        set_default_profession("doctor")
        self.assertEqual(resolve_profile({"profession_key": "lawyer"})["profession_key"], "lawyer")
        for specific in (
            {"profession_key": CUSTOM_KEY, "profession_label": "Veterinary clinic"},
            {"profession_label": "Veterinary clinic"},
        ):
            with self.subTest(specific=specific):
                explicit = resolve_profile(specific)
                self.assertEqual(explicit["profession_key"], CUSTOM_KEY)
                self.assertEqual(explicit["rules"]["label"], "Veterinary clinic")
                self.assertNotIn("(default)", explicit["summary"])

    def test_unrecognised_explicit_profession_does_not_get_default_rules(self) -> None:
        from apps.engine.settings import set_default_profession

        set_default_profession("doctor")
        resolved = resolve_profile({"profession_key": "retired_preset"})
        self.assertFalse(resolved["is_set"])
        self.assertEqual(resolved["rules"]["key"], CUSTOM_KEY)


if __name__ == "__main__":
    unittest.main()
