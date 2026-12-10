from __future__ import annotations

import re
from math import isfinite
import zipfile
from pathlib import Path
from xml.etree.ElementTree import Element, ParseError

from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException

from apps.engine.archives import open_bounded_zip
from apps.engine.validators.gstin import gstin_flags, pos_state_code
from apps.engine.validators.hsn_rates import hsn_rate_flags

_PURCHASE = frozenset({"purchase", "purch", "debit note", "debitnote", "dn"})
_SALES = frozenset({"sales", "sale", "credit note", "creditnote", "cn"})

# Ledger name → GST tax head. Cess is checked first in _tax_head, then these in order.
_TAX_LEDGERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("igst", ("igst", "integrated tax")),
    ("cgst", ("cgst", "central tax")),
    ("sgst", ("sgst", "utgst", "state tax", "union territory tax")),
)
_LEDGER_TAGS = frozenset({"ALLLEDGERENTRIES.LIST", "LEDGERENTRIES.LIST"})
_MAX_XML_BYTES = 64 * 1024 * 1024
_MAX_ZIP_ENTRIES = 2000
_UNSAFE_XML = "Tally XML may not contain document type declarations or entities."
_RATE_IN_NAME = re.compile(r"@\s*(\d+(?:\.\d+)?)\s*%")


def parse_tally_file(path: Path, filename: str | None = None) -> dict:
    """Parse a Tally XML / TXT / ZIP export. Never talks to TallyPrime or ODBC."""
    name = filename or Path(path).name
    try:
        path = Path(path)
        if path.suffix.lower() == ".zip":
            return _parse_zip(path, name)
        with path.open("rb") as handle:
            raw = handle.read(_MAX_XML_BYTES + 1)
        if len(raw) > _MAX_XML_BYTES:
            return {"rows": [], "error": "Tally XML exceeds the import size limit."}
    except Exception as exc:
        return {"rows": [], "error": str(exc)}
    return _rows_from_bytes(raw, name)


def _parse_zip(path: Path, name: str) -> dict:
    try:
        with open_bounded_zip(path) as archive:
            rows: list[dict] = []
            remaining = _MAX_XML_BYTES
            entries = archive.infolist()
            if len(entries) > _MAX_ZIP_ENTRIES:
                return {"rows": [], "error": "Tally ZIP contains too many entries."}
            for inner in entries:
                if inner.is_dir() or not inner.filename.lower().endswith((".xml", ".txt")):
                    continue
                if inner.file_size > remaining:
                    return {"rows": [], "error": "Tally ZIP exceeds the expanded import size limit."}
                try:
                    with archive.open(inner) as handle:
                        raw = handle.read(remaining + 1)
                except (OSError, ValueError, RuntimeError, zipfile.BadZipFile):
                    continue
                remaining -= len(raw)
                if remaining < 0:
                    return {"rows": [], "error": "Tally ZIP exceeds the expanded import size limit."}
                source = f"{name}:{Path(inner.filename).name}"
                parsed = _rows_from_bytes(raw, source)
                if parsed.get("error") == _UNSAFE_XML:
                    return parsed
                rows.extend(parsed.get("rows") or [])
            return {"rows": rows}
    except Exception as exc:
        return {"rows": [], "error": str(exc)}


def _rows_from_bytes(raw: bytes, source: str) -> dict:
    if not raw or not raw.strip():
        return {"rows": [], "error": "empty"}
    try:
        return {"rows": _parse_xml(raw, source)}
    except DefusedXmlException:
        return {"rows": [], "error": _UNSAFE_XML}
    except Exception as exc:
        return {"rows": [], "error": str(exc)}


