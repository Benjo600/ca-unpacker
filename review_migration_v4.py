"""Independent REVIEW script (report-only) for library migration v4.

Verifies migration v4 against a COPY of a realistic v3 library built in a
TEMP directory (tempfile.mkdtemp). It NEVER touches the real
%LOCALAPPDATA%\\CAUnpacker library: LOCALAPPDATA is redirected INSIDE this
process to the temp dir BEFORE apps.engine modules are imported.

What it verifies
  1. A realistic v3 library (schema_version=3, full v1+v2+v3 columns) is
     migrated by apps.engine.db.get_engine() (ensure_schema).
  2. A non-overwriting backup app.db.v3-to-v4.backup exists and holds the
     pre-migration data (version 3, no v4 columns).
  3. The migrated DB is at version 4 with the three new columns
     (files.content_sha256, extracted_rows.extraction_confidence,
     extracted_rows.extraction_method); all v3 data is preserved; new
     columns are NULL on old rows.
  4. Reopening (reset_engine + get_engine) is idempotent: no new backup,
     version still 4, data intact.
  5. ORM visibility: get_session() can read (and write) the new columns.
  6. Interrupted migration: a custom step that ALTERs then raises leaves
     version=3, no partial column, data intact (rollback).
  7. Recovery: a subsequent real ensure_schema completes the migration.
  8. BONUS probe: repair_missing_columns default values for *_json columns
     (latent defect probe on the repair path; does not affect normal v3->v4).

Run:  & '.\\.venv\\Scripts\\python.exe' -X utf8 review_migration_v4.py
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import traceback
from contextlib import closing
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

RESULTS: list[tuple[str, bool, str]] = []
FINDINGS: list[tuple[str, str]] = []  # (severity, description)
TEMP_DIRS: list[str] = []

RECON_TABLES = frozenset(
    {
        "recon_rule_sets",
        "recon_runs",
        "recon_matches",
        "recon_record_links",
        "recon_exceptions",
        "recon_audit_events",
    }
)


def check(name: str, ok: bool, detail: str = "") -> bool:
    ok = bool(ok)
    RESULTS.append((name, ok, detail))
    marker = "PASS" if ok else "FAIL"
    line = f"  [{marker}] {name}"
    if detail:
        line += f"\n         detail: {detail}"
    print(line)
    return ok


def finding(severity: str, text: str) -> None:
    FINDINGS.append((severity, text))
    print(f"  >>> FINDING [{severity}] {text}")


# --------------------------------------------------------------------------
# v3-era schema (cumulative v1 + v2 + v3 columns, exactly as migrations.py
# adds them). extracted_rows deliberately has NO v4 columns.
# --------------------------------------------------------------------------
V3_SCHEMA = """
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
    profession_key VARCHAR(60),
    profession_label VARCHAR(120),
    entity_type VARCHAR(40),
    gst_registered INTEGER,
    profile_json VARCHAR NOT NULL DEFAULT '{}',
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
    intake_discovered_count INTEGER NOT NULL DEFAULT 0,
    intake_accepted_count INTEGER NOT NULL DEFAULT 0,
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
    parse_outcome VARCHAR(20) NOT NULL DEFAULT 'unclassified',
    parse_reason_code VARCHAR(80),
    parse_reason_message VARCHAR(500),
    parse_row_count INTEGER NOT NULL DEFAULT 0,
    parse_warnings_json VARCHAR NOT NULL DEFAULT '[]',
    parser_id VARCHAR(80),
    parser_version VARCHAR(40),
    processed_at DATETIME,
    currency_code VARCHAR(3),
    currency_source VARCHAR(40),
    currency_confidence FLOAT,
    currency_candidates_json VARCHAR NOT NULL DEFAULT '[]',
    currency_status VARCHAR(20),
    currency_override VARCHAR(3),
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

FILES_V3_COLS = [
    "id", "job_id", "period_id", "original_name", "mime", "size", "storage_key",
    "detected_kind", "override_kind", "confidence", "classify_reason",
    "parse_outcome", "parse_reason_code", "parse_reason_message",
    "parse_row_count", "parse_warnings_json", "parser_id", "parser_version",
    "processed_at", "currency_code", "currency_source", "currency_confidence",
    "currency_candidates_json", "currency_status", "currency_override",
    "created_at",
]
EXTRACTED_V3_COLS = [
    "id", "file_id", "period_id", "kind", "payload_json", "source_page",
    "source_bbox", "validation_flags", "created_at",
]

V3_TABLE_COLUMNS: dict[str, list[str]] = {
    "firms": ["id", "name", "library_path", "created_at"],
    "clients": [
        "id", "firm_id", "name", "gstin", "profession_key", "profession_label",
        "entity_type", "gst_registered", "profile_json", "created_at",
    ],
    "periods": ["id", "client_id", "label", "created_at"],
    "jobs": [
        "id", "client_id", "period_id", "status", "error_message",
        "intake_discovered_count", "intake_accepted_count", "created_at",
        "finished_at",
    ],
    "files": FILES_V3_COLS,
    "extracted_rows": EXTRACTED_V3_COLS,
    "data_packs": [
        "id", "period_id", "job_id", "bank_xlsx_key", "balance_status",
        "row_count", "created_at",
    ],
}

