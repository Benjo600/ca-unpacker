"""Narrow, all-or-nothing support for flat bank exports, not general ledgers."""
from __future__ import annotations

import csv
import io
import re
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from apps.engine import csvio
from apps.engine.currency import detect_currency
from apps.engine.parse_budget import checkpoint
from apps.engine.parsers.bank.money import is_plausible_iso_date

_HEADER = ("date", "description", "debit", "credit", "balance")
_MONEY = re.compile(r"-?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]{1,2})?")


def _is_header(row) -> bool:
    return tuple(str(cell).strip().lower() for cell in row) == _HEADER


def looks_like_bank_table(samples: list, name: str) -> bool:
    if len(samples) != 1:
        return False
    sheet, matrix = samples[0]
    if not matrix or not _is_header(matrix[0]):
        return False
    label = re.sub(r"[^a-z0-9]+", " ", f"{name} {sheet or ''}".lower())
    if re.search(r"\b(?:invoices?|books|ledger|supplier|vendor|sales|purchase|bills?)\b", label):
        return False
    # Vault reads can have a generic filename. Never accept a generic ledger
    # on headings alone; require a bank label or a banking narration.
    return bool(re.search(r"\bbank\b", label)) or any(
        len(row) == 5 and re.match(r"^(?:upi|neft|imps|rtgs|atm|deposit|withdrawal)\b",
                                   str(row[1]).strip(), re.I)
        for row in matrix[1:]
    )


def _money(cell) -> Decimal | None:
    if cell is None or not str(cell).strip():
        return None
    text = str(cell).strip()
    if not _MONEY.fullmatch(text):
        raise ValueError
    amount = Decimal(text.replace(",", ""))
    # Leave room for paise within Excel's 15 significant digits.
    if abs(amount) >= 10**13:
        raise ValueError
    return amount


def _day(cell) -> str:
    if isinstance(cell, datetime):
        cell = cell.date()
    if isinstance(cell, date):
        iso = cell.isoformat()
    else:
        text = str(cell).strip()
        fmt = "%Y-%m-%d" if "-" in text else "%d/%m/%Y"
        iso = datetime.strptime(text, fmt).date().isoformat()
    if not is_plausible_iso_date(iso):
        raise ValueError
    return iso


@contextmanager
def _records(path: Path):
    if path.suffix.lower() == ".csv":
        text = csvio.decode(path)
        if not text:
            raise ValueError
        yield None, csv.reader(io.StringIO(text), delimiter=csvio.choose_delimiter(text), strict=True)
        return
    from openpyxl import load_workbook

    workbook = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        if len(workbook.worksheets) != 1:
            raise ValueError
        sheet = workbook.worksheets[0]
        sheet.reset_dimensions()  # Don't truncate at a stale Excel used-range hint.
        yield sheet.title, sheet.iter_rows(values_only=True)
    finally:
        workbook.close()


def parse_bank_table(path: Path, name: str, max_rows: int) -> dict:
    kind = path.suffix.lower()[1:]
    result = {
        "filename": name, "profile": "bank_table", "profile_label": "Bank table",
        "engine": kind, "input_type": kind, "parse_strategy": "statement_table",
        "opening_balance": None, "stated_closing": None, "rows": [],
        "currency": detect_currency("", metadata={"filename": name}),
        "warnings": [], "error": None,
    }
    rows = []
    line = 1
    try:
        with _records(path) as (sheet, records):
            if not _is_header(next(records, [])):
                raise ValueError
            for line, cells in enumerate(records, 2):
                checkpoint()
                if all(cell is None or str(cell).strip() == "" for cell in cells):
                    continue
                if len(rows) >= max_rows:
                    raise ValueError
                day, description, debit, credit, balance = cells
                if (not isinstance(description, str) or not description.strip()
                        or description.lstrip().startswith("=") or len(description) > 32767):
                    raise ValueError
                debit, credit, balance = map(_money, (debit, credit, balance))
                if (balance is None or bool(debit) == bool(credit)
                        or (debit or 0) < 0 or (credit or 0) < 0):
                    raise ValueError
                rows.append({
                    "date": _day(day), "description": description.strip(),
                    "debit": float(debit) if debit is not None else None,
                    "credit": float(credit) if credit is not None else None,
                    "balance": float(balance), "flags": [],
                    "source": f"{name} · {sheet or 'CSV'} row {line}",
                    "source_row": line, "source_sheet": sheet, "extraction_method": kind,
                })
        if not rows:
            raise ValueError
        if rows[-1]["date"] < rows[0]["date"]:
            rows.reverse()
            result["statement_order"] = "newest_first"
        # Never infer a missing movement, or publish the good prefix of a
        # malformed statement. Demand an exact running balance down to paise.
        for prev, row in zip(rows, rows[1:]):
            line = row["source_row"]
            running = Decimal(str(prev["balance"]))
            running += Decimal(str(row["credit"] or 0)) - Decimal(str(row["debit"] or 0))
            if row["date"] < prev["date"] or running != Decimal(str(row["balance"])):
                raise ValueError
    except (ValueError, csv.Error, OverflowError):
        result["reason"] = (
            f"Bank table near row {line}: check dates, description, debit/credit and running balance. "
            "No rows from this file were included."
        )
        result["warnings"] = [result["reason"]]
        return result
    result.update(rows=rows, candidate_count=len(rows))
    return result
