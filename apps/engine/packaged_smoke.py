"""Packaged end-to-end smoke test for the installed Windows build.

Run only through the hidden ``--packaged-smoke-test`` mode of the packaged
executable. The check uses a disposable library under the system temp folder,
never the signed-in user's real library, and exercises the bundled code rather
than the source checkout:

* import with encryption enabled;
* parsing through the packaged ``--parse-worker`` child process;
* encrypted document preview;
* pack generation and reconciliation from the encrypted store;
* encrypted snapshot and restore;
* key rotation, recovery-file restore and encrypted backup restore.

The result is written as JSON to a path supplied by the verification harness.
The recovery passphrase is fixed for the disposable library and is scrubbed
from any error text before the report is written.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

PASSPHRASE = "packaged smoke recovery passphrase"
FIXTURE_NAMES = (
    "Tax_Invoice_Acme.pdf",
    "GSTR-2B_July.json",
    "HDFC_Statement_Jul2026.pdf",
    "Tally_Daybook.xml",
)


class SmokeFailure(RuntimeError):
    """A packaged check did not meet its expected outcome."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailure(message)


def _sha256(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _clean_error(exc: BaseException) -> str:
    text = f"{type(exc).__name__}: {exc}"
    return text.replace(PASSPHRASE, "********")[:500]


def run(fixtures: Path, report_path: Path) -> dict:
    started = time.monotonic()
    report: dict = {
        "ok": False,
        "frozen": bool(getattr(__import__("sys"), "frozen", False)),
        "steps": {},
        "fixtures": {},
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    root = Path(tempfile.mkdtemp(prefix="caunpacker-packaged-smoke-"))
    previous_local = os.environ.get("LOCALAPPDATA")
    previous_encrypt = os.environ.get("CA_UNPACKER_ENCRYPT_IMPORTS")
    previous_catalogue = os.environ.get("CA_UNPACKER_ENCRYPT_CATALOGUE")
    try:
        os.environ["LOCALAPPDATA"] = str(root)
        os.environ["CA_UNPACKER_ENCRYPT_IMPORTS"] = "1"
        os.environ["CA_UNPACKER_ENCRYPT_CATALOGUE"] = "1"
        report["library_root_was_disposable"] = True
        _exercise(root, Path(fixtures), report)
        report["ok"] = True
    except Exception as exc:  # reported as data, never hidden
        report["error"] = _clean_error(exc)
    finally:
        try:
            from apps.engine.db import reset_engine

            reset_engine()
        except Exception:
            pass
        if previous_local is None:
            os.environ.pop("LOCALAPPDATA", None)
        else:
            os.environ["LOCALAPPDATA"] = previous_local
        if previous_encrypt is None:
            os.environ.pop("CA_UNPACKER_ENCRYPT_IMPORTS", None)
        else:
            os.environ["CA_UNPACKER_ENCRYPT_IMPORTS"] = previous_encrypt
        if previous_catalogue is None:
            os.environ.pop("CA_UNPACKER_ENCRYPT_CATALOGUE", None)
        else:
            os.environ["CA_UNPACKER_ENCRYPT_CATALOGUE"] = previous_catalogue
        shutil.rmtree(root, ignore_errors=True)
        report["duration_seconds"] = round(time.monotonic() - started, 2)
        target = Path(report_path)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
        except OSError:
            pass
    return report


def _exercise(root: Path, fixtures: Path, report: dict) -> None:
    from apps.engine import (
        backup,
        catalogue,
        crypto,
        parse_sandbox,
        preview,
        private_staging,
        recovery_key,
        safety,
        vault,
        vault_access,
    )
    from apps.engine.clients import create_client
    from apps.engine.db import StoredFile, get_session, reset_engine
    from apps.engine.dump import ingest_paths, start_job
    from apps.engine.firm import save_firm
    from apps.engine.library import get_library_path, resolve_storage_key
    from apps.engine.periods import create_period
    from apps.engine.pipeline import get_period_pack, parse_period
    from apps.engine.recon_workflows import run_reconciliation

    _require(fixtures.is_dir(), "The fixture folder was not found.")
    missing = [name for name in FIXTURE_NAMES if not (fixtures / name).is_file()]
    _require(not missing, "Missing synthetic fixture files: " + ", ".join(missing))

    # This check runs offline against a disposable library and is not a
    # licensed customer workflow. Skip only the cloud sign-in/quota call in
    # this explicit smoke mode; the normal desktop entry points keep their gate.
    from apps.engine import dump as dump_module

    dump_module.assert_can_ingest = lambda *args, **kwargs: None
    dump_module.record_ingested = lambda *args, **kwargs: {}

    reset_engine()
    library_root = get_library_path()
    report["isolation_enabled"] = bool(parse_sandbox.isolation_enabled())
    worker_command = parse_sandbox.worker_command()
    if not report["frozen"]:
        # Source runs are allowed only for the automated test of this module.
        _require(
            os.environ.get("CA_UNPACKER_PACKAGED_SMOKE_TEST") == "1",
            "The packaged smoke test must run from the packaged executable.",
        )
        worker_ok = worker_command[-2:] == ["-m", "apps.engine.parse_worker"]
    else:
        worker_ok = (
            worker_command[-1:] == ["--parse-worker"]
            and Path(worker_command[0]).resolve() == Path(sys.executable).resolve()
        )
    report["worker_command_ok"] = worker_ok
    _require(report["isolation_enabled"], "Parser isolation is not enabled in the packaged build.")
    _require(worker_ok, "The parser worker command is wrong.")

    inbox = root / "inbox"
    inbox.mkdir()
    sources: dict[str, Path] = {}
    hashes: dict[str, str] = {}
    for name in FIXTURE_NAMES:
        source = fixtures / name
        dest = inbox / name
        shutil.copy2(source, dest)
        sources[name] = dest
        hashes[name] = _sha256(source)
    report["fixtures"] = hashes

    save_firm("Packaged Smoke Firm")
    client = create_client("Packaged Smoke Client", "29AABCR9603R1ZM")
    period = create_period(client["id"], "Jul 2026")
    job = start_job(period["id"])
    ingest_paths(job["id"], [str(inbox)])
    report["steps"]["import"] = True

    session = get_session()
    try:
        rows = session.query(StoredFile).filter_by(period_id=period["id"]).order_by(StoredFile.id).all()
        stored = [(row.id, row.original_name, row.storage_key) for row in rows]
    finally:
        session.close()
    _require(len(stored) == len(FIXTURE_NAMES), "Not every fixture was imported.")
    encrypted = 0
    for file_id, name, storage_key in stored:
        _require(bool(storage_key), f"{name} has no stored copy.")
        path = resolve_storage_key(storage_key)
        _require(vault.is_encrypted(path), f"{name} was stored unencrypted.")
        raw = path.read_bytes()
        _require(not raw.startswith(b"%PDF"), f"{name} ciphertext starts with a PDF header.")
        encrypted += 1
    report["steps"]["encrypted_import"] = {"files": encrypted}

    for name, path in sources.items():
        _require(_sha256(path) == hashes[name], f"The source file {name} was modified.")

    db_path = library_root / "app.db"
    _require(catalogue.is_encrypted_database(db_path), "The catalogue was created unencrypted.")
    _require(not db_path.read_bytes().startswith(catalogue.PLAINTEXT_HEADER[:8]),
             "The catalogue starts with a plaintext SQLite header.")
    report["steps"]["encrypted_catalogue"] = True

    parsed = parse_period(period["id"])
    _require(bool(parsed), "Parsing returned no pack result.")
    report["steps"]["parse"] = {"row_count": int(parsed.get("row_count") or 0)}
    _require(int(parsed.get("row_count") or 0) > 0, "No rows were parsed in the packaged worker.")

    pack = get_period_pack(period["id"])
    _require(bool(pack), "No pack was produced.")
    output_keys = sorted(str(item.get("key")) for item in (pack.get("outputs") or []))
    report["steps"]["pack"] = {"output_keys": output_keys}
    for needed in ("bank", "purchase", "gstr_2b"):
        _require(needed in output_keys, f"The pack is missing the {needed} workbook.")
    pack_path = Path(str(pack.get("path") or ""))
    _require(pack_path.is_dir(), "The pack folder was not created.")

    recon = run_reconciliation(period["id"], "gst_2b_invoices")
    _require(bool(recon.get("available")), "Reconciliation was unavailable after encrypted parsing.")
    report["steps"]["reconciliation"] = {
        "available": True,
        "matched": int((recon.get("counts") or {}).get("matched") or 0),
        "rows": len(recon.get("rows") or []),
    }

    invoice_id = next(file_id for file_id, name, _key in stored if name.lower().endswith(".pdf"))
    preview_payload = preview.preview_file(invoice_id)
    _require(bool(preview_payload.get("ok")), "Preview failed for the encrypted PDF.")
    _require(preview_payload.get("preview_type") not in {None, "unsupported"}, "Preview type was unsupported.")
    report["steps"]["preview"] = {"preview_type": preview_payload.get("preview_type")}

    rotated = crypto.rotate()
    _require(rotated["current"] == "k2", "Key rotation did not produce the expected key.")
    snapshot = safety.snapshot(pack_path, reason="packaged-smoke", encrypt=True)
    _require(bool(snapshot), "The encrypted snapshot was not created.")
    snapshot_id = snapshot["id"]
    restored_snapshot = root / "restored-snapshot"
    restore_result = safety.restore_snapshot(snapshot_id, restored_snapshot)
    _require(bool(restore_result.get("encrypted")), "The snapshot was not flagged encrypted.")
    _require((restored_snapshot / "pack_summary.json").is_file(), "Snapshot restore is incomplete.")
    report["steps"]["encrypted_snapshot"] = {"snapshot_id": snapshot_id}

    backup_record = backup.create_backup(root / "backups")
    backup_path = Path(backup_record["path"])
    manifest = backup.verify_backup(backup_path)
    _require(len(manifest.get("files") or []) >= 1, "The encrypted backup is empty.")
    report["steps"]["backup_created"] = {"files": len(manifest.get("files") or [])}

    external = root / "external"
    external.mkdir()
    recovery_path = external / recovery_key.suggested_filename()
    recovery_key.export_to(recovery_path, PASSPHRASE)

    # Simulate a copied library on a fresh Windows profile: the DPAPI-sealed
    # key file exists but cannot be opened on the new profile.
    reset_engine()
    key_path = library_root / "keys" / "library.key"
    key_path.write_text("dpapi:sealed-by-another-profile", encoding="utf-8")
    _require(not recovery_key.status()["keyring_ok"], "The reset keyring still opened unexpectedly.")
    try:
        recovery_key.verify_from(recovery_path, PASSPHRASE + "-wrong")
    except crypto.CryptoError:
        pass
    else:
        raise SmokeFailure("A wrong recovery passphrase was accepted.")
    restored = recovery_key.import_from(recovery_path, PASSPHRASE)
    _require(restored.get("replaced") is True, "Recovery did not replace the reset keyring.")
    _require(recovery_key.status()["keyring_ok"], "The keyring is unreadable after recovery.")
    report["steps"]["recovery"] = {"keys": restored.get("keys"), "current": restored.get("current")}

    stored_path = resolve_storage_key(stored[0][2])
    with vault_access.readable(stored_path) as readable:
        plain_bytes = readable.read_bytes()
    _require(plain_bytes == sources[stored[0][1]].read_bytes(), "The recovered key did not open the document.")
    after_recovery = parse_period(period["id"])
    _require(bool(after_recovery) and int(after_recovery.get("row_count") or 0) > 0,
             "The packaged worker did not parse after recovery.")
    report["steps"]["parse_after_recovery"] = {"row_count": int(after_recovery.get("row_count") or 0)}

    restored_pack = root / "restored-after-recovery"
    safety.restore_snapshot(snapshot_id, restored_pack)
    _require((restored_pack / "pack_summary.json").is_file(), "Snapshot restore failed after recovery.")

    restored_backup = root / "restored-backup"
    backup.restore_backup(backup_path, restored_backup)
    restored_db = restored_backup / "app.db"
    _require(restored_db.is_file(), "The restored backup has no catalogue.")
    _require(catalogue.is_encrypted_database(restored_db),
             "The restored catalogue is not encrypted.")
    catalogue.resolve_key_for_database(restored_db)
    restored_files = list((restored_backup / "files").rglob("*"))
    _require(any(p.is_file() for p in restored_files), "The restored backup has no retained documents.")
    report["steps"]["recovered_backup"] = {
        "files": len(manifest.get("files") or []),
        "encrypted_catalogue": True,
    }

    staging_root = library_root / ".private-staging-v1"
    leftovers = list(staging_root.iterdir()) if staging_root.is_dir() else []
    _require(not leftovers, "Private staging folders were left behind.")
    report["steps"]["no_staging_leftovers"] = True


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        return 2
    report = run(Path(args[0]), Path(args[1]))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
