"""Generate one shard at a time, with truth known by construction.

A shard is written into a staging folder and renamed into place only after the
manifest, the file sizes and (optionally) the hashes agree.  That is what makes
``--continue`` safe: a folder that exists is a folder that finished.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from . import GENERATOR_VERSION
from .plan import ShardSpec, category_for, shard_dir, split_counts
from .state import MARKER_NAME, marker_path, shard_marker, write_json

# Conservative per-document size estimates used only for the free-space guard.
ESTIMATED_BYTES = {
    "bank_statements": 60_000,
    "invoices": 30_000,
    "gst_returns": 25_000,
    "sap_accounting": 35_000,
    "registers": 45_000,
    "vendor_statements": 15_000,
    "credit_debit_notes": 20_000,
    "supporting_documents": 25_000,
}


class NotEnoughSpace(RuntimeError):
    pass


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_space(root: Path, count: int, category: str, *, min_free_bytes: int) -> None:
    root.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(root).free
    needed = count * ESTIMATED_BYTES.get(category, 40_000)
    if free - needed < min_free_bytes:
        raise NotEnoughSpace(
            f"{root} has {free / 1024**3:.1f} GB free; this shard needs about "
            f"{needed / 1024**2:.0f} MB and the reserve is {min_free_bytes / 1024**3:.1f} GB"
        )


def build_vendor_statements(corpus, plan: list[tuple[str, int]]) -> None:
    """Vendor statements as CSV/XLSX: the format the engine's SAP table reader reads.

    No generator covered this parser before, so the rows and the running balance
    are written from the same source values that go into the ground truth.

    Adversarial shapes (``csv_semicolon``, ``csv_unicode``, ``xlsx_text``) carry
    exactly the same totals as the plain variants, so any drift the engine
    shows is a finding, not a fixture difference.
    """
    from build_corpus import VENDORS, Entry, money, plain, write_xlsx

    rng = corpus.rng
    index = 0
    for kind, count in plan:
        for _ in range(count):
            index += 1
            party = VENDORS[(index * 3) % len(VENDORS)]
            rows = rng.choice((3, 4, 6, 8, 12, 20))
            opening = money(rng.randrange(0, 900_000))
            balance = opening
            debit_total = money(0)
            credit_total = money(0)
            records: list[list] = [
                ["Invoice No", "Invoice Date", "Party Name", "Debit", "Credit", "Balance", "Particulars"]
            ]
            facts = []
            unicode_row = rng.randrange(rows) if kind == "csv_unicode" else None
            for position in range(rows):
                day = 1 + (position * 4 + index) % 28
                date = f"{day:02d}/07/2026"
                invoice = f"VINV/{index:04d}/{position + 1:02d}"
                if (position + index) % 3 == 0:
                    credit = money(rng.randrange(500, 90_000) + 0.25)
                    debit = money(0)
                    balance = money(balance - credit)
                    credit_total += credit
                else:
                    debit = money(rng.randrange(800, 120_000) + 0.5)
                    credit = money(0)
                    balance = money(balance + debit)
                    debit_total += debit
                particulars = "Purchase invoice"
                if kind == "csv_unicode" and position == unicode_row:
                    particulars = (
                        f"Purchase invoice — हिन्दी विवरण ₹{debit + credit:,.2f}"
                    )
                records.append(
                    [invoice, date, party, plain(debit), plain(credit), plain(balance), particulars]
                )
                facts.append([date, particulars, plain(debit), plain(credit)])
            if kind == "xlsx_text":
                records = [
                    [str(cell) if isinstance(cell, (int, float, Decimal)) else cell for cell in record]
                    for record in records
                ]
            name = f"Vendor_Statement_{kind}_{index:04d}.{ 'csv' if kind.startswith('csv') else 'xlsx'}"
            target = corpus.path(f"vendors/{name}")
            if kind.startswith("csv"):
                with target.open("w", newline="", encoding="utf-8") as handle:
                    writer = csv.writer(
                        handle,
                        lineterminator="\n",
                        delimiter=";" if kind == "csv_semicolon" else ",",
                    )
                    writer.writerows(records)
            else:
                write_xlsx(target, "Statement", records)
            note = "vendor statement, opening balance " + plain(opening)
            if kind != "csv":
                note = f"vendor statement ({kind}), opening balance {plain(opening)}"
            corpus.add(
                f"vendors/{name}",
                Entry(
                    path=f"vendors/{name}",
                    family="vendors",
                    kind="vendor_statement",
                    rows=rows,
                    totals={"debit": float(debit_total), "credit": float(credit_total)},
                    facts=facts,
                    notes=note,
                ),
            )


def build_credit_notes(corpus, plan: list[tuple[str, int]]) -> None:
    """Credit and debit notes in the layout the invoice parser recognises.

    The parser deliberately sets these documents aside so their lines cannot
    contaminate a tax invoice.  The truth therefore says "no invoice rows" and
    leaves the outcome to the engine, which must still record that it saw one.
    """
    from build_corpus import BUYERS, Entry, make_gstin, money, plain, write_pdf

    rng = corpus.rng
    index = 0
    for kind, count in plan:
        for _ in range(count):
            index += 1
            label = "Credit Note" if kind == "credit_note" else "Debit Note"
            number = f"{'CR' if kind == 'credit_note' else 'DN'}/2026/{index:05d}"
            date = f"{(index % 27) + 1:02d}/07/2026"
            gstin = make_gstin(rng)
            taxable = money(rng.randrange(500, 60_000))
            tax = money(taxable * Decimal("18") / 100)
            total = money(taxable + tax)
            lines = [
                label.upper(),
                f"{label} Number {number}",
                f"{label} Date {date}",
                "Supplier Synthetic Traders Pvt Ltd",
                f"Supplier GSTIN {gstin}",
                f"Customer Name {BUYERS[index % len(BUYERS)]}",
                "HSN Qty Rate Taxable Amount",
                f"Returned goods 998314 1 {plain(taxable)} {plain(taxable)} {plain(total)}",
                f"Taxable value {plain(taxable)}",
                f"CGST {plain(money(tax / 2))}  SGST {plain(money(tax / 2))}",
                f"{label} value {plain(total)}",
            ]
            name = f"{label.replace(' ', '_')}_{index:04d}.pdf"
            write_pdf(corpus.path(f"notes/{name}"), [lines])
            corpus.add(
                f"notes/{name}",
                Entry(
                    path=f"notes/{name}",
                    family="notes",
                    kind="invoice",
                    outcome="needs_review",
                    rows=0,
                    line_items=0,
                    totals={},
                    notes=f"{label.lower()} set aside by design; no invoice rows expected",
                ),
            )


def build_supporting_documents(corpus, plan: list[tuple[str, int]]) -> None:
    """Paperwork a CA keeps beside the books, which must not be taken for books.

    Each document carries the printed title the classifier keys on.  The truth
    says ``unknown``: the app has to leave these out of the packs and say so,
    rather than report an unreadable bill because a GSTIN appears on them.
    """
    from build_corpus import Entry, make_gstin, money, plain, write_pdf

    rng = corpus.rng
    index = 0
    for kind, count in plan:
        for _ in range(count):
            index += 1
            gstin = make_gstin(rng)
            if kind == "gst_certificate":
                title, lines = "GST_Certificate", [
                    "GOVERNMENT OF INDIA",
                    "FORM GST REG-06",
                    "Registration Certificate",
                    f"Registration Number {gstin}",
                    f"Legal Name Synthetic Traders {index:04d} Private Limited",
                    "Constitution of Business Private Limited Company",
                    "Address of Principal Place of Business: Market Road, Pune",
                    f"Date of Issue {((index % 28) + 1):02d}/04/2024",
                ]
            elif kind == "tds_certificate":
                title, lines = "Form_16A", [
                    "FORM 16A",
                    "Certificate under section 203 of the Income-tax Act, 1961",
                    f"Deductee Name Synthetic Traders {index:04d} Private Limited",
                    f"TAN of Deductor MUMS{index % 90_000 + 10_000}A",
                    "Assessment Year 2026-27",
                    f"Total tax deducted {plain(money(rng.randrange(1_000, 90_000)))}",
                ]
            elif kind == "rent_agreement":
                title, lines = "Rent_Agreement", [
                    "LEAVE AND LICENSE AGREEMENT",
                    f"This agreement is made on {(index % 28) + 1:02d} April 2026",
                    "Licensor Mr Example Landlord",
                    f"Licensee Synthetic Traders {index:04d} Private Limited",
                    f"Monthly license fee {plain(money(rng.randrange(15_000, 120_000)))}",
                    f"Security deposit {plain(money(rng.randrange(50_000, 400_000)))}",
                ]
            elif kind == "insurance_policy":
                title, lines = "Policy_Schedule", [
                    "SYNTHETIC GENERAL INSURANCE",
                    "Policy Schedule",
                    f"Policy Number 4412/2026/{index:05d}",
                    f"Insured Synthetic Traders {index:04d} Private Limited",
                    f"Sum Insured {plain(money(rng.randrange(5_00_000, 50_00_000)))}",
                    f"Premium {plain(money(rng.randrange(5_000, 60_000)))}",
                ]
            elif kind == "pan_card":
                title, lines = "PAN_Card", [
                    "INCOME TAX DEPARTMENT",
                    "PERMANENT ACCOUNT NUMBER",
                    f"AAPFU{index % 10_000:04d}F",
                    f"Name SYNTHETIC TRADERS {index:04d} PVT LTD",
                    "Date of Birth 01/01/1990",
                ]
            else:  # bank_letter
                title, lines = "Bank_Letter", [
                    "SYNTHETIC BANK",
                    "Market Road Branch, Pune",
                    "To Whomsoever It May Concern",
                    f"This is to certify that Synthetic Traders {index:04d} Private Limited",
                    f"holds current account 91201{index % 10_000_000:07d}",
                    "Kindly update the KYC documents at the earliest",
                ]
            name = f"{title}_{index:04d}.pdf"
            write_pdf(corpus.path(f"support/{name}"), [lines])
            corpus.add(
                f"support/{name}",
                Entry(
                    path=f"support/{name}",
                    family="support",
                    kind="unknown",
                    outcome="unclassified",
                    rows=None,
                    notes=f"{kind.replace('_', ' ')} kept out of the books on purpose",
                ),
            )


def _build(corpus, category, count: int) -> None:
    from build_corpus import build_banks, build_books, build_gst, build_invoices

    builder = category.builder
    if builder == "banks":
        # Reserve space for both balance-control statements only when both
        # fit. A one-document shard gets one ordinary planned statement.
        extras = 2 if count >= 2 else 0
        build_banks(corpus, plan=split_counts(count - extras, category.variants), extras=bool(extras))
    elif builder == "invoices":
        extras = 1 if count else 0  # impossible invoice date
        build_invoices(corpus, plan=split_counts(count - extras, category.variants), extras=bool(extras))
    elif builder == "gst":
        build_gst(corpus, plan=split_counts(count, category.variants), large=False)
    elif builder == "books":
        build_books(corpus, plan=split_counts(count, category.variants), large=False)
    elif builder == "vendor_statements":
        build_vendor_statements(corpus, split_counts(count, category.variants))
    elif builder == "credit_notes":
        build_credit_notes(corpus, split_counts(count, category.variants))
    elif builder == "supporting_documents":
        build_supporting_documents(corpus, split_counts(count, category.variants))
    else:  # pragma: no cover - guarded by config.validate()
        raise ValueError(f"no builder for {category.key}")


def _promote_manifest(docs: Path, staging: Path, spec: ShardSpec) -> dict:
    """Move the truth out of the input folder and add document IDs."""
    manifest = json.loads((docs / "manifest.json").read_text(encoding="utf-8"))
    documents = []
    for position, entry in enumerate(sorted(manifest["files"], key=lambda item: item["path"])):
        entry = dict(entry)
        entry["path"] = f"docs/{entry['path']}"
        entry["doc_id"] = f"{spec.name}-{position:06d}"
        entry["seed"] = spec.seed_for(position)
        entry["category"] = spec.category
        documents.append(entry)
    manifest["files"] = documents
    manifest["profile"] = f"shard:{spec.category}"
    manifest["category"] = spec.category
    manifest["shard"] = spec.name
    manifest["shard_seed"] = spec.seed
    manifest["generator_version"] = GENERATOR_VERSION
    write_json(staging / "manifest.json", manifest)

    with (staging / "manifest.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "doc_id", "path", "category", "kind", "outcome", "rows", "line_items",
                "debit", "credit", "value", "taxable", "balance_status", "flags", "size", "sha256",
            ]
        )
        for entry in documents:
            totals = entry.get("totals") or {}
            writer.writerow(
                [
                    entry["doc_id"], entry["path"], entry["category"], entry["kind"],
                    entry["outcome"], entry.get("rows") if entry.get("rows") is not None else "",
                    entry.get("line_items") if entry.get("line_items") is not None else "",
                    totals.get("debit", ""), totals.get("credit", ""),
                    totals.get("value", ""), totals.get("taxable", ""),
                    entry.get("balance_status") or "", " ".join(entry.get("flags") or []),
                    entry["size"], entry["sha256"],
                ]
            )
    for leftover in ("manifest.json", "manifest.csv", "index.html"):
        (docs / leftover).unlink(missing_ok=True)
    return manifest


def verify_shard(directory: Path, *, hashes: bool = False, limit: int | None = None) -> list[str]:
    """Return a list of problems; empty means the shard agrees with its manifest."""
    problems: list[str] = []
    manifest_path = Path(directory) / "manifest.json"
    if not manifest_path.exists():
        return [f"{directory.name}: no manifest.json"]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    files = manifest.get("files") or []
    if manifest.get("file_count") != len(files):
        problems.append(f"{directory.name}: file_count {manifest.get('file_count')} != {len(files)}")
    checked = 0
    for entry in files:
        if limit is not None and checked >= limit:
            break
        checked += 1
        path = Path(directory) / entry["path"]
        if not path.is_file():
            problems.append(f"{directory.name}: missing {entry['path']}")
            continue
        if path.stat().st_size != entry["size"]:
            problems.append(f"{directory.name}: size changed for {entry['path']}")
            continue
        if hashes and _sha256(path) != entry["sha256"]:
            problems.append(f"{directory.name}: hash changed for {entry['path']}")
    return problems


def marker_matches_spec(marker: dict, spec: ShardSpec) -> bool:
    return all(marker.get(key) == value for key, value in {
        "index": spec.index, "category": spec.category, "count": spec.count, "seed": spec.seed,
    }.items())


def generate_shard(
    root: Path,
    spec: ShardSpec,
    *,
    min_free_bytes: int,
    force: bool = False,
    verify_hashes: bool = False,
) -> dict:
    if spec.count < 1:
        raise ValueError("A shard must contain at least one planned document.")
    root = Path(root)
    final = shard_dir(root, spec)
    existing = shard_marker(final)
    if existing and not force:
        if not marker_matches_spec(existing, spec):
            raise ValueError(f"{spec.name} already exists with different plan settings; use a new factory root.")
        return existing
    if final.exists():
        if not force:
            raise FileExistsError(
                f"{final} exists without a completion marker; inspect it, then rerun with --force"
            )
        shutil.rmtree(final)

    category = category_for(spec)
    check_space(root, spec.count, spec.category, min_free_bytes=min_free_bytes)
    staging = final.parent / f".{spec.name}.staging-{os.getpid()}"
    if staging.exists():
        shutil.rmtree(staging)
    docs = staging / "docs"
    docs.mkdir(parents=True)

    started = time.perf_counter()
    from build_corpus import Corpus

    corpus = Corpus(docs, seed=spec.seed, profile=f"shard:{spec.category}", write_gallery=False)
    _build(corpus, category, spec.count)
    corpus.write_manifest()
    manifest = _promote_manifest(docs, staging, spec)

    actual = len(manifest["files"])
    if actual != spec.count:
        shutil.rmtree(staging, ignore_errors=True)
        raise RuntimeError(
            f"{spec.name}: generator wrote {actual} files, the plan expected {spec.count}"
        )
    if verify_hashes:
        problems = verify_shard(staging, hashes=True)
        if problems:
            shutil.rmtree(staging, ignore_errors=True)
            raise RuntimeError("; ".join(problems[:5]))

    total_bytes = sum(entry["size"] for entry in manifest["files"])
    marker = {
        "factory": "ca-unpacker-synthetic-documents",
        "generator_version": GENERATOR_VERSION,
        "status": "complete",
        "shard": spec.name,
        "index": spec.index,
        "category": spec.category,
        "count": actual,
        "seed": spec.seed,
        "bytes": total_bytes,
        "manifest_sha256": _sha256(staging / "manifest.json"),
        "generated_at": _utc(),
        "duration_s": round(time.perf_counter() - started, 3),
        "path": spec.relative_dir(),
    }
    write_json(staging / MARKER_NAME, marker)
    os.replace(staging, final)
    return marker


def worker_job(job: tuple[str, ShardSpec, int]) -> dict:
    """One shard in a worker process; never raises, so a pool cannot die."""
    root, spec, min_free_bytes = job
    try:
        return {"ok": True, "marker": generate_shard(Path(root), spec, min_free_bytes=min_free_bytes)}
    except NotEnoughSpace as exc:
        # Running out of disk is a stop signal for the whole run, not a fault
        # of this shard: recording it as a failure would inflate the failure
        # count once per queued job and hide the real reason.
        return {"ok": False, "space": True, "shard": spec.name, "error": str(exc)}
    except Exception as exc:  # noqa: BLE001 - reported to the parent, not swallowed
        return {"ok": False, "shard": spec.name, "error": f"{type(exc).__name__}: {exc}"}


def pool_result_action(result: dict) -> str:
    """What the parent does with one worker result: "done", "failed" or "stop".

    Running out of disk is a stop signal for the whole batch; any other error
    belongs to one shard and must not end the run.
    """

    if result.get("space"):
        return "stop"
    return "done" if result.get("ok") else "failed"
