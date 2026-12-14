"""API and database contracts for the hosted surface.

Read as text because Deno is not installed here. These guard the properties a
deployment review must not silently lose: capped bodies, no org id accepted from
a customer request, no permissive policies, no anonymous grants, no internal
error text returned, and no credential-bearing CORS.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FUNCTIONS = ROOT / "supabase" / "functions"
MIGRATIONS = ROOT / "supabase" / "migrations"

CUSTOMER_FUNCTIONS = (
    "check-quota",
    "heartbeat",
    "record-usage",
    "latest-release",
    "support-bot",
    "support-request",
    "support-tickets",
    "support-ticket",
)


def _function_sources() -> dict[str, str]:
    sources: dict[str, str] = {}
    for directory in FUNCTIONS.iterdir():
        if not directory.is_dir() or directory.name == "_shared":
            continue
        index = directory / "index.ts"
        if index.is_file():
            sources[directory.name] = index.read_text(encoding="utf-8", errors="replace")
    return sources


def _sql() -> str:
    return "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in sorted(MIGRATIONS.glob("*.sql"))
    )


class RequestHandlingTests(unittest.TestCase):
    def test_no_function_reads_a_body_without_the_capped_helper(self) -> None:
        for name, text in _function_sources().items():
            self.assertNotIn("req.json()", text, f"{name} reads the body uncapped")
            self.assertNotIn("request.json()", text, name)

    def test_the_helper_enforces_a_size_limit_before_parsing(self) -> None:
        helper = (FUNCTIONS / "_shared" / "validate.ts").read_text(encoding="utf-8")
        self.assertIn("MAX_JSON_BODY_BYTES", helper)
        self.assertIn("readBoundedText", helper)
        self.assertIn("413", helper)
        # The cap is checked while reading and before JSON.parse.
        self.assertLess(helper.index("total > limit"), helper.index("JSON.parse"))

    def test_cors_never_allows_credentials(self) -> None:
        cors = (FUNCTIONS / "_shared" / "cors.ts").read_text(encoding="utf-8")
        self.assertNotIn("Allow-Credentials", cors)
        # Bearer tokens, not cookies: a wildcard origin cannot read a session by
        # itself, but it must never be paired with credentials.
        self.assertIn("authorization", cors.lower())

    def test_internal_error_text_is_not_returned_to_callers(self) -> None:
        for name, text in _function_sources().items():
            for line in text.splitlines():
                if "errorResponse(" not in line:
                    continue
                self.assertNotRegex(
                    line, r"errorResponse\(\s*(err|error|e)\.message",
                    f"{name} may leak an internal message",
                )

    def test_the_service_key_is_never_placed_in_a_response(self) -> None:
        for name, text in _function_sources().items():
            for line in text.splitlines():
                if "jsonResponse(" in line or "success" in line:
                    self.assertNotIn("SERVICE_ROLE", line, name)


class TenantScopingTests(unittest.TestCase):
    def test_customer_functions_do_not_accept_an_organisation_from_the_body(self) -> None:
        sources = _function_sources()
        for name in CUSTOMER_FUNCTIONS:
            text = sources[name]
            for line in text.splitlines():
                if "rejectExtraKeys(" in line:
                    self.assertNotIn("org_id", line, name)
                    self.assertNotIn("orgId", line, name)

    def test_customer_functions_derive_the_org_from_the_signed_in_user(self) -> None:
        sources = _function_sources()
        for name in ("check-quota", "record-usage", "heartbeat"):
            text = sources[name]
            self.assertRegex(text, r"requireUser\(req\)", name)
            self.assertRegex(text, r"user\.id", name)

    def test_admin_functions_validate_the_target_identifier(self) -> None:
        sources = _function_sources()
        accepts_org = re.compile(
            r"searchParams\.get\(\s*[\"']org_id[\"']\s*\)|body\.org_id"
        )
        for name, text in sources.items():
            if not name.startswith("admin-"):
                continue
            if accepts_org.search(text):
                self.assertRegex(text, r"requireUuid\(", name)


class DatabasePolicyTests(unittest.TestCase):
    def test_no_permissive_policy_for_authenticated_users(self) -> None:
        sql = _sql().lower()
        for pattern in ("using (true)", "using(true)", "with check (true)"):
            self.assertNotIn(pattern, sql)

    def test_no_anonymous_grants(self) -> None:
        sql = _sql().lower()
        self.assertNotRegex(sql, r"grant\s+[^;]*\bto\s+anon\b")

    def test_every_customer_table_has_row_level_security(self) -> None:
        sql = _sql()
        tables = set(
            re.findall(r"create table(?: if not exists)?\s+public\.(\w+)", sql, re.I)
        )
        enabled = set(
            re.findall(
                r"alter table\s+public\.(\w+)\s+enable row level security", sql, re.I
            )
        )
        self.assertTrue(tables)
        self.assertEqual(sorted(tables - enabled), [])

    def test_a_profile_cannot_be_read_for_another_account(self) -> None:
        sql = _sql()
        policies = re.findall(r"create policy[^;]+;", sql, re.I)
        profile = [p for p in policies if "profiles" in p.lower()]
        self.assertTrue(profile, "no policy found for profiles")
        self.assertTrue(
            any("auth.uid()" in p for p in profile),
            "the profiles policy does not use auth.uid()",
        )


class SecretHandlingTests(unittest.TestCase):
    def test_the_service_key_appears_only_in_the_shared_client(self) -> None:
        for path in FUNCTIONS.rglob("*.ts"):
            text = path.read_text(encoding="utf-8", errors="replace")
            if "SUPABASE_SERVICE_ROLE_KEY" not in text:
                continue
            self.assertEqual(
                path.name, "auth.ts",
                f"{path} reads the service-role key directly",
            )

    def test_no_service_key_value_is_committed(self) -> None:
        for path in FUNCTIONS.rglob("*.ts"):
            text = path.read_text(encoding="utf-8", errors="replace")
            self.assertNotRegex(
                text, r"eyJ[a-zA-Z0-9_-]{20,}\.[a-zA-Z0-9_-]{20,}\."
            )


if __name__ == "__main__":
    unittest.main()
