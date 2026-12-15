from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import patch

from sqlalchemy import inspect


LEGACY_SCHEMA = """
CREATE TABLE firms (
    id INTEGER PRIMARY KEY,
    name VARCHAR(200) NOT NULL,
    library_path VARCHAR(500) NOT NULL,
    created_at DATETIME NOT NULL
);
CREATE TABLE clients (
    id INTEGER PRIMARY KEY,
    firm_id INTEGER NOT NULL REFERENCES firms(id),
    name VARCHAR(200) NOT NULL,
    gstin VARCHAR(15),
    created_at DATETIME NOT NULL
);
CREATE TABLE periods (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    label VARCHAR(80) NOT NULL,
    created_at DATETIME NOT NULL
);
CREATE TABLE jobs (
    id INTEGER PRIMARY KEY,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    period_id INTEGER NOT NULL REFERENCES periods(id),
    status VARCHAR(20) NOT NULL,
    error_message VARCHAR(500),
    created_at DATETIME NOT NULL,
    finished_at DATETIME
);
CREATE TABLE files (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    period_id INTEGER NOT NULL REFERENCES periods(id),
    original_name VARCHAR(260) NOT NULL,
    mime VARCHAR(120),
    size INTEGER NOT NULL,
    storage_key VARCHAR(500) NOT NULL,
    detected_kind VARCHAR(20) NOT NULL,
    override_kind VARCHAR(20),
    confidence FLOAT NOT NULL,
    classify_reason VARCHAR(300) NOT NULL,
    created_at DATETIME NOT NULL
);
CREATE TABLE extracted_rows (
    id INTEGER PRIMARY KEY,
    file_id INTEGER NOT NULL REFERENCES files(id),
    period_id INTEGER NOT NULL REFERENCES periods(id),
    kind VARCHAR(20) NOT NULL,
    payload_json VARCHAR NOT NULL,
    source_page INTEGER NOT NULL,
    source_bbox VARCHAR(80),
    validation_flags VARCHAR NOT NULL,
    created_at DATETIME NOT NULL
);
CREATE TABLE data_packs (
    id INTEGER PRIMARY KEY,
    period_id INTEGER NOT NULL REFERENCES periods(id),
    job_id INTEGER REFERENCES jobs(id),
    bank_xlsx_key VARCHAR(500),
    balance_status VARCHAR(20),
    row_count INTEGER NOT NULL,
    created_at DATETIME NOT NULL
);
"""


def create_legacy_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.executescript(LEGACY_SCHEMA)
        connection.execute(
            "INSERT INTO firms VALUES (1, 'Patel & Co', 'D:/CA', '2026-08-01')"
        )
        connection.execute(
            "INSERT INTO clients VALUES (1, 1, 'Acme', NULL, '2026-08-01')"
        )
        connection.execute(
            "INSERT INTO periods VALUES (1, 1, 'Jul 2026', '2026-08-01')"
        )
        connection.execute(
            "INSERT INTO jobs VALUES (1, 1, 1, 'done', NULL, '2026-08-01', NULL)"
        )
        connection.execute(
            """INSERT INTO files VALUES (
                1, 1, 1, 'statement.pdf', 'application/pdf', 123,
                '1/statement.pdf', 'bank', NULL, 0.9, 'matched', '2026-08-01'
            )"""
        )
        connection.execute(
            "INSERT INTO data_packs VALUES "
            "(1, 1, 1, 'packs/bank.xlsx', 'balanced', 12, '2026-08-01')"
        )
        connection.commit()


def create_v2_database(path: Path) -> None:
    """Build a legacy database already at schema v2 (pre-currency)."""
    create_legacy_database(path)
    statements = (
        "ALTER TABLE files ADD COLUMN parse_outcome VARCHAR(20) "
        "NOT NULL DEFAULT 'unclassified'",
        "ALTER TABLE files ADD COLUMN parse_reason_code VARCHAR(80)",
        "ALTER TABLE files ADD COLUMN parse_reason_message VARCHAR(500)",
        "ALTER TABLE files ADD COLUMN parse_row_count INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE files ADD COLUMN parse_warnings_json VARCHAR NOT NULL DEFAULT '[]'",
        "ALTER TABLE files ADD COLUMN parser_id VARCHAR(80)",
        "ALTER TABLE files ADD COLUMN parser_version VARCHAR(40)",
        "ALTER TABLE files ADD COLUMN processed_at DATETIME",
        "ALTER TABLE jobs ADD COLUMN intake_discovered_count INTEGER NOT NULL DEFAULT 0",
        "ALTER TABLE jobs ADD COLUMN intake_accepted_count INTEGER NOT NULL DEFAULT 0",
    )
    with closing(sqlite3.connect(path)) as connection:
        for statement in statements:
            connection.execute(statement)
        connection.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
        connection.execute("INSERT INTO schema_version (version) VALUES (2)")
        connection.commit()


