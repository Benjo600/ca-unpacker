"""Authorization wiring contracts for the hosted API and database.

These read the Deno sources and SQL migrations as text. Deno is not installed on
the development machine, so this is the strongest check available here: every
function must have an authentication path, admin functions must demand the
admin check, the service-role client must never be reachable without one, and
every created table must have row-level security enabled. It does not replace a
staging test with two real accounts.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
FUNCTIONS = ROOT / "supabase" / "functions"
MIGRATIONS = ROOT / "supabase" / "migrations"

# The customer-facing entry point is the secret-guarded mail relay; it cannot
# use a user token because a cron job calls it.
SECRET_ONLY_FUNCTIONS = {"support-mail"}


def _sources() -> dict[str, str]:
    found: dict[str, str] = {}
    for index in FUNCTION_DIRS:
        path = index / "index.ts"
        if path.is_file():
            found[index.name] = path.read_text(encoding="utf-8", errors="replace")
    return found


FUNCTION_DIRS = sorted(
    (path for path in FUNCTIONS.iterdir() if path.is_dir() and path.name != "_shared"),
    key=lambda path: path.name,
)


class EdgeAuthorizationTests(unittest.TestCase):
    def test_every_function_has_an_authentication_path(self) -> None:
        for name, text in _sources().items():
            if name in SECRET_ONLY_FUNCTIONS:
                self.assertIn("SUPPORT_MAIL_SECRET", text, name)
                continue
            self.assertTrue(
                any(
                    marker in text
                    for marker in ("requireUser(", "requireAdmin(", "describeCaller(")
                ),
                f"{name} has no requireUser/requireAdmin/describeCaller call",
            )

    def test_admin_functions_demand_the_admin_check(self) -> None:
        admin = {n: t for n, t in _sources().items() if n.startswith("admin-")}
        self.assertTrue(admin, "no admin functions found")
        for name, text in admin.items():
            self.assertIn("requireAdmin(", text, name)

    def test_service_role_is_never_used_without_an_authentication_check(self) -> None:
        for name, text in _sources().items():
            if "serviceClient(" not in text and "serviceClient)" not in text:
                continue
            self.assertTrue(
                any(
                    marker in text
                    for marker in (
                        "requireUser(",
                        "requireAdmin(",
                        "describeCaller(",
                        "SUPPORT_MAIL_SECRET",
                    )
                ),
                f"{name} uses the service-role client with no authentication path",
            )

    def test_the_admin_check_requires_a_verified_second_factor_and_a_grant(self) -> None:
        helper = (FUNCTIONS / "_shared" / "auth.ts").read_text(encoding="utf-8")
        self.assertIn("email_confirmed_at", helper)
        self.assertIn('aal !== "aal2"', helper)
        self.assertIn("admin_account_grants", helper)

    def test_an_operator_without_a_live_second_factor_is_only_a_customer(self) -> None:
        helper = (FUNCTIONS / "_shared" / "auth.ts").read_text(encoding="utf-8")
        self.assertIn("let admin = false", helper)
        self.assertIn("admin = false", helper)

    def test_the_desk_scope_is_refused_to_a_non_operator(self) -> None:
        text = (FUNCTIONS / "support-ticket" / "index.ts").read_text(encoding="utf-8")
        self.assertIn('requestedScope === "desk" && !caller.admin', text)

    def test_no_function_prints_the_authorization_header(self) -> None:
        for name, text in _sources().items():
            for line in text.splitlines():
                if "console.log" in line or "console.error" in line:
                    self.assertNotIn("Authorization", line, name)

    def test_the_mail_secret_is_compared_in_constant_time(self) -> None:
        text = (FUNCTIONS / "support-mail" / "index.ts").read_text(encoding="utf-8")
        self.assertIn("constantTimeEquals", text)


class DatabaseAuthorizationTests(unittest.TestCase):
    def _sql(self) -> str:
        return "\n".join(
            path.read_text(encoding="utf-8", errors="replace")
            for path in sorted(MIGRATIONS.glob("*.sql"))
        )

    def test_every_public_table_enables_row_level_security(self) -> None:
        sql = self._sql()
        tables = set(
            re.findall(
                r"create table(?: if not exists)?\s+public\.(\w+)", sql, re.I
            )
        )
        enabled = set(
            re.findall(
                r"alter table\s+public\.(\w+)\s+enable row level security", sql, re.I
            )
        )
        self.assertTrue(tables, "no tables parsed")
        self.assertEqual(
            sorted(tables - enabled), [],
            "tables without row-level security",
        )

    def test_policies_scope_rows_to_the_authenticated_user_or_org(self) -> None:
        sql = self._sql()
        self.assertIn("auth.uid()", sql)
        policies = re.findall(r"create policy[^;]+", sql, re.I)
        self.assertTrue(policies, "no row-level policies found")
        self.assertTrue(
            any("auth.uid()" in policy for policy in policies),
            "no policy refers to auth.uid()",
        )


if __name__ == "__main__":
    unittest.main()