FILES_ROWS = [
    {
        "id": 1, "job_id": 1, "period_id": 1,
        "original_name": "hdfc_bank_jul_sep_2026.pdf",
        "mime": "application/pdf", "size": 184320,
        "storage_key": "1/hdfc_bank_jul_sep_2026.pdf",
        "detected_kind": "bank", "override_kind": None,
        "confidence": 0.94, "classify_reason": "matched bank keywords",
        "parse_outcome": "parsed", "parse_reason_code": None,
        "parse_reason_message": None, "parse_row_count": 3,
        "parse_warnings_json": '[{"code":"SPARSE_TEXT","page":2}]',
        "parser_id": "bank.pdf.hdfc", "parser_version": "2.1.0",
        "processed_at": "2026-09-02 10:15:00",
        "currency_code": "INR", "currency_source": "detected",
        "currency_confidence": 0.95,
        "currency_candidates_json":
            '[{"code":"INR","confidence":0.95},{"code":"USD","confidence":0.03}]',
        "currency_status": "detected", "currency_override": None,
        "created_at": "2026-09-01 09:00:00",
    },
    {
        "id": 2, "job_id": 1, "period_id": 1,
        "original_name": "vendor_invoice_scan.pdf",
        "mime": "application/pdf", "size": 95280,
        "storage_key": "1/vendor_invoice_scan.pdf",
        "detected_kind": "vendor", "override_kind": None,
        "confidence": 0.62, "classify_reason": "vendor keywords (weak)",
        "parse_outcome": "needs_review",
        "parse_reason_code": "LOW_OCR_CONFIDENCE",
        "parse_reason_message": "Average OCR word confidence 0.41 below threshold",
        "parse_row_count": 2,
        "parse_warnings_json":
            '[{"code":"OCR_LOW_CONFIDENCE","page":1},'
            '{"code":"TABLE_AMBIGUOUS","page":2}]',
        "parser_id": "vendor.pdf.generic", "parser_version": "1.4.2",
        "processed_at": "2026-09-02 10:16:00",
        "currency_code": None, "currency_source": None,
        "currency_confidence": None, "currency_candidates_json": "[]",
        "currency_status": "pending", "currency_override": "USD",
        "created_at": "2026-09-01 09:01:00",
    },
    {
        "id": 3, "job_id": 1, "period_id": 1,
        "original_name": "gstr2b_sep_2026.xlsx",
        "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "size": 24576,
        "storage_key": "1/gstr2b_sep_2026.xlsx",
        "detected_kind": "gstr", "override_kind": None,
        "confidence": 0.99, "classify_reason": "xlsx sheet name GSTR2B",
        "parse_outcome": "parsed", "parse_reason_code": None,
        "parse_reason_message": None, "parse_row_count": 1,
        "parse_warnings_json": "[]",
        "parser_id": "gstr.xlsx", "parser_version": "3.0.0",
        "processed_at": "2026-09-02 10:17:00",
        "currency_code": "INR", "currency_source": "override",
        "currency_confidence": 1.0, "currency_candidates_json": "[]",
        "currency_status": "override", "currency_override": "INR",
        "created_at": "2026-09-01 09:02:00",
    },
]

EXTRACTED_ROWS_DATA = [
    {"id": 1, "file_id": 1, "period_id": 1, "kind": "transaction",
     "payload_json":
         '{"date":"2026-07-03","narration":"UPI/408213/AMAZON",'
         '"amount":-2499.0,"balance":48210.55}',
     "source_page": 1, "source_bbox": "36.0,102.5,540.0,118.0",
     "validation_flags": "[]", "created_at": "2026-09-02 10:15:00"},
    {"id": 2, "file_id": 1, "period_id": 1, "kind": "transaction",
     "payload_json":
         '{"date":"2026-07-11","narration":"NEFT-AXIS0000123-SALARY",'
         '"amount":85000.0,"balance":133210.55}',
     "source_page": 1, "source_bbox": "36.0,150.25,540.0,166.75",
     "validation_flags": '["checksum_ok"]', "created_at": "2026-09-02 10:15:00"},
    {"id": 3, "file_id": 2, "period_id": 1, "kind": "invoice_line",
     "payload_json":
         '{"description":"Mechanical keyboard","qty":2,"rate":6780.0,'
         '"gst_rate":18}',
     "source_page": 1, "source_bbox": "52.0,210.0,500.0,240.0",
     "validation_flags": '["ocr_low_confidence"]',
     "created_at": "2026-09-02 10:16:00"},
    {"id": 4, "file_id": 2, "period_id": 1, "kind": "invoice_line",
     "payload_json":
         '{"description":"Monitor 27in","qty":1,"rate":15499.0,"gst_rate":18}',
     "source_page": 2, "source_bbox": "52.0,88.0,500.0,118.5",
     "validation_flags": "[]", "created_at": "2026-09-02 10:16:00"},
    {"id": 5, "file_id": 3, "period_id": 1, "kind": "gstr2b_b2b",
     "payload_json":
         '{"gstin":"27AACCA1234A1Z5","invoice_no":"INV-2026-071",'
         '"taxable":124000.0,"igst":22320.0}',
     "source_page": 1, "source_bbox": None, "validation_flags": '["matched"]',
     "created_at": "2026-09-02 10:17:00"},
]