def initialize_concurrently(path: Path, worker_count: int = 8) -> list[Exception | None]:
    from sqlalchemy import create_engine

    from apps.engine.db import Base
    from apps.engine.migrations import ensure_schema

    path.parent.mkdir(parents=True, exist_ok=True)
    barrier = Barrier(worker_count)

    def initialize() -> Exception | None:
        engine = create_engine(
            f"sqlite:///{path}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        try:
            barrier.wait()
            ensure_schema(engine, Base.metadata)
        except Exception as exc:
            return exc
        finally:
            engine.dispose()
        return None

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        return list(executor.map(lambda _: initialize(), range(worker_count)))


def column_defaults(path: Path, table: str) -> dict[str, str | None]:
    with closing(sqlite3.connect(path)) as connection:
        return {
            row[1]: row[4]
            for row in connection.execute(f"PRAGMA table_info({table})")
        }


class MigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.local_app_data = Path(self._tmp.name)
        self.db_path = self.local_app_data / "CAUnpacker" / "app.db"
        self._env = patch.dict(os.environ, {"LOCALAPPDATA": self._tmp.name})
        self._env.start()
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._env.stop()
        self._tmp.cleanup()

    def test_fresh_database_is_created_at_latest_version_without_backup(self) -> None:
        from apps.engine.db import get_engine
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        engine = get_engine()
        table_names = set(inspect(engine).get_table_names())
        self.assertIn("files", table_names)
        self.assertIn("jobs", table_names)
        self.assertIn("schema_version", table_names)
        with closing(sqlite3.connect(self.db_path)) as connection:
            version = connection.execute("SELECT version FROM schema_version").fetchone()[0]
        self.assertEqual(version, LATEST_SCHEMA_VERSION)
        self.assertEqual(list(self.db_path.parent.glob("*.backup*")), [])

    def test_v11_jobs_keep_the_sample_and_an_unknown_duplicate_total(self) -> None:
        from apps.engine.db import get_engine, reset_engine
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        get_engine()
        reset_engine()
        sample = json.dumps([{"name": f"sample-{i}.pdf"} for i in range(50)])
        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("ALTER TABLE jobs DROP COLUMN intake_duplicate_count")
            connection.execute("UPDATE schema_version SET version = 11")
            connection.execute(
                "INSERT INTO jobs (id, client_id, period_id, status, created_at, "
                "intake_duplicate_names_json) VALUES (42, 1, 1, 'done', '2026-01-01', ?)",
                (sample,),
            )
            connection.commit()

        get_engine()
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(connection.execute(
                "SELECT intake_duplicate_names_json, intake_duplicate_count FROM jobs WHERE id = 42"
            ).fetchone(), (sample, None))
            self.assertEqual(
                connection.execute("SELECT version FROM schema_version").fetchone(),
                (LATEST_SCHEMA_VERSION,),
            )
        self.assertTrue(
            self.db_path.with_name(f"app.db.v11-to-v{LATEST_SCHEMA_VERSION}.backup").is_file()
        )

    def test_current_unversioned_schema_is_upgraded_without_losing_data(self) -> None:
        from apps.engine.db import get_engine
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        create_legacy_database(self.db_path)
        pack_path = self.db_path.parent / "packs" / "bank.xlsx"
        pack_path.parent.mkdir()
        pack_path.write_bytes(b"existing output pack")
        engine = get_engine()

        file_columns = {column["name"] for column in inspect(engine).get_columns("files")}
        job_columns = {column["name"] for column in inspect(engine).get_columns("jobs")}
        client_columns = {column["name"] for column in inspect(engine).get_columns("clients")}
        self.assertTrue(
            {
                "profession_key",
                "profession_label",
                "entity_type",
                "gst_registered",
                "profile_json",
            }.issubset(client_columns)
        )
        self.assertTrue(
            {
                "parse_outcome",
                "parse_reason_code",
                "parse_reason_message",
                "parse_row_count",
                "parse_warnings_json",
                "parser_id",
                "parser_version",
                "processed_at",
                "currency_code",
                "currency_source",
                "currency_confidence",
                "currency_candidates_json",
                "currency_status",
                "currency_override",
            }.issubset(file_columns)
        )
        self.assertTrue(
            {"intake_discovered_count", "intake_accepted_count"}.issubset(job_columns)
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            file_row = connection.execute(
                "SELECT original_name, storage_key, parse_outcome, parse_row_count "
                "FROM files WHERE id = 1"
            ).fetchone()
            job_row = connection.execute(
                "SELECT status, intake_discovered_count, intake_accepted_count "
                "FROM jobs WHERE id = 1"
            ).fetchone()
            version = connection.execute("SELECT version FROM schema_version").fetchone()[0]
            pack_row = connection.execute(
                "SELECT bank_xlsx_key, row_count FROM data_packs WHERE id = 1"
            ).fetchone()
            client_row = connection.execute(
                "SELECT name, profession_key, entity_type, gst_registered, profile_json "
                "FROM clients WHERE id = 1"
            ).fetchone()
        self.assertEqual(file_row, ("statement.pdf", "1/statement.pdf", "unclassified", 0))
        self.assertEqual(job_row, ("done", 0, 0))
        self.assertEqual(pack_row, ("packs/bank.xlsx", 12))
        self.assertEqual(client_row, ("Acme", None, None, None, "{}"))
        self.assertEqual(pack_path.read_bytes(), b"existing output pack")
        self.assertEqual(version, LATEST_SCHEMA_VERSION)

    def test_upgrade_creates_a_non_overwriting_copy_of_the_pre_upgrade_database(self) -> None:
        from apps.engine.db import get_engine, reset_engine
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        create_legacy_database(self.db_path)
        occupied = self.db_path.with_name(f"app.db.v1-to-v{LATEST_SCHEMA_VERSION}.backup")
        occupied.write_bytes(b"older backup")

        get_engine()
        reset_engine()

        backups = sorted(
            self.db_path.parent.glob(f"app.db.v1-to-v{LATEST_SCHEMA_VERSION}*.backup")
        )
        self.assertEqual(len(backups), 2)
        self.assertEqual(occupied.read_bytes(), b"older backup")
        new_backup = next(path for path in backups if path != occupied)
        with closing(sqlite3.connect(new_backup)) as connection:
            self.assertEqual(
                connection.execute("SELECT original_name FROM files").fetchone()[0],
                "statement.pdf",
            )
            self.assertNotIn(
                "parse_outcome",
                {row[1] for row in connection.execute("PRAGMA table_info(files)")},
            )
            self.assertNotIn(
                "schema_version",
                {row[0] for row in connection.execute("SELECT name FROM sqlite_master")},
            )
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(
                connection.execute("SELECT version FROM schema_version").fetchone()[0],
                LATEST_SCHEMA_VERSION,
            )

    def test_reopening_latest_database_is_idempotent_and_does_not_back_up_again(self) -> None:
        from apps.engine.db import get_engine, reset_engine
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        create_legacy_database(self.db_path)
        get_engine()
        reset_engine()
        backups_after_upgrade = list(self.db_path.parent.glob("*.backup"))

        get_engine()
        reset_engine()

        self.assertEqual(list(self.db_path.parent.glob("*.backup")), backups_after_upgrade)
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM files").fetchone()[0], 1)
            self.assertEqual(
                connection.execute("SELECT version FROM schema_version").fetchone()[0],
                LATEST_SCHEMA_VERSION,
            )

    def test_failed_migration_rolls_back_schema_and_does_not_record_a_version(self) -> None:
        from sqlalchemy import create_engine

        from apps.engine.db import Base
        from apps.engine.migrations import MIGRATION_STEPS, ensure_schema

        create_legacy_database(self.db_path)
        engine = create_engine(f"sqlite:///{self.db_path}")

        def failing_migration(connection) -> None:
            connection.exec_driver_sql("ALTER TABLE files ADD COLUMN partial_change TEXT")
            raise RuntimeError("simulated failure")

        with self.assertRaisesRegex(RuntimeError, "simulated failure"):
            ensure_schema(
                engine,
                Base.metadata,
                migration_steps={**MIGRATION_STEPS, 2: failing_migration},
            )

        engine.dispose()
        with closing(sqlite3.connect(self.db_path)) as connection:
            file_columns = {row[1] for row in connection.execute("PRAGMA table_info(files)")}
            table_names = {row[0] for row in connection.execute("SELECT name FROM sqlite_master")}
            self.assertNotIn("partial_change", file_columns)
            self.assertNotIn("schema_version", table_names)
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM files").fetchone()[0], 1)

    def test_v2_database_upgrades_to_v3_with_currency_columns_and_backup(self) -> None:
        from apps.engine.db import get_engine, reset_engine
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        create_v2_database(self.db_path)

        get_engine()
        reset_engine()

        self.assertTrue(
            self.db_path.with_name(f"app.db.v2-to-v{LATEST_SCHEMA_VERSION}.backup").is_file()
        )
        with closing(sqlite3.connect(self.db_path)) as connection:
            version = connection.execute("SELECT version FROM schema_version").fetchone()[0]
            columns = {
                row[1]: row for row in connection.execute("PRAGMA table_info(files)")
            }
            row = connection.execute(
                "SELECT original_name, parse_outcome, currency_code, "
                "currency_status, currency_candidates_json FROM files WHERE id = 1"
            ).fetchone()
        self.assertEqual(version, LATEST_SCHEMA_VERSION)
        self.assertTrue(
            {
                "currency_code",
                "currency_source",
                "currency_confidence",
                "currency_candidates_json",
                "currency_status",
                "currency_override",
            }.issubset(columns)
        )
        self.assertEqual(row, ("statement.pdf", "unclassified", None, None, "[]"))

    def test_concurrent_fresh_initializers_converge_on_latest_schema(self) -> None:
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        errors = initialize_concurrently(self.db_path)

        self.assertEqual(errors, [None] * 8)
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(
                connection.execute("SELECT version FROM schema_version").fetchone()[0],
                LATEST_SCHEMA_VERSION,
            )
            file_columns = [
                row[1] for row in connection.execute("PRAGMA table_info(files)")
            ]
            self.assertEqual(file_columns.count("parse_outcome"), 1)
            self.assertEqual(file_columns.count("currency_code"), 1)
        self.assertEqual(list(self.db_path.parent.glob("*.backup")), [])

    def test_concurrent_v1_initializers_create_one_backup_and_converge_on_latest(self) -> None:
        from apps.engine.migrations import LATEST_SCHEMA_VERSION

        create_legacy_database(self.db_path)

        errors = initialize_concurrently(self.db_path)

        self.assertEqual(errors, [None] * 8)
        backups = list(
            self.db_path.parent.glob(f"app.db.v1-to-v{LATEST_SCHEMA_VERSION}*.backup")
        )
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(self.db_path)) as connection:
            self.assertEqual(
                connection.execute("SELECT version FROM schema_version").fetchone()[0],
                LATEST_SCHEMA_VERSION,
            )
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM files").fetchone()[0], 1)
        with closing(sqlite3.connect(backups[0])) as connection:
            self.assertNotIn(
                "schema_version",
                {row[0] for row in connection.execute("SELECT name FROM sqlite_master")},
            )
            self.assertEqual(connection.execute("SELECT COUNT(*) FROM files").fetchone()[0], 1)

    def test_fresh_and_upgraded_schemas_have_matching_task3_server_defaults(self) -> None:
        from sqlalchemy import create_engine

        from apps.engine.db import Base
        from apps.engine.migrations import ensure_schema

        fresh_path = self.db_path
        fresh_path.parent.mkdir(parents=True)
        fresh_engine = create_engine(f"sqlite:///{fresh_path}")
        ensure_schema(fresh_engine, Base.metadata)
        fresh_engine.dispose()

        upgraded_path = self.local_app_data / "upgraded" / "app.db"
        create_legacy_database(upgraded_path)
        upgraded_engine = create_engine(f"sqlite:///{upgraded_path}")
        ensure_schema(upgraded_engine, Base.metadata)
        upgraded_engine.dispose()

        expected_file_defaults = {
            "parse_outcome": "'unclassified'",
            "parse_row_count": "0",
            "parse_warnings_json": "'[]'",
            "currency_candidates_json": "'[]'",
        }
        expected_job_defaults = {
            "intake_discovered_count": "0",
            "intake_accepted_count": "0",
        }
        fresh_file_defaults = column_defaults(fresh_path, "files")
        upgraded_file_defaults = column_defaults(upgraded_path, "files")
        fresh_job_defaults = column_defaults(fresh_path, "jobs")
        upgraded_job_defaults = column_defaults(upgraded_path, "jobs")

        self.assertEqual(
            {name: fresh_file_defaults[name] for name in expected_file_defaults},
            expected_file_defaults,
        )
        self.assertEqual(
            {name: upgraded_file_defaults[name] for name in expected_file_defaults},
            expected_file_defaults,
        )
        self.assertEqual(
            {name: fresh_job_defaults[name] for name in expected_job_defaults},
            expected_job_defaults,
        )
        self.assertEqual(
            {name: upgraded_job_defaults[name] for name in expected_job_defaults},
            expected_job_defaults,
        )


class NewerLibraryTests(unittest.TestCase):
    """A library from a newer build must open instead of killing startup."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(dir=Path.cwd())
        self.local_app_data = Path(self._tmp.name)
        self.db_path = self.local_app_data / "CAUnpacker" / "app.db"
        self._env = patch.dict(os.environ, {"LOCALAPPDATA": self._tmp.name})
        self._env.start()
        from apps.engine.db import reset_engine

        reset_engine()

    def tearDown(self) -> None:
        from apps.engine.db import reset_engine

        reset_engine()
        self._env.stop()
        self._tmp.cleanup()

    def test_database_from_a_newer_build_opens_without_migrating(self) -> None:
        from sqlalchemy import create_engine

        from apps.engine.db import Base
        from apps.engine.migrations import ensure_schema

        self.db_path.parent.mkdir(parents=True)
        engine = create_engine(f"sqlite:///{self.db_path}")
        ensure_schema(engine, Base.metadata)
        engine.dispose()

        with closing(sqlite3.connect(self.db_path)) as connection:
            connection.execute("UPDATE schema_version SET version = 99")
            connection.commit()

        reopened = create_engine(f"sqlite:///{self.db_path}")
        ensure_schema(reopened, Base.metadata)  # must not raise
        reopened.dispose()

        with closing(sqlite3.connect(self.db_path)) as connection:
            version = connection.execute("SELECT version FROM schema_version").fetchone()[0]
        self.assertEqual(version, 99, "a newer version must not be stamped backwards")

    def test_missing_column_is_added_and_data_is_kept(self) -> None:
        from sqlalchemy import create_engine

        from apps.engine.db import Base
        from apps.engine.migrations import ensure_schema

        self.db_path.parent.mkdir(parents=True)
        with closing(sqlite3.connect(self.db_path)) as connection:
            # Mimics the real broken library: version says 4, but the clients
            # table never got the v3 profile columns.
            connection.executescript(
                """
                CREATE TABLE clients (
                    id INTEGER PRIMARY KEY,
                    firm_id INTEGER NOT NULL,
                    name VARCHAR(200) NOT NULL,
                    gstin VARCHAR(15),
                    created_at DATETIME NOT NULL
                );
                CREATE TABLE schema_version (version INTEGER NOT NULL);
                INSERT INTO schema_version VALUES (4);
                INSERT INTO clients VALUES (1, 1, 'Acme Traders', NULL, '2026-08-01');
                """
            )
            connection.commit()

        engine = create_engine(f"sqlite:///{self.db_path}")
        ensure_schema(engine, Base.metadata)
        engine.dispose()

        with closing(sqlite3.connect(self.db_path)) as connection:
            columns = {
                row[1]: row for row in connection.execute("PRAGMA table_info(clients)")
            }
            names = {row[1] for row in connection.execute("PRAGMA table_info(clients)")}
            profile_default = connection.execute(
                "SELECT profile_json FROM clients WHERE id = 1"
            ).fetchone()[0]
            client_name = connection.execute(
                "SELECT name FROM clients WHERE id = 1"
            ).fetchone()[0]

        self.assertIn("profession_key", names)
        self.assertIn("profile_json", names)
        self.assertEqual(profile_default, "{}", "a repaired JSON column needs a default")
        self.assertEqual(client_name, "Acme Traders")
        self.assertTrue(columns["profession_key"], "column metadata must be readable")

    def test_repair_is_idempotent(self) -> None:
        from sqlalchemy import create_engine

        from apps.engine.db import Base
        from apps.engine.migrations import ensure_schema

        self.db_path.parent.mkdir(parents=True)
        engine = create_engine(f"sqlite:///{self.db_path}")
        ensure_schema(engine, Base.metadata)
        ensure_schema(engine, Base.metadata)  # second pass must be a no-op
        engine.dispose()

        with closing(sqlite3.connect(self.db_path)) as connection:
            versions = connection.execute("SELECT version FROM schema_version").fetchall()
        self.assertEqual(len(versions), 1)


if __name__ == "__main__":
    unittest.main()
