from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from apps.engine.clients import GSTIN_RE
from apps.engine.periods import normalize_period_label
from apps.engine.import_limits import ImportTooLarge, load_gstr_json
from apps.engine.validators.gstin import gstin_flags
from apps.engine.validators.hsn_rates import hsn_rate_flags
from apps.engine.validators.states import is_intra_utgst

GSTR_RETURN_KINDS = frozenset({"gstr_1", "gstr_2a", "gstr_2b", "gstr_3b"})

_SUP_3B = {
    "osup_det": "Outward taxable (other than zero rated)",
    "osup_zero": "Outward zero rated",
    "osup_nil_exmp": "Nil / exempt",
    "isup_rev": "Inward reverse charge",
    "osup_nongst": "Non-GST outward",
}


def parse_gstr_file(path: Path, kind: str, filename: str | None = None) -> dict:
    path = Path(path)
    name = filename or path.name
    try:
        payload = load_gstr_json(path)
    except ImportTooLarge as exc:
        return {"kind": kind, "rows": [], "error": str(exc)}
    except (OSError, TypeError, ValueError, RecursionError):
        return {"kind": kind, "rows": [], "error": "not valid JSON"}
    if not isinstance(payload, dict):
        return {"kind": kind, "rows": [], "error": "not valid JSON"}
    if kind == "gstr_2b":
        rows = _parse_2b(payload, name)
    elif kind == "gstr_2a":
        rows = _parse_2a(payload, name)
    elif kind == "gstr_1":
        rows = _parse_1(payload, name)
    elif kind == "gstr_3b":
        rows = _parse_3b(payload, name)
    else:
        # Anything else used to fall through to the 3B parser and come back as a
        # single blank "outward" row — a wrong answer that looked like a real
        # ₹0 return. Refuse it with a reason instead.
        return {
            "kind": kind,
            "rows": [],
            "error": f"{kind} is not a GSTR return this app can read",
        }
    data = payload.get("data")
    envelopes = (payload, data) if isinstance(data, dict) else (payload,)
    declared_gstins = [item["gstin"] for item in envelopes if item.get("gstin") is not None]
    declared_periods = [
        item[key]
        for item in envelopes
        for key in ("rtnprd", "fp", "ret_period")
        if item.get(key) is not None
    ]
    return {
        "kind": kind,
        "gstin": declared_gstins[0] if declared_gstins else None,
        "period": declared_periods[0] if declared_periods else None,
        "declared_gstins": declared_gstins,
        "declared_periods": declared_periods,
        "rows": rows,
    }


