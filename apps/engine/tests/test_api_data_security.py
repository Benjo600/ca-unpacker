"""Customer-data boundaries in the local store: injection, IDOR and paths.

The desktop library is single-user by design, so these tests cover what can be
proven locally: identifiers are parameterised rather than interpolated, a
nonexistent id returns nothing instead of another customer's data, and a
hostile client name cannot move an export outside the library.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

INJECTIONS = (
    "Robert'); DROP TABLE clients;--",
    "' OR 1=1 --",
    "\\'; DELETE FROM periods; --",
    "1; SELECT * FROM profiles;",
    "x UNION SELECT password FROM admin_users",
)


class LocalDataBoundaryTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["LOCALAPPDATA"] = self._tmp.name
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._tmp.cleanup()

    def _tables(self) -> set[str]:
        from apps.engine.db import get_engine

        with get_engine().connect() as connection:
            rows = connection.exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        return {row[0] for row in rows}

    def test_sql_metacharacters_in_a_client_name_are_data_not_sql(self) -> None:
        from apps.engine.clients import create_client, get_client, list_clients

        before = self._tables()
        for text in INJECTIONS:
            created = create_client(text[:80])
            self.assertEqual(get_client(created["id"])["name"], text[:80])
        self.assertEqual(self._tables(), before)
        self.assertEqual(len(list_clients()), len(INJECTIONS))

    def test_sql_metacharacters_in_a_period_label_are_refused_not_stored(self) -> None:
        from apps.engine.clients import create_client
        from apps.engine.periods import create_period, list_periods

        client = create_client("Acme")
        before = self._tables()
        for text in INJECTIONS:
            with self.assertRaises(ValueError):
                create_period(client["id"], text)
        self.assertEqual(list_periods(client["id"]), [])
        self.assertEqual(self._tables(), before)

    def test_an_unknown_period_id_returns_nothing(self) -> None:
        from apps.engine.clients import create_client
        from apps.engine.dump import list_period_files
        from apps.engine.periods import create_period, get_period

        client = create_client("Acme")
        period = create_period(client["id"], "Jul 2026")
        self.assertIsNone(get_period(999_999))
        self.assertEqual(list_period_files(999_999), [])
        self.assertIsNotNone(get_period(period["id"]))

    def test_a_non_numeric_id_does_not_reach_the_database(self) -> None:
        from apps.engine.periods import get_period

        for value in ("1 OR 1=1", "abc", None):
            with self.subTest(value=value):
                try:
                    result = get_period(value)  # type: ignore[arg-type]
                except (TypeError, ValueError):
                    continue
                self.assertIsNone(result)

    def test_two_clients_never_share_a_period_listing(self) -> None:
        from apps.engine.clients import create_client
        from apps.engine.periods import create_period, list_periods

        one = create_client("Client One")
        two = create_client("Client Two")
        create_period(one["id"], "Jul 2026")
        create_period(two["id"], "Jul 2026")
        create_period(two["id"], "Aug 2026")
        self.assertEqual([p["label"] for p in list_periods(one["id"])], ["Jul 2026"])
        self.assertEqual(len(list_periods(two["id"])), 2)
        one_ids = {p["id"] for p in list_periods(one["id"])}
        two_ids = {p["id"] for p in list_periods(two["id"])}
        self.assertEqual(one_ids & two_ids, set())

    def test_a_hostile_client_name_cannot_escape_the_library_folder(self) -> None:
        from apps.engine.clients import create_client
        from apps.engine.settings import period_output_dir
        from apps.engine.periods import create_period

        client = create_client("../../outside")
        period = create_period(client["id"], "Jul 2026")
        folder = period_output_dir(client["name"], period["label"]).resolve()
        library = Path(os.environ["LOCALAPPDATA"]).resolve()
        self.assertTrue(
            str(folder).lower().startswith(str(library).lower()),
            f"export folder escaped the library: {folder}",
        )

    def test_a_permissive_schema_has_not_been_weakened(self) -> None:
        tables = self._tables()
        for required in ("clients", "periods", "files", "extracted_rows"):
            self.assertIn(required, tables)


if __name__ == "__main__":
    unittest.main()