CLIENTS_ROWS = [
    {"id": 1, "firm_id": 1, "name": "Acme Traders Pvt Ltd",
     "gstin": "27AACCA1234A1Z5", "profession_key": "accounting",
     "profession_label": "Accounting & Bookkeeping", "entity_type": "pvt_ltd",
     "gst_registered": 1,
     "profile_json": '{"login_email":"acme@example.com","output_root":"D:/CA-Out"}',
     "created_at": "2026-08-01 08:05:00"},
    {"id": 2, "firm_id": 1, "name": "Sunrise Industries LLP",
     "gstin": "27AAFCS9876B1Z2", "profession_key": None,
     "profession_label": None, "entity_type": "llp", "gst_registered": 0,
     "profile_json": "{}", "created_at": "2026-08-01 08:06:00"},
]


def insert_rows(connection: sqlite3.Connection, table: str, rows: list[dict]) -> None:
    for row in rows:
        cols = ", ".join(row)
        placeholders = ", ".join("?" for _ in row)
        connection.execute(
            f"INSERT INTO {table} ({cols}) VALUES ({placeholders})",
            tuple(row.values()),
        )


def build_v3_library(db_path: Path) -> None:
    """Build a realistic v3 library (schema_version=3, no v4 columns)."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as connection:
        connection.executescript(V3_SCHEMA)
        insert_rows(connection, "firms", [{
            "id": 1, "name": "Patel & Co",
            "library_path": "D:/CA-Test-Library",
            "created_at": "2026-08-01 08:00:00",
        }])
        insert_rows(connection, "clients", CLIENTS_ROWS)
        insert_rows(connection, "periods", [{
            "id": 1, "client_id": 1, "label": "Jul-Sep 2026",
            "created_at": "2026-08-01 08:10:00",
        }])
        insert_rows(connection, "jobs", [{
            "id": 1, "client_id": 1, "period_id": 1, "status": "done",
            "error_message": None, "intake_discovered_count": 3,
            "intake_accepted_count": 3,
            "created_at": "2026-09-01 09:00:00",
            "finished_at": "2026-09-02 10:20:00",
        }])
        insert_rows(connection, "files", FILES_ROWS)
        insert_rows(connection, "extracted_rows", EXTRACTED_ROWS_DATA)
        insert_rows(connection, "data_packs", [{
            "id": 1, "period_id": 1, "job_id": 1,
            "bank_xlsx_key": "packs/jul-sep-2026.xlsx",
            "balance_status": "balanced", "row_count": 3,
            "created_at": "2026-09-02 10:20:00",
        }])
        connection.execute("CREATE TABLE schema_version (version INTEGER NOT NULL)")
        connection.execute("INSERT INTO schema_version (version) VALUES (3)")
        connection.commit()


# --------------------------------------------------------------------------
# snapshot helpers (explicit v3 columns so comparisons are name-stable)
# --------------------------------------------------------------------------
def snapshot_from_connection(connection: sqlite3.Connection) -> dict:
    data: dict = {"counts": {}, "tables": {}}
    for table, cols in V3_TABLE_COLUMNS.items():
        data["counts"][table] = connection.execute(
            f"SELECT COUNT(*) FROM {table}"
        ).fetchone()[0]
        rows = connection.execute(
            f"SELECT {', '.join(cols)} FROM {table} ORDER BY id"
        ).fetchall()
        data["tables"][table] = [list(row) for row in rows]
    return data


def snapshot(db_path: Path) -> dict:
    with closing(sqlite3.connect(db_path)) as connection:
        return snapshot_from_connection(connection)


def first_snapshot_diff(a: dict, b: dict) -> str:
    for table in a["tables"]:
        if a["counts"][table] != b["counts"].get(table):
            return f"{table}: count {a['counts'][table]} != {b['counts'].get(table)}"
        for index, (row_a, row_b) in enumerate(
            zip(a["tables"][table], b["tables"].get(table, []))
        ):
            if row_a != row_b:
                return f"{table} row#{index}:\n  pre : {row_a}\n  post: {row_b}"
    return ""


def table_columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}


def column_info(connection: sqlite3.Connection, table: str) -> dict:
    return {
        row[1]: {"type": row[2], "notnull": row[3], "default": row[4]}
        for row in connection.execute(f"PRAGMA table_info({table})")
    }


def read_version(connection: sqlite3.Connection) -> int | None:
    tables = {row[0] for row in connection.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    if "schema_version" not in tables:
        return None
    rows = connection.execute("SELECT version FROM schema_version").fetchall()
    if len(rows) != 1:
        return -len(rows)  # signal wrong row count
    return int(rows[0][0])


def table_names(connection: sqlite3.Connection) -> set[str]:
    return {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }


def backup_names(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.glob("*.backup"))


# --------------------------------------------------------------------------
# phases
# --------------------------------------------------------------------------
def phase_code_sanity() -> None:
    print("\n--- Section M: code-under-review sanity -------------------------")
    from apps.engine import migrations as mig

    check("M1 LATEST_SCHEMA_VERSION == 4", mig.LATEST_SCHEMA_VERSION == 4,
          f"got {mig.LATEST_SCHEMA_VERSION}")
    check("M2 step 4 is _migrate_v3_to_v4",
          mig.MIGRATION_STEPS.get(4) is mig._migrate_v3_to_v4)
    statements = (
        "ALTER TABLE files ADD COLUMN content_sha256 VARCHAR(64)",
        "ALTER TABLE extracted_rows ADD COLUMN extraction_confidence FLOAT",
        "ALTER TABLE extracted_rows ADD COLUMN extraction_method VARCHAR(40)",
    )
    import inspect as pyinspect
    source = pyinspect.getsource(mig._migrate_v3_to_v4)
    ok = all(f'"{statement}"' in source for statement in statements)
    check("M3 _migrate_v3_to_v4 adds exactly the 3 documented columns", ok)


def phase_1_main_migration() -> None:
    print("\n--- Section A/B/C/D: main v3 -> v4 migration ---------------------")
    import apps.engine.db as appdb
    from apps.engine import migrations as mig
    from apps.engine.library import get_library_path
    from sqlalchemy import inspect as sa_inspect

    tmp = TEMP_DIRS[0]
    db_path = Path(tmp) / "CAUnpacker" / "app.db"

    # S0: prove we are sandboxed to the temp dir
    lib_dir = get_library_path()
    check("S0 LOCALAPPDATA redirect is inside the temp dir",
          str(tmp) in str(lib_dir), f"library dir = {lib_dir}")

    build_v3_library(db_path)
    pristine = db_path.with_name("app.db.pristine-v3.reviewcopy")
    shutil.copy(db_path, pristine)
    pre = snapshot(pristine)
    print(f"  pre-migration counts: {pre['counts']}")
    print(f"  pre-migration key values: file1 currency_code="
          f"{pre['tables']['files'][0][19]!r}, file2 parse_outcome="
          f"{pre['tables']['files'][1][11]!r}, file3 parse_warnings_json="
          f"{pre['tables']['files'][2][15]!r}, extracted rows={pre['counts']['extracted_rows']}")

    # sanity: v3 DB has no v4 columns before migration
    with closing(sqlite3.connect(db_path)) as connection:
        check("S1 v3 library starts at schema_version 3",
              read_version(connection) == 3)
        check("S2 v3 library has NO v4 columns before migration",
              "content_sha256" not in table_columns(connection, "files")
              and not ({"extraction_confidence", "extraction_method"}
                       & table_columns(connection, "extracted_rows")))

    # ---- migrate through the PUBLIC entry point ----
    engine = appdb.get_engine()  # init_library + ensure_schema
    check("T1 get_engine() returned an engine", engine is not None)

    # ---- A: backup -------------------------------------------------------
    backup = db_path.with_name("app.db.v3-to-v4.backup")
    check("A1 backup app.db.v3-to-v4.backup exists", backup.is_file(),
          f"backups found: {backup_names(db_path.parent)}")
    if backup.is_file():
        with closing(sqlite3.connect(backup)) as connection:
            version = read_version(connection)
            check("A2 backup schema_version says 3", version == 3,
                  f"got {version}")
            backup_counts = snapshot_from_connection(connection)["counts"]
            check("A3 backup row counts match pre-migration",
                  backup_counts == pre["counts"],
                  f"{backup_counts}")
            file_cols = table_columns(connection, "files")
            er_cols = table_columns(connection, "extracted_rows")
            check("A4 backup files table has NO content_sha256",
                  "content_sha256" not in file_cols)
            check("A5 backup extracted_rows has NO v4 columns",
                  not ({"extraction_confidence", "extraction_method"} & er_cols))
            backup_snap = snapshot_from_connection(connection)
        diff = first_snapshot_diff(pre, backup_snap)
        check("A6 backup data byte-equivalent to pristine v3 copy",
              diff == "", diff)

    # ---- B: migrated DB --------------------------------------------------
    with closing(sqlite3.connect(db_path)) as connection:
        version = read_version(connection)
        check("B1 migrated schema_version == 4", version == 4, f"got {version}")

        fcols = table_columns(connection, "files")
        ecols = table_columns(connection, "extracted_rows")
        check("B2 files.content_sha256 exists", "content_sha256" in fcols)
        check("B3 extracted_rows.extraction_confidence exists",
              "extraction_confidence" in ecols)
        check("B4 extracted_rows.extraction_method exists",
              "extraction_method" in ecols)

        finfo = column_info(connection, "files")
        einfo = column_info(connection, "extracted_rows")
        cs = finfo.get("content_sha256", {})
        ec = einfo.get("extraction_confidence", {})
        em = einfo.get("extraction_method", {})
        check("B5 content_sha256 is VARCHAR(64), nullable, no default",
              cs.get("type", "").upper().startswith("VARCHAR")
              and "64" in cs.get("type", "")
              and cs.get("notnull") == 0 and cs.get("default") is None,
              f"{cs}")
        check("B6 extraction_confidence is FLOAT, nullable, no default",
              ec.get("type", "").upper() == "FLOAT"
              and ec.get("notnull") == 0 and ec.get("default") is None,
              f"{ec}")
        check("B7 extraction_method is VARCHAR(40), nullable, no default",
              em.get("type", "").upper().startswith("VARCHAR")
              and "40" in em.get("type", "")
              and em.get("notnull") == 0 and em.get("default") is None,
              f"{em}")

        expected_files = set(FILES_V3_COLS) | {"content_sha256"}
        expected_er = set(EXTRACTED_V3_COLS) | {"extraction_confidence",
                                                "extraction_method"}
        check("B8 files column set is exactly v3 columns + content_sha256",
              fcols == expected_files, f"unexpected: {fcols ^ expected_files}")
        check("B9 extracted_rows column set is exactly v3 + 2 new columns",
              ecols == expected_er, f"unexpected: {ecols ^ expected_er}")

        post = snapshot_from_connection(connection)
        diff = first_snapshot_diff(pre, post)
        check("B10 ALL pre-existing data preserved (counts + every value)",
              diff == "", diff)

        null_files = connection.execute(
            "SELECT COUNT(*) FROM files WHERE content_sha256 IS NOT NULL"
        ).fetchone()[0]
        null_er = connection.execute(
            "SELECT COUNT(*) FROM extracted_rows "
            "WHERE extraction_confidence IS NOT NULL "
            "OR extraction_method IS NOT NULL"
        ).fetchone()[0]
        check("B11 new v4 columns are NULL on all old rows",
              null_files == 0 and null_er == 0,
              f"files non-null: {null_files}, extracted non-null: {null_er}")

        file1 = connection.execute(
            "SELECT currency_code, currency_status, parse_outcome "
            "FROM files WHERE id = 1"
        ).fetchone()
        file2 = connection.execute(
            "SELECT parse_outcome, parse_reason_code, currency_override "
            "FROM files WHERE id = 2"
        ).fetchone()
        file3 = connection.execute(
            "SELECT parse_outcome, parse_warnings_json, currency_override "
            "FROM files WHERE id = 3"
        ).fetchone()
        check("B12 file1 values unchanged (currency_code='INR')",
              file1 == ("INR", "detected", "parsed"), f"{file1}")
        check("B13 file2 needs_review row unchanged",
              file2 == ("needs_review", "LOW_OCR_CONFIDENCE", "USD"),
              f"{file2}")
        check("B14 file3 parse warnings '[]' preserved",
              file3 == ("parsed", "[]", "INR"), f"{file3}")
        er_payload = connection.execute(
            "SELECT payload_json FROM extracted_rows WHERE id = 2"
        ).fetchone()[0]
        check("B15 extracted payload unchanged",
              er_payload == EXTRACTED_ROWS_DATA[1]["payload_json"], er_payload)

        names = table_names(connection)
        missing_recon = RECON_TABLES - names
        check("B16 recon_* tables created by create_all (expected, additive)",
              not missing_recon, f"missing: {sorted(missing_recon)}")
        recon_rows = sum(
            connection.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            for t in RECON_TABLES if t in names
        )
        check("B17 recon tables are empty (no data invented)", recon_rows == 0,
              f"{recon_rows} rows")

    # ORM-level introspection must also see the columns
    inspector = sa_inspect(engine)
    orm_files = {c["name"] for c in inspector.get_columns("files")}
    orm_er = {c["name"] for c in inspector.get_columns("extracted_rows")}
    check("B18 SQLAlchemy inspect sees the new columns",
          {"content_sha256"} <= orm_files
          and {"extraction_confidence", "extraction_method"} <= orm_er)

    # ---- D: ORM read visibility (passive) --------------------------------
    session = appdb.get_session()
    try:
        stored_file = session.query(appdb.StoredFile).filter_by(id=1).one()
        check("D1 ORM reads file.content_sha256 without error (None)",
              stored_file.content_sha256 is None,
              f"got {stored_file.content_sha256!r}")
        check("D2 ORM file1 currency_code still 'INR'",
              stored_file.currency_code == "INR",
              f"got {stored_file.currency_code!r}")
        er_rows = (
            session.query(appdb.ExtractedRow)
            .order_by(appdb.ExtractedRow.id)
            .all()
        )
        check("D3 ORM reads extraction_confidence/method without error (None)",
              len(er_rows) == 5
              and all(r.extraction_confidence is None
                      and r.extraction_method is None for r in er_rows),
              f"rows={len(er_rows)}")
        check("D4 ORM file count == 3",
              session.query(appdb.StoredFile).count() == 3)
    finally:
        session.close()

    # ---- C: reopen idempotency -------------------------------------------
    appdb.reset_engine()
    appdb.get_engine()  # reopen
    backups_after_reopen = backup_names(db_path.parent)
    check("C1 exactly ONE v3-to-v4 backup after reopen (no new backup)",
          backups_after_reopen == ["app.db.v3-to-v4.backup"],
          f"{backups_after_reopen}")
    with closing(sqlite3.connect(db_path)) as connection:
        check("C2 version still 4 after reopen", read_version(connection) == 4)
        post_reopen = snapshot_from_connection(connection)
        diff = first_snapshot_diff(pre, post_reopen)
        check("C3 data intact after reopen", diff == "", diff)

    # ---- D2: ORM write-back (LAST, after all pristine comparisons) --------
    payload_hash = "ab" * 32
    session = appdb.get_session()
    try:
        stored_file = session.query(appdb.StoredFile).filter_by(id=1).one()
        stored_file.content_sha256 = payload_hash
        er = session.query(appdb.ExtractedRow).filter_by(id=1).one()
        er.extraction_confidence = 0.87
        er.extraction_method = "native_text"
        session.commit()
    finally:
        session.close()

    session = appdb.get_session()
    try:
        found = (
            session.query(appdb.StoredFile)
            .filter_by(content_sha256=payload_hash)
            .count()
        )
        check("D5 ORM write to content_sha256 persists and is queryable",
              found == 1, f"matches={found}")
        er = session.query(appdb.ExtractedRow).filter_by(id=1).one()
        check("D6 ORM write to extraction_confidence/method persists",
              er.extraction_confidence == 0.87
              and er.extraction_method == "native_text",
              f"{er.extraction_confidence!r}, {er.extraction_method!r}")
    finally:
        session.close()

    with closing(sqlite3.connect(db_path)) as connection:
        row = connection.execute(
            "SELECT content_sha256 FROM files WHERE id = 1"
        ).fetchone()
        check("D7 raw sqlite sees written content_sha256",
              row[0] == payload_hash, f"{row[0]!r}")

    appdb.reset_engine()


def phase_2_interrupted_migration() -> Path | None:
    print("\n--- Section E: interrupted migration (rollback) ------------------")
    import apps.engine.db as appdb
    from apps.engine import migrations as mig

    tmp2 = tempfile.mkdtemp(prefix="ca_review_v4_interrupt_")
    TEMP_DIRS.append(tmp2)
    os.environ["LOCALAPPDATA"] = tmp2

    db_path = Path(tmp2) / "CAUnpacker" / "app.db"
    build_v3_library(db_path)
    pristine = db_path.with_name("app.db.pristine-v3.reviewcopy")
    shutil.copy(db_path, pristine)
    pre = snapshot(pristine)

    from sqlalchemy import create_engine

    def failing_step(connection) -> None:
        connection.exec_driver_sql(
            'ALTER TABLE files ADD COLUMN partial_change TEXT'
        )
        raise RuntimeError("simulated failure")

    raw = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    try:
        raised: BaseException | None = None
        try:
            mig.ensure_schema(
                raw,
                appdb.Base.metadata,
                migration_steps={
                    2: mig.MIGRATION_STEPS[2],
                    3: mig.MIGRATION_STEPS[3],
                    4: failing_step,
                },
            )
        except BaseException as exc:  # noqa: BLE001 - we classify it below
            raised = exc
        check("E1 RuntimeError('simulated failure') propagated out of ensure_schema",
              isinstance(raised, RuntimeError)
              and "simulated failure" in str(raised),
              f"raised: {type(raised).__name__}: {raised!r}")

        with closing(sqlite3.connect(db_path)) as connection:
            version = read_version(connection)
            check("E2 schema_version still 3 after failed migration",
                  version == 3, f"got {version}")
            fcols = table_columns(connection, "files")
            check("E3 partial column 'partial_change' absent (rollback worked)",
                  "partial_change" not in fcols)
            check("E4 v4 columns absent (rollback removed them)",
                  "content_sha256" not in fcols
                  and not ({"extraction_confidence", "extraction_method"}
                           & table_columns(connection, "extracted_rows")))
            post = snapshot_from_connection(connection)
            diff = first_snapshot_diff(pre, post)
            check("E5 existing data intact after rollback", diff == "", diff)
            names = table_names(connection)
            check("E6 no recon tables / create_all side effects leaked",
                  not (RECON_TABLES & names),
                  f"leaked: {sorted(RECON_TABLES & names)}")
            rows = connection.execute(
                "SELECT COUNT(*) FROM schema_version"
            ).fetchone()[0]
            check("E7 schema_version table still has exactly one row", rows == 1)
            failed_backup = db_path.with_name("app.db.v3-to-v4.backup")
            check("E8 backup existed BEFORE steps ran (by design; recovery aid)",
                  failed_backup.is_file(),
                  f"backups: {backup_names(db_path.parent)}")
    finally:
        raw.dispose()
    return db_path


def phase_2b_recovery(db_path: Path) -> None:
    print("\n--- Section F: recovery completes the interrupted migration ------")
    import apps.engine.db as appdb

    pristine = db_path.with_name("app.db.pristine-v3.reviewcopy")
    pre = snapshot(pristine)

    appdb.reset_engine()
    appdb.get_engine()  # runs ensure_schema with the REAL steps

    with closing(sqlite3.connect(db_path)) as connection:
        check("F1 recovery: schema_version == 4", read_version(connection) == 4)
        fcols = table_columns(connection, "files")
        ecols = table_columns(connection, "extracted_rows")
        check("F2 recovery: the 3 v4 columns exist",
              "content_sha256" in fcols
              and {"extraction_confidence", "extraction_method"} <= ecols)
        post = snapshot_from_connection(connection)
        diff = first_snapshot_diff(pre, post)
        check("F3 recovery: all v3 data intact", diff == "", diff)
        backups = backup_names(db_path.parent)
        check("F4 recovery: exactly 2 backups "
              "(failed attempt + recovery, neither overwrites)",
              backups == ["app.db.v3-to-v4.1.backup", "app.db.v3-to-v4.backup"],
              f"{backups}")
    for name in ("app.db.v3-to-v4.backup", "app.db.v3-to-v4.1.backup"):
        candidate = db_path.with_name(name)
        if not candidate.is_file():
            continue
        with closing(sqlite3.connect(candidate)) as connection:
            version = read_version(connection)
            counts = snapshot_from_connection(connection)["counts"]
        check(f"F5 backup {name} holds pre-migration v3 data",
              version == 3 and counts == pre["counts"],
              f"version={version}, counts={counts}")

    appdb.reset_engine()


def phase_3_repair_default_probe() -> None:
    print("\n--- Section P: BONUS probe - repair_missing_columns defaults ------")
    print("  (latent-defect probe of the repair path; NOT the normal v3->v4 flow)")
    tmp3 = tempfile.mkdtemp(prefix="ca_review_v4_probe_")
    TEMP_DIRS.append(tmp3)

    db_path = Path(tmp3) / "CAUnpacker" / "app.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    # Damaged v3 library: files table LOST parse_outcome / parse_row_count /
    # parse_warnings_json (simulates a partially-written / corrupted library).
    with closing(sqlite3.connect(db_path)) as connection:
        connection.executescript(
            """
            CREATE TABLE files (
                id INTEGER PRIMARY KEY,
                job_id INTEGER NOT NULL,
                period_id INTEGER NOT NULL,
                original_name VARCHAR(260) NOT NULL,
                mime VARCHAR(120),
                size INTEGER NOT NULL,
                storage_key VARCHAR(500) NOT NULL,
                detected_kind VARCHAR(20) NOT NULL,
                override_kind VARCHAR(20),
                confidence FLOAT NOT NULL,
                classify_reason VARCHAR(300) NOT NULL,
                parse_reason_code VARCHAR(80),
                parse_reason_message VARCHAR(500),
                parser_id VARCHAR(80),
                parser_version VARCHAR(40),
                processed_at DATETIME,
                currency_code VARCHAR(3),
                currency_source VARCHAR(40),
                currency_confidence FLOAT,
                currency_candidates_json VARCHAR NOT NULL DEFAULT '[]',
                currency_status VARCHAR(20),
                currency_override VARCHAR(3),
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
            CREATE TABLE schema_version (version INTEGER NOT NULL);
            INSERT INTO schema_version VALUES (3);
            INSERT INTO files (id, job_id, period_id, original_name, size,
                               storage_key, detected_kind, confidence,
                               classify_reason, created_at)
            VALUES (1, 1, 1, 'damaged.pdf', 10, '1/damaged.pdf', 'bank', 0.5,
                    'probe', '2026-09-01 09:00:00');
            """
        )
        connection.commit()

    import apps.engine.db as appdb
    from apps.engine.migrations import ensure_schema
    from sqlalchemy import create_engine

    raw = create_engine(f"sqlite:///{db_path}")
    try:
        ensure_schema(raw, appdb.Base.metadata)  # real steps
    finally:
        raw.dispose()

    with closing(sqlite3.connect(db_path)) as connection:
        finfo = column_info(connection, "files")
        w = finfo.get("parse_warnings_json", {})
        o = finfo.get("parse_outcome", {})
        row = connection.execute(
            "SELECT parse_warnings_json, parse_outcome, parse_row_count "
            "FROM files WHERE id = 1"
        ).fetchone()
        check("P1 repair path exists for parse_warnings_json",
              "parse_warnings_json" in finfo)

    correct_json_default = w.get("default") == "'[]'" and row[0] == "[]"
    if correct_json_default:
        check("P2 repaired *_json list column gets correct '[]' default", True)
    else:
        check("P2 repaired *_json list column gets correct '[]' default",
              False,
              f"dflt={w.get('default')!r}, existing row backfilled with "
              f"{row[0]!r} (model server_default is '[]')")
        finding(
            "Medium",
            "apps/engine/migrations.py `_column_default_literal` (L143-160) "
            "hardcodes DEFAULT '{}' for EVERY column whose name ends with "
            "'_json'. That is wrong for list-typed JSON columns "
            "(files.parse_warnings_json, files.currency_candidates_json, and "
            "the recon *_json list columns), whose model server_default is "
            "'[]' (apps/engine/db.py L94-96, L105-107). Trigger: only via "
            "`repair_missing_columns` (L175-197) when a library is missing "
            "such a column (corrupted/partial library). The normal v3->v4 "
            "migration is NOT affected (real v3 libraries already have these "
            "columns). Impact: existing rows get backfilled with '{}' - "
            "json.loads yields a dict where code expects a list "
            "(e.g. apps/engine/dump.py L55) - and raw SQL inserts inherit the "
            "wrong default. Repro: this script, Section P.",
        )
    correct_outcome_default = o.get("default") == "'unclassified'" and row[1] == "unclassified"
    if correct_outcome_default:
        check("P3 repaired parse_outcome keeps 'unclassified' default", True)
    else:
        check("P3 repaired parse_outcome keeps 'unclassified' default",
              False,
              f"dflt={o.get('default')!r}, row value={row[1]!r} "
              f"(model server_default is 'unclassified')")
        finding(
            "Low",
            "apps/engine/migrations.py `_add_column_statement` (L163-172) "
            "ignores the model's server_default when repairing a missing NOT "
            "NULL string column: files.parse_outcome would be repaired with "
            "DEFAULT '' instead of 'unclassified' and existing rows are "
            "backfilled with ''. Cosmetic/semantic only on the repair path "
            "(ORM python-side default still writes 'unclassified' for new "
            "rows). Repro: this script, Section P.",
        )
    check("P4 repaired parse_row_count gets correct default 0",
          finfo.get("parse_row_count", {}).get("default") == "0" and row[2] == 0,
          f"dflt={finfo.get('parse_row_count', {}).get('default')!r}, "
          f"row={row[2]!r}")


def run_all() -> None:
    phase_code_sanity()
    phase_1_main_migration()
    db_path2 = phase_2_interrupted_migration()
    if db_path2 is not None:
        phase_2b_recovery(db_path2)
    phase_3_repair_default_probe()


def cleanup() -> None:
    import apps.engine.db as appdb  # imported lazily; safe if already imported

    try:
        appdb.reset_engine()
    except Exception:  # noqa: BLE001
        pass
    for tmp in TEMP_DIRS:
        for attempt in range(5):
            try:
                shutil.rmtree(tmp)
                break
            except OSError:
                if attempt == 4:
                    print(f"  [warn] could not remove temp dir: {tmp}")
                else:
                    import time

                    time.sleep(0.3)


def main() -> int:
    original_env = os.environ.get("LOCALAPPDATA")
    status = 0
    try:
        tmp1 = tempfile.mkdtemp(prefix="ca_review_v4_main_")
        TEMP_DIRS.append(tmp1)
        # Constraint: redirect LOCALAPPDATA BEFORE importing apps.engine.*
        os.environ["LOCALAPPDATA"] = tmp1
        run_all()
    except Exception:  # noqa: BLE001 - a crash is itself a review result
        print("\nUNEXPECTED SCRIPT FAILURE (treated as FAIL):")
        traceback.print_exc()
        RESULTS.append(("script completed without unexpected exception",
                        False, traceback.format_exc(limit=3)))
        status = 1
    finally:
        if original_env is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = original_env
        cleanup()

    total = len(RESULTS)
    failed = [r for r in RESULTS if not r[1]]
    print("\n" + "=" * 72)
    print("MIGRATION v4 REVIEW - SUMMARY")
    print("=" * 72)
    print(f"checks: {total - len(failed)}/{total} passed, {len(failed)} failed")
    if failed:
        print("\nFAILED CHECKS:")
        for name, _, detail in failed:
            print(f"  [FAIL] {name}" + (f"\n         {detail}" if detail else ""))
    if FINDINGS:
        print("\nFINDINGS:")
        for severity, text in FINDINGS:
            print(f"  [{severity}] {text}")
    else:
        print("\nFINDINGS: none")
    verdict = "PASS" if not failed else "FAIL"
    print(f"\nOVERALL: {verdict}")
    return status if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