def _filing_month(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Invalid return month")
    value = value.strip()
    compact = re.fullmatch(r"([0-9]{2})([0-9]{4})", value)
    iso = re.fullmatch(r"([0-9]{4})-([0-9]{2})", value)
    if compact:
        value = f"{compact[1]}/{compact[2]}"
    elif iso:
        value = f"{iso[2]}/{iso[1]}"
    return normalize_period_label(value)


def gst_return_identity_issue(
    parsed: dict, client_gstin: str | None, period_label: str
) -> tuple[str, str] | None:
    """Validate the filing envelope, not the suppliers or dates of invoices."""
    expected_gstin = (client_gstin or "").strip().upper()
    if not GSTIN_RE.fullmatch(expected_gstin):
        return ("gstr_client_unconfigured", "Set this client's GSTIN before importing a GST return.")
    gstins = parsed.get("declared_gstins") or []
    periods = parsed.get("declared_periods") or []
    if not gstins or not periods:
        return ("gstr_identity_missing", "The GST return does not declare a GSTIN and filing month. Download the original portal JSON.")
    for gstin in gstins:
        if not isinstance(gstin, str) or not GSTIN_RE.fullmatch(gstin.strip().upper()):
            return ("gstr_identity_missing", "The GST return does not declare a valid GSTIN.")
        if gstin.strip().upper() != expected_gstin:
            # Both numbers, because the CA otherwise has to open the client
            # page to find out which one is which. Short enough for the review
            # sheet and the pre-flight drill-down, which cap at 160 characters.
            return (
                "gstr_wrong_client",
                f"The GST return is for {gstin.strip().upper()}, but this client's GSTIN "
                f"is {expected_gstin}. Check the file belongs to this client.",
            )
    try:
        expected_period = normalize_period_label(period_label)
        actual_periods = {_filing_month(value) for value in periods}
    except ValueError:
        return ("gstr_period_invalid", "The GST return or selected period does not declare a valid filing month.")
    if actual_periods != {expected_period}:
        return ("gstr_wrong_period", "The GST return filing month does not match this period.")
    return None


def _parse_2b(payload: dict, filename: str) -> list[dict]:
    docdata = _docdata_2b(payload)
    rows: list[dict] = []
    for pi, party in enumerate(_list(docdata.get("b2b"))):
        for ii, inv in enumerate(_party_docs(party, ("inv",))):
            rows.append(
                _invoice_row(
                    party,
                    inv,
                    document_type="B2B",
                    source=f"{filename}#2b.b2b[{pi}].inv[{ii}]",
                    supplier_gstin=party.get("ctin"),
                )
            )
    for pi, party in enumerate(_list(docdata.get("cdnr"))):
        for ii, note in enumerate(_party_docs(party, ("nt", "inv"))):
            rows.append(
                _invoice_row(
                    party,
                    note,
                    document_type=_cdn_type(note),
                    source=f"{filename}#2b.cdnr[{pi}].nt[{ii}]",
                    supplier_gstin=party.get("ctin"),
                )
            )
    return rows


def _parse_2a(payload: dict, filename: str) -> list[dict]:
    """GSTR-2A: the portal's inward list, before the supplier files their return.

    Its JSON keeps the parties at the top level (``b2b``, ``b2ba``, ``cdnr``,
    ``cdnra``) instead of inside ``docdata``, and a 2A file has no
    ``itcavl``; everything else is shaped like 2B, so the invoice row builder
    is shared. The rows are marked ``2A`` in their source so a pack can say
    where a number came from.
    """

    root = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if isinstance(root.get("docdata"), dict):
        root = root["docdata"]
    rows: list[dict] = []
    for pi, party in enumerate(_list(root.get("b2b"))):
        for ii, inv in enumerate(_party_docs(party, ("inv",))):
            rows.append(
                _invoice_row(
                    party,
                    inv,
                    document_type="B2B",
                    source=f"{filename}#2a.b2b[{pi}].inv[{ii}]",
                    supplier_gstin=party.get("ctin"),
                )
            )
    for pi, party in enumerate(_list(root.get("b2ba"))):
        for ii, inv in enumerate(_party_docs(party, ("inv",))):
            rows.append(
                _invoice_row(
                    party,
                    inv,
                    document_type="B2BA",
                    source=f"{filename}#2a.b2ba[{pi}].inv[{ii}]",
                    supplier_gstin=party.get("ctin"),
                )
            )
    for section in ("cdnr", "cdnra"):
        for pi, party in enumerate(_list(root.get(section))):
            for ii, note in enumerate(_party_docs(party, ("nt", "inv"))):
                rows.append(
                    _invoice_row(
                        party,
                        note,
                        document_type=_cdn_type(note),
                        source=f"{filename}#2a.{section}[{pi}].nt[{ii}]",
                        supplier_gstin=party.get("ctin"),
                    )
                )
    return rows


def _parse_1(payload: dict, filename: str) -> list[dict]:
    root = _gstr1_root(payload)
    filer_gstin = payload.get("gstin") or root.get("gstin")
    rows: list[dict] = []
    for section, dtype in (("b2b", "B2B"), ("b2ba", "B2BA")):
        for pi, party in enumerate(_list(root.get(section))):
            for ii, inv in enumerate(_party_docs(party, ("inv",))):
                rows.append(
                    _invoice_row(
                        party,
                        inv,
                        document_type=dtype,
                        source=f"{filename}#1.{section}[{pi}].inv[{ii}]",
                        supplier_gstin=filer_gstin,
                    )
                )
    for section in ("cdnr", "cdnra"):
        for pi, party in enumerate(_list(root.get(section))):
            for ii, note in enumerate(_party_docs(party, ("nt", "inv"))):
                rows.append(
                    _invoice_row(
                        party,
                        note,
                        document_type=_cdn_type(note),
                        source=f"{filename}#1.{section}[{pi}].nt[{ii}]",
                        supplier_gstin=filer_gstin,
                    )
                )
    hsn_block = root.get("hsn") if isinstance(root.get("hsn"), dict) else {}
    for i, item in enumerate(_list((hsn_block or {}).get("data"))):
        code = item.get("hsn_sc")
        taxes = _doc_taxes(item)
        rows.append(
            _base_row(
                gstin=payload.get("gstin") or root.get("gstin"),
                trade_name="HSN summary",
                invoice_number=code,
                invoice_date=None,
                invoice_value=item.get("val"),
                taxable=taxes["taxable"],
                igst=taxes["igst"],
                cgst=taxes["cgst"],
                sgst=taxes["sgst"],
                cess=taxes["cess"],
                itc_availability=None,
                document_type="HSN",
                hsn=code,
                source=f"{filename}#1.hsn[{i}]",
                flags=[],
            )
        )
    return rows


def _parse_3b(payload: dict, filename: str) -> list[dict]:
    rows: list[dict] = []
    details = payload.get("sup_details") if isinstance(payload.get("sup_details"), dict) else {}
    for key, label in _SUP_3B.items():
        block = details.get(key)
        if not isinstance(block, dict):
            continue
        rows.append(
            _summary_row(
                label,
                block.get("txval"),
                block.get("iamt"),
                block.get("camt"),
                block.get("samt"),
                block.get("csamt"),
                f"{filename}#3b.sup_details.{key}",
            )
        )
    itc_elg = payload.get("itc_elg") if isinstance(payload.get("itc_elg"), dict) else {}
    for i, item in enumerate(_list((itc_elg or {}).get("itc_avl"))):
        ty = item.get("ty")
        section = f"ITC available: {ty}" if ty else "ITC available"
        rows.append(
            _summary_row(
                section,
                item.get("txval"),
                item.get("iamt"),
                item.get("camt"),
                item.get("samt"),
                item.get("csamt"),
                f"{filename}#3b.itc_elg.itc_avl[{i}]",
            )
        )
    inward = payload.get("inward_sup") if isinstance(payload.get("inward_sup"), dict) else {}
    for i, item in enumerate(_list((inward or {}).get("isup_details"))):
        ty = item.get("ty")
        section = f"Inward supplies: {ty}" if ty else "Inward supplies"
        rows.append(
            _summary_row(
                section,
                _add(item.get("inter"), item.get("intra")),
                None,
                None,
                None,
                None,
                f"{filename}#3b.inward_sup.isup_details[{i}]",
            )
        )
    if not rows:
        rows.append(
            _summary_row(
                "GSTR-3B (empty outward block)",
                None,
                None,
                None,
                None,
                None,
                filename,
            )
        )
    return rows


def _docdata_2b(payload: dict) -> dict:
    data = payload.get("data") if isinstance(payload.get("data"), dict) else None
    if isinstance((data or {}).get("docdata"), dict):
        return data["docdata"]
    if isinstance(payload.get("docdata"), dict):
        return payload["docdata"]
    if data and ("b2b" in data or "cdnr" in data):
        return data
    if "b2b" in payload or "cdnr" in payload:
        return payload
    return {}


def _gstr1_root(payload: dict) -> dict:
    if any(key in payload for key in ("b2b", "b2ba", "cdnr", "cdnra", "hsn")):
        return payload
    data = payload.get("data")
    return data if isinstance(data, dict) else payload


def _invoice_row(
    party: dict,
    doc: dict,
    *,
    document_type: str,
    source: str,
    supplier_gstin: Any = None,
) -> dict:
    gstin = party.get("ctin") or doc.get("ctin")
    taxes = _doc_taxes(doc)
    intra_ut = is_intra_utgst(supplier_gstin or gstin, doc.get("pos"))
    flags = gstin_flags(gstin)
    if intra_ut:
        flags = flags + ["utgst"]
    return _base_row(
        gstin=gstin,
        trade_name=party.get("trdnm") or party.get("cname") or doc.get("trdnm"),
        invoice_number=doc.get("inum") or doc.get("ntnum") or doc.get("nt_num"),
        invoice_date=doc.get("idt") or doc.get("dt") or doc.get("nt_dt"),
        invoice_value=doc.get("val"),
        taxable=taxes["taxable"],
        igst=taxes["igst"],
        cgst=taxes["cgst"],
        sgst=taxes["sgst"],
        cess=taxes["cess"],
        itc_availability=doc.get("itcavl"),
        document_type=document_type,
        hsn=doc.get("hsn") or doc.get("hsn_sc"),
        source=source,
        flags=flags,
        intra_ut=intra_ut,
    )


def _base_row(
    *,
    gstin: Any,
    trade_name: Any,
    invoice_number: Any,
    invoice_date: Any,
    invoice_value: Any,
    taxable: Any,
    igst: Any,
    cgst: Any,
    sgst: Any,
    cess: Any,
    itc_availability: Any,
    document_type: str,
    hsn: Any,
    source: str,
    flags: list[str],
    intra_ut: bool = False,
) -> dict:
    flags = list(flags)
    # Advisory only: a rate that does not match the code's usual rate.
    flags.extend(hsn_rate_flags(hsn, taxable=taxable, tax=_add(_add(igst, cgst), sgst)))
    date_text = str(invoice_date or "").strip() or None
    return {
        "gstin": gstin,
        "trade_name": trade_name,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        # Additive normalised date (GSTN prints dd-mm-yyyy): downstream code
        # can sort/compare without re-parsing, and the printed value is kept.
        "invoice_date_iso": _normalize_gstn_date(date_text),
        "invoice_value": invoice_value,
        "taxable": taxable,
        "igst": igst,
        "cgst": cgst,
        "sgst": sgst,
        "cess": cess,
        "itc_availability": itc_availability,
        "document_type": document_type,
        "hsn": hsn,
        # The portal's JSON folds UTGST into the SGST bucket, so the money stays
        # in "sgst" and only the label changes. Nothing else is renamed.
        "intra_ut": intra_ut,
        "second_tax_label": "UTGST" if intra_ut else "SGST",
        "source": source,
        "flags": flags,
        "match_status": "",
        "books_ref": "",
    }


def _normalize_gstn_date(value: str | None) -> str | None:
    """ISO (yyyy-mm-dd) form of a GSTN portal date, or None."""
    if not value:
        return None
    text = str(value).strip()
    match = re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", text)
    if match:
        day, month, year = (int(part) for part in match.groups())
        if 1 <= month <= 12 and 1 <= day <= 31 and 1990 <= year <= 2100:
            return f"{year:04d}-{month:02d}-{day:02d}"
        return None
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return text
    return None


def _summary_row(section: str, taxable: Any, igst: Any, cgst: Any, sgst: Any, cess: Any, source: str) -> dict:
    return {
        "section": section,
        "taxable": taxable,
        "igst": igst,
        "cgst": cgst,
        "sgst": sgst,
        "cess": cess,
        "source": source,
        "flags": [],
    }


def _doc_taxes(doc: dict) -> dict[str, Any]:
    items = doc.get("itms") if doc.get("itms") else doc.get("items")
    summed = _sum_items(items) if items else {}
    if items:
        return {
            "taxable": _first(doc.get("txval"), summed.get("txval")),
            "igst": _first(summed.get("iamt"), doc.get("iamt")),
            "cgst": _first(summed.get("camt"), doc.get("camt")),
            "sgst": _first(summed.get("samt"), doc.get("samt")),
            "cess": _first(summed.get("csamt"), doc.get("csamt")),
        }
    return {
        "taxable": doc.get("txval"),
        "igst": doc.get("iamt"),
        "cgst": doc.get("camt"),
        "sgst": doc.get("samt"),
        "cess": doc.get("csamt"),
    }


def _sum_items(items: Any) -> dict[str, Any]:
    totals = {"txval": None, "iamt": None, "camt": None, "samt": None, "csamt": None}
    for item in _list(items):
        det = item.get("itm_det") if isinstance(item.get("itm_det"), dict) else item
        for key in totals:
            totals[key] = _add(totals[key], det.get(key))
    return totals


def _cdn_type(doc: dict) -> str:
    ntty = str(doc.get("ntty") or "").strip().upper()
    if ntty in {"D", "DN", "DEBIT", "DB"}:
        return "DN"
    if ntty:
        return "CDN"
    return "CDN"


def _party_docs(party: dict, keys: tuple[str, ...]) -> list[dict]:
    docs: list[dict] = []
    for key in keys:
        docs.extend(_list(party.get(key)))
    if docs:
        return docs
    if any(party.get(key) for key in ("inum", "ntnum", "nt_num")):
        return [party]
    return []


def _list(value: Any) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]


def _first(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _add(left: Any, right: Any) -> Any:
    a = _num(left)
    b = _num(right)
    if a is None:
        return b
    if b is None:
        return a
    return a + b


def _num(value: Any) -> int | float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if not text:
            return None
        try:
            return float(text) if "." in text else int(text)
        except ValueError:
            return None
    return None