def _parse_xml(raw: bytes, source: str) -> list[dict]:
    try:
        root = fromstring(raw, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except ParseError:
        return []
    rows = []
    voucher_index = 0
    for voucher in root.iter():
        tag = voucher.tag.split("}")[-1].upper()
        if tag != "VOUCHER":
            continue
        voucher_index += 1
        vtype = voucher.attrib.get("VCHTYPE") or _child(voucher, "VOUCHERTYPENAME")
        voucher_number = _child(voucher, "VOUCHERNUMBER")
        invoice_number = (
            _child(voucher, "REFERENCE")
            or _child(voucher, "BASICINVOICENUMBER")
            or voucher_number
        )
        party_name = _child(voucher, "PARTYLEDGERNAME") or _child(voucher, "PARTYNAME")
        gstin = _child(voucher, "PARTYGSTIN") or _child(voucher, "GSTIN")
        date = _pretty_date(_child(voucher, "DATE"))
        register = _register(vtype)
        if register in {"purchase", "sales"}:
            amount_signed = _invoice_voucher_total(voucher, party_name)
        else:
            amount_signed = _amount_signed(_child(voucher, "AMOUNT") or _deep(voucher, "AMOUNT"))
        amount = abs(amount_signed) if amount_signed is not None else None
        hsn = _child(voucher, "HSNCODE") or _child(voucher, "HSN") or _deep(voucher, "HSNCODE")
        taxable = _amount(
            _child(voucher, "TAXABLEVALUE")
            or _child(voucher, "ASSESSABLEVALUE")
            or _deep(voucher, "TAXABLEVALUE")
        )
        tax = _amount(
            _child(voucher, "TAXAMOUNT")
            or _child(voucher, "VCHTAXAMOUNT")
            or _deep(voucher, "TAXAMOUNT")
        )
        flags = gstin_flags(gstin) if gstin else []
        if register in {"purchase", "sales"} and amount_signed is None:
            flags.append("voucher_total_unverified")
        # Advisory only: a rate that does not match the code's usual rate.
        flags.extend(hsn_rate_flags(hsn, taxable=taxable, tax=tax))
        split = _tax_split(voucher)
        place_of_supply = (
            _child(voucher, "PLACEOFSUPPLY")
            or _child(voucher, "PLACEOFSUPPLYNAME")
            or _child(voucher, "PLACEOFSUPPLYCODE")
        )
        cash_signal = _review_cash_deposit(voucher, vtype)
        rows.append(
            {
                "register": register,
                **({"review_cash_deposit": cash_signal, "review_source": f"{source}#voucher{voucher_index}"} if cash_signal else {}),
                "supplier_name": party_name,
                "party_name": party_name,
                "supplier_gstin": gstin,
                "gstin": gstin,
                "invoice_number": invoice_number,
                "invoice_date": date,
                "taxable_value": taxable,
                "tax": tax,
                "invoice_value": amount,
                "hsn": hsn,
                "flags": flags,
                "source": source,
                "voucher_type": vtype,
                "voucher_number": voucher_number,
                "date": date,
                "amount": amount,
                "igst": split["igst"],
                "cgst": split["cgst"],
                "sgst": split["sgst"],
                "cess": split["cess"],
                "tax_rate": split["tax_rate"],
                "place_of_supply": place_of_supply,
                "place_of_supply_state": pos_state_code(place_of_supply),
                "document_type": _document_type(vtype),
                "amount_signed": amount_signed,
                "direction": _direction_from_sign(amount_signed),
            }
        )
    return rows


def _invoice_voucher_total(voucher: Element, party_name: str | None) -> float | None:
    """Read the gross from the voucher itself or its one verified party ledger."""
    total = _amount_signed(_child(voucher, "AMOUNT"))
    if total is not None and isfinite(total):
        return total

    party = " ".join((party_name or "").split()).casefold()
    totals = []
    for entry in voucher:
        if entry.tag.split("}")[-1].upper() not in _LEDGER_TAGS:
            continue
        name = " ".join((_child(entry, "LEDGERNAME") or "").split()).casefold()
        marker = (_child(entry, "ISPARTYLEDGER") or "").casefold()
        indicated_party = marker in {"yes", "true", "1"}
        named_party = party and name == party and marker not in {"no", "false", "0"}
        if indicated_party or named_party:
            totals.append(_amount_signed(_child(entry, "AMOUNT")))
    if len(totals) == 1 and totals[0] is not None and isfinite(totals[0]):
        return totals[0]
    # Expense, inventory and tax ledger entries do not prove the gross.
    return None


def _review_cash_deposit(voucher: Element, voucher_type: str | None) -> dict | None:
    """Identify a narrowly supported cash-to-bank voucher, not cash income."""
    if str(voucher_type or "").strip().casefold() != "contra":
        return None
    narration = _child(voucher, "NARRATION") or ""
    if not re.search(r"\bcash\s+(?:deposit(?:ed)?|paid in)\b", narration, re.I):
        return None
    if re.search(r"\b(?:revers(?:ed|al)|withdraw(?:al|n)?|refund)\b", narration, re.I):
        return None
    currency = (
        _child(voucher, "CURRENCYNAME") or _child(voucher, "VOUCHERCURRENCY") or ""
    ).strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        return None
    entries = []
    for entry in voucher:
        if entry.tag.split("}")[-1].upper() not in _LEDGER_TAGS:
            continue
        name = (_child(entry, "LEDGERNAME") or "").strip()
        amount = _amount_signed(_child(entry, "AMOUNT"))
        entries.append((name, amount))
    if len(entries) != 2 or any(amount is None or not amount or not isfinite(amount) for _, amount in entries):
        return None
    cash = [entry for entry in entries if entry[0].casefold() in {"cash", "cash in hand", "cash-in-hand"}]
    if len(cash) != 1:
        return None
    bank = next(entry for entry in entries if entry != cash[0])
    match = re.search(r"(?<!\d)\d{8,20}(?!\d)", bank[0])
    if not match or not re.search(r"\b(?:bank|a/c|account)\b", bank[0], re.I):
        return None
    if abs(cash[0][1] + bank[1]) > 0.005:
        return None
    return {"account": match.group(0), "currency": currency, "amount": abs(bank[1])}


def _direction_from_sign(amount_signed: float | None) -> str | None:
    """Tally convention: a negative party amount is a credit."""
    if amount_signed is None or amount_signed == 0:
        return None
    return "cr" if amount_signed < 0 else "dr"


def _register(vtype: str | None) -> str:
    text = " ".join((vtype or "").strip().lower().split())
    compact = text.replace(" ", "")
    first = text.split(" ", 1)[0] if text else ""
    if text in _PURCHASE or compact in _PURCHASE or first in {"purchase", "purch"}:
        return "purchase"
    if text in _SALES or compact in _SALES or first in {"sales", "sale"}:
        return "sales"
    return "other"


def _tax_split(voucher: Element) -> dict:
    """Read the GST split off a voucher, from ledger entries or explicit voucher tags.

    Returns cgst/sgst/igst/cess (None when the voucher carries no such amount) and a
    tax_rate only when the export states one. Nothing is inferred here.
    """
    split: dict[str, float | None] = {"igst": None, "cgst": None, "sgst": None, "cess": None}
    ledger_rates: dict[str, float] = {}
    for entry in voucher.iter():
        if entry.tag.split("}")[-1].upper() not in _LEDGER_TAGS:
            continue
        name = _child(entry, "LEDGERNAME") or ""
        amount = _amount(_child(entry, "AMOUNT"))
        if amount is None:
            continue
        head = _tax_head(name)
        if head is None:
            continue
        split[head] = round((split[head] or 0.0) + amount, 2)
        rate = _rate_from_name(name)
        if rate is not None and head != "cess":
            ledger_rates[head] = max(ledger_rates.get(head, 0.0), rate)
    # A voucher-level tag (some exports write only these) overrides the ledger scan.
    for head, tags in (
        ("igst", ("IGSTAMOUNT", "IGST")),
        ("cgst", ("CGSTAMOUNT", "CGST")),
        ("sgst", ("SGSTAMOUNT", "SGST", "UTGSTAMOUNT", "UTGST")),
        ("cess", ("CESSAMOUNT", "CESS")),
    ):
        for tag in tags:
            value = _amount(_child(voucher, tag))
            if value is not None:
                split[head] = value
                break
    split["tax_rate"] = _voucher_rate(voucher, ledger_rates)
    return split


def _tax_head(name: str) -> str | None:
    lowered = " ".join((name or "").lower().split())
    if not lowered:
        return None
    if "cess" in lowered:
        return "cess"
    for head, needles in _TAX_LEDGERS:
        if any(needle in lowered for needle in needles):
            return head
    return None


def _rate_from_name(name: str) -> float | None:
    match = _RATE_IN_NAME.search(name or "")
    if not match:
        return None
    try:
        return float(match.group(1))
    except ValueError:
        return None


def _voucher_rate(voucher: Element, ledger_rates: dict[str, float]) -> float | None:
    stated = _amount(_child(voucher, "RATE") or _child(voucher, "TAXRATE"))
    if stated is not None:
        return stated
    if "igst" in ledger_rates:
        return round(ledger_rates["igst"], 2)
    if "cgst" in ledger_rates or "sgst" in ledger_rates:
        # Tally prints the two halves separately ("Output CGST @ 9%" + "SGST @ 9%").
        return round(ledger_rates.get("cgst", 0.0) + ledger_rates.get("sgst", 0.0), 2)
    return None


def _document_type(vtype: str | None) -> str:
    text = " ".join((vtype or "").strip().lower().split())
    if "credit note" in text or text in {"cn", "cr"}:
        return "CR"
    if "debit note" in text or text in {"dn", "dr"}:
        return "DR"
    return "INV"


def _child(node: Element, name: str) -> str | None:
    want = name.upper()
    for child in node:
        if child.tag.split("}")[-1].upper() == want and child.text:
            return child.text.strip()
    return None


def _deep(node: Element, name: str) -> str | None:
    want = name.upper()
    for child in node.iter():
        if child is node:
            continue
        if child.tag.split("}")[-1].upper() == want and child.text and child.text.strip():
            return child.text.strip()
    return None


def _pretty_date(raw: str | None) -> str | None:
    if not raw:
        return None
    if len(raw) == 8 and raw.isdigit():
        return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"
    return raw


def _amount(raw: str | None) -> float | None:
    if not raw:
        return None
    try:
        return abs(float(raw.replace(",", "")))
    except ValueError:
        return None


def _amount_signed(raw: str | None) -> float | None:
    """Tally's printed sign, preserved: magnitude only ever loses direction."""
    if not raw:
        return None
    try:
        return float(raw.replace(",", ""))
    except ValueError:
        return None
