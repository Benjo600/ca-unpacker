"""Folder health: how the documents in one folder fit together.

Runs after the inventory (``canonical.plan_folder``) and answers the questions a
CA would ask of a client folder before touching a number: which documents belong
to the same account or party, what the arithmetic says, what contradicts itself
and what is simply missing.  Every conclusion carries its evidence; nothing is
corrected silently.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from apps.engine import packs as packs_module
from apps.engine import tax_rules
from apps.engine.canonical import FileItem, FolderPlan, plan_folder
from apps.engine.pack.formatting import plural
from apps.engine.parsers.bank.parser import parse_bank_statement
from apps.engine.parsers.gstr import parse_gstr_file
from apps.engine.parsers.invoice import parse_invoice_file

GSTR_KINDS = ("gstr_1", "gstr_2b", "gstr_3b")
DOC_LABELS = {
    "bank": "bank statement",
    "invoice": "invoices",
    "gstr_1": "GSTR-1",
    "gstr_2b": "GSTR-2B",
    "gstr_3b": "GSTR-3B",
    "books": "books export (Tally/Zoho/SAP)",
}
CASH_WORDS = ("cash", "atm", "self", "wdl", "withdrawal by")

#: The only answers the rule packs understand, and their allowed values.
_ANSWER_CHOICES = {
    "scheme": ("regular", "composition"),
    "entity": ("proprietor", "company"),
}
_BOOL_ANSWERS = ("cash",)


def sanitize_answers(answers: object) -> dict:
    """Keep only known CA answers with valid values; drop the rest.

    Answers can arrive from saved client profiles or directly over the bridge,
    so they may carry unknown keys, non-finite numbers or wrong types.  The
    rule packs only read these three answers; anything else is ignored so a
    malformed saved answer can never change a pack or break JSON output.
    """
    if not isinstance(answers, dict):
        return {}
    clean: dict = {}
    for key, allowed in _ANSWER_CHOICES.items():
        value = answers.get(key)
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in allowed:
                clean[key] = normalized
    for key in _BOOL_ANSWERS:
        value = answers.get(key)
        if isinstance(value, bool):
            clean[key] = value
    return clean


@dataclass
class Finding:
    code: str
    severity: str  # high | medium | low | info
    title: str
    detail: str
    evidence: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity,
            "title": self.title,
            "detail": self.detail,
            "evidence": self.evidence,
        }


def _money(value) -> float:
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _tax_amount(record: dict) -> float | None:
    """Total tax printed on the invoice, or None when the document does not say."""
    total = record.get("tax")
    if total is not None:
        return _money(total)
    parts = [record.get(key) for key in ("cgst", "sgst", "igst", "cess")]
    printed = [part for part in parts if part is not None]
    if not printed:
        return None
    return sum(_money(part) for part in printed)


def _month(value: str | None) -> str | None:
    if not value:
        return None
    text = str(value)
    if len(text) >= 7 and text[4] == "-":
        return text[:7]
    return None


def _parse_bank(item: FileItem) -> dict | None:
    try:
        parsed = parse_bank_statement(item.path, item.path.name)
    except Exception as exc:
        return {"error": f"{type(exc).__name__}: {exc}", "item": item}
    return {
        "item": item,
        "account": parsed.get("account_number"),
        "ifsc": parsed.get("ifsc"),
        "opening": parsed.get("opening_balance"),
        "closing": parsed.get("stated_closing"),
        "rows": parsed.get("rows") or [],
        "warnings": parsed.get("warnings") or [],
    }


def _parse_invoices(item: FileItem) -> list[dict]:
    try:
        parsed = parse_invoice_file(item.path, item.path.name)
    except Exception:
        return []
    records = parsed.get("rows") or []
    by_record: dict[int, list[str]] = {}
    for line in parsed.get("line_items") or []:
        index = line.get("record_index")
        if index is None:
            continue
        if line.get("description"):
            by_record.setdefault(int(index), []).append(str(line["description"]))
    for position, record in enumerate(records, start=1):
        index = record.get("record_index", position)
        record["_descriptions"] = by_record.get(int(index), [])
        record["_item"] = item
    return records


def _parse_gstr(item: FileItem) -> list[dict]:
    try:
        parsed = parse_gstr_file(item.path, item.kind, item.path.name)
    except Exception:
        return []
    return parsed.get("rows") or []


def _check_balance_chain(banks: list[dict], pack) -> list[Finding]:
    findings: list[Finding] = []
    for bank in banks:
        if bank.get("error"):
            continue
        opening = _money(bank.get("opening"))
        closing = _money(bank.get("closing"))
        all_rows = bank.get("rows") or []
        # Rows the reader filled in from the balance gap are the very thing this
        # check is meant to test, so counting them would prove nothing.
        rows = [
            row
            for row in all_rows
            if "inferred_from_balance" not in (row.get("flags") or [])
        ]
        credits = sum(_money(row.get("credit")) for row in rows)
        debits = sum(_money(row.get("debit")) for row in rows)
        if opening and closing:
            computed = opening + credits - debits
            if abs(computed - closing) > pack.amount_tolerance:
                inferred = len(all_rows) - len(rows)
                note = ""
                if inferred:
                    note = (
                        " The reading of this statement includes "
                        f"{plural(inferred, 'entry', 'entries')} filled in from the balance gap; "
                        "the sum above counts only printed entries."
                    )
                findings.append(
                    Finding(
                        code="balance_chain",
                        severity="high",
                        title=f"Statement does not add up: {bank['item'].path.name}",
                        detail=(
                            f"Opening ₹{opening:,.2f} plus credits ₹{credits:,.2f} minus debits "
                            f"₹{debits:,.2f} gives ₹{computed:,.2f}, but the statement states "
                            f"₹{closing:,.2f} — a difference of ₹{abs(computed - closing):,.2f}."
                            + note
                        ),
                        evidence=[{"file": str(bank["item"].path), "code": "balance_chain"}],
                    )
                )
    # Two statements of the same account must meet at the boundary.
    by_account: dict[str, list[dict]] = {}
    for bank in banks:
        if bank.get("error") or not bank.get("account"):
            continue
        by_account.setdefault(str(bank["account"]), []).append(bank)
    for account, group in by_account.items():
        if len(group) < 2:
            continue
        ordered = sorted(
            group,
            key=lambda bank: min(
                (_month(row.get("date")) or "9999-99" for row in bank.get("rows") or []),
                default="9999-99",
            ),
        )
        for earlier, later in zip(ordered, ordered[1:]):
            if earlier.get("closing") and later.get("opening"):
                gap = abs(_money(earlier["closing"]) - _money(later["opening"]))
                if gap > pack.amount_tolerance:
                    findings.append(
                        Finding(
                            code="statement_gap",
                            severity="high",
                            title=f"Two statements of account {account} do not meet",
                            detail=(
                                f"{earlier['item'].path.name} closes at ₹{_money(earlier['closing']):,.2f} "
                                f"but {later['item'].path.name} opens at ₹{_money(later['opening']):,.2f} "
                                f"— ₹{gap:,.2f} is unexplained, so a statement is probably missing."
                            ),
                            evidence=[
                                {"file": str(earlier["item"].path), "code": "closing"},
                                {"file": str(later["item"].path), "code": "opening"},
                            ],
                        )
                    )
    return findings


def _check_payment_matches(invoices: list[dict], banks: list[dict], pack) -> tuple[list[dict], list[Finding]]:
    links: list[dict] = []
    findings: list[Finding] = []
    debits: list[tuple[date, float, str, str]] = []
    for bank in banks:
        if bank.get("error"):
            continue
        for row in bank.get("rows") or []:
            # Only a printed debit can prove a payment; a line the reader filled
            # in from the balance gap cannot be offered as evidence.
            if "inferred_from_balance" in (row.get("flags") or []):
                continue
            amount = _money(row.get("debit"))
            when = row.get("date")
            if not amount or not when:
                continue
            try:
                day = date.fromisoformat(str(when))
            except ValueError:
                continue
            debits.append((day, amount, str(row.get("description") or ""), str(bank["item"].path)))
    if not debits:
        return links, findings
    for record in invoices:
        value = _money(record.get("invoice_value"))
        when = record.get("invoice_date")
        if not value or not when:
            continue
        try:
            issued = date.fromisoformat(str(when)[:10])
        except ValueError:
            continue
        match = next(
            (
                debit
                for debit in debits
                if abs(debit[1] - value) <= pack.amount_tolerance
                and 0 <= (debit[0] - issued).days <= pack.date_window_days
            ),
            None,
        )
        number = record.get("invoice_number") or record.get("_item").path.name
        if match:
            links.append(
                {
                    "kind": "invoice_paid",
                    "from": str(record["_item"].path),
                    "to": match[3],
                    "reason": (
                        f"invoice {number} for ₹{value:,.2f} matches a debit of ₹{match[1]:,.2f} "
                        f"on {match[0].isoformat()}"
                    ),
                    "confidence": "strong",
                }
            )
        else:
            findings.append(
                Finding(
                    code="unpaid_invoice",
                    severity="low",
                    title=f"No bank payment found for invoice {number}",
                    detail=(
                        f"₹{value:,.2f} dated {issued.isoformat()} has no debit within "
                        f"₹{pack.amount_tolerance:,.0f} in the {pack.date_window_days}-day window."
                    ),
                    evidence=[{"file": str(record["_item"].path), "code": "unpaid_invoice"}],
                )
            )
    return links, findings


def _check_invoice_conflicts(invoices: list[dict]) -> list[Finding]:
    seen: dict[tuple[str, str], list[dict]] = {}
    for record in invoices:
        number = str(record.get("invoice_number") or "").strip().upper()
        gstin = str(record.get("supplier_gstin") or "").strip().upper()
        if not number:
            continue
        seen.setdefault((gstin, number), []).append(record)
    findings: list[Finding] = []
    for (gstin, number), group in seen.items():
        values = {round(_money(record.get("invoice_value")), 2) for record in group}
        if len(values) > 1:
            files = sorted({str(record["_item"].path) for record in group})
            findings.append(
                Finding(
                    code="invoice_conflict",
                    severity="high",
                    title=f"Invoice {number} appears with different values",
                    detail=(
                        f"The same invoice number from {gstin or 'an unread supplier'} is recorded as "
                        + ", ".join(f"₹{value:,.2f}" for value in sorted(values))
                        + ". One of them is wrong or is a duplicate with a typo."
                    ),
                    evidence=[{"file": path, "code": "invoice_conflict"} for path in files],
                )
            )
    return findings


def _check_gstr(invoices: list[dict], gstr2b: list[dict], pack) -> tuple[list[dict], list[Finding]]:
    links: list[dict] = []
    findings: list[Finding] = []
    if not gstr2b:
        return links, findings
    portal_by_gstin: dict[str, float] = {}
    portal_numbers: set[tuple[str, str]] = set()
    for row in gstr2b:
        gstin = str(row.get("supplier_gstin") or row.get("gstin") or "").upper()
        if gstin:
            portal_by_gstin[gstin] = portal_by_gstin.get(gstin, 0.0) + _money(
                row.get("invoice_value") or row.get("taxable_value")
            )
        number = str(row.get("invoice_number") or "").upper()
        if gstin and number:
            portal_numbers.add((gstin, number))

    for record in invoices:
        gstin = str(record.get("supplier_gstin") or "").upper()
        number = str(record.get("invoice_number") or "").upper()
        if not gstin or not number:
            continue
        if (gstin, number) in portal_numbers:
            links.append(
                {
                    "kind": "invoice_in_2b",
                    "from": str(record["_item"].path),
                    "to": "GSTR-2B",
                    "reason": f"invoice {number} of {gstin} is reported in 2B",
                    "confidence": "strong",
                }
            )
        elif gstin in portal_by_gstin:
            findings.append(
                Finding(
                    code="invoice_not_in_2b",
                    severity="medium",
                    title=f"Invoice {number} is not in the 2B return",
                    detail=(
                        f"{gstin} is in 2B but this invoice number is not: either the supplier has "
                        "not uploaded it, or the number was read wrongly."
                    ),
                    evidence=[{"file": str(record["_item"].path), "code": "invoice_not_in_2b"}],
                )
            )
        else:
            findings.append(
                Finding(
                    code="supplier_not_in_2b",
                    severity="medium",
                    title=f"Supplier {gstin} does not appear in the 2B return",
                    detail=(
                        f"Invoice {number} claims {gstin}, which is absent from 2B: the supplier may "
                        "be unregistered, or the tax number may be wrong."
                    ),
                    evidence=[{"file": str(record["_item"].path), "code": "supplier_not_in_2b"}],
                )
            )

    book_by_gstin: dict[str, float] = {}
    for record in invoices:
        gstin = str(record.get("supplier_gstin") or "").upper()
        if gstin:
            book_by_gstin[gstin] = book_by_gstin.get(gstin, 0.0) + _money(record.get("invoice_value"))
    for gstin, portal_total in portal_by_gstin.items():
        books_total = book_by_gstin.get(gstin)
        if books_total is None:
            continue
        if abs(books_total - portal_total) > pack.materiality:
            findings.append(
                Finding(
                    code="gstr_total_mismatch",
                    severity="high",
                    title=f"2B and the invoices disagree for {gstin}",
                    detail=(
                        f"2B reports ₹{portal_total:,.2f}; the invoices in this folder total "
                        f"₹{books_total:,.2f} — a difference of ₹{abs(books_total - portal_total):,.2f}."
                    ),
                    evidence=[{"file": "GSTR-2B", "code": "gstr_total_mismatch"}],
                )
            )
    return links, findings


def _months_present(banks: list[dict], invoices: list[dict], gstr_files: list[dict]) -> set[str]:
    months: set[str] = set()
    for bank in banks:
        for row in bank.get("rows") or []:
            month = _month(row.get("date"))
            if month:
                months.add(month)
    for record in invoices:
        month = _month(record.get("invoice_date"))
        if month:
            months.add(month)
    for entry in gstr_files:
        month = _month(entry.get("period"))
        if month:
            months.add(month)
    return months


def _check_coverage(plan: FolderPlan, pack, months: set[str]) -> tuple[list[Finding], list[dict]]:
    findings: list[Finding] = []
    missing: list[dict] = []
    present = set(plan.by_kind())
    for required in pack.required_documents:
        if required in present:
            continue
        missing.append(
            {
                "document": DOC_LABELS.get(required, required),
                "why": f"the '{pack.label}' pack expects it",
            }
        )
    for month in sorted(months):
        for required in pack.required_documents:
            if required in present:
                continue
            findings.append(
                Finding(
                    code="missing_document",
                    severity="medium" if required in {"gstr_3b", "gstr_2b"} else "low",
                    title=f"{DOC_LABELS.get(required, required)} missing for {month}",
                    detail=(
                        f"The folder holds no {DOC_LABELS.get(required, required)} "
                        f"for {month}."
                    ),
                    evidence=[{"period": month, "code": "missing_document"}],
                )
            )
    return findings, missing


def _facts(plan: FolderPlan, invoices: list[dict], banks: list[dict], gstr_rows: dict) -> dict:
    names = sorted(
        {
            str(record.get("supplier_name"))
            for record in invoices
            if record.get("supplier_name")
        }
    )
    invoice_total = sum(_money(record.get("invoice_value")) for record in invoices)
    taxes = [_tax_amount(record) for record in invoices]
    with_tax = sum(1 for tax in taxes if tax is not None and tax > 0)
    # Only an invoice that plainly charges no tax hints at composition.  One
    # whose tax line could not be read says nothing either way.
    without_tax = sum(1 for tax in taxes if tax == 0)
    hsn = sum(1 for record in invoices if record.get("hsn") and str(record["hsn"])[:2] != "99")
    sac = sum(1 for record in invoices if record.get("hsn") and str(record["hsn"])[:2] == "99")
    bank_rows = sum(len(bank.get("rows") or []) for bank in banks)
    cash_rows = sum(
        1
        for bank in banks
        for row in bank.get("rows") or []
        if any(word in str(row.get("description") or "").lower() for word in CASH_WORDS)
    )
    states = {
        str(row.get("place_of_supply"))
        for rows in gstr_rows.values()
        for row in rows
        if row.get("place_of_supply")
    }
    gstins = {
        str(record.get("supplier_gstin")).upper()
        for record in invoices
        if record.get("supplier_gstin")
    }
    supplier_totals: dict[str, float] = {}
    for record in invoices:
        gstin = str(record.get("supplier_gstin") or "").upper()
        if gstin:
            supplier_totals[gstin] = supplier_totals.get(gstin, 0.0) + _money(
                record.get("invoice_value")
            )

    blocked_tax = 0.0
    blocked_heads: list[str] = []
    reverse_charge_tax = 0.0
    irn_present = 0
    for record in invoices:
        descriptions = [str(text) for text in record.get("_descriptions") or []]
        heads = tax_rules.blocked_credit_heads(descriptions)
        tax = _tax_amount(record) or 0.0
        if heads and tax:
            blocked_tax += tax
            for head in heads:
                if head not in blocked_heads:
                    blocked_heads.append(head)
        if tax and any(tax_rules.looks_like_reverse_charge(text) for text in descriptions):
            reverse_charge_tax += tax
        if record.get("irn"):
            irn_present += 1

    return {
        "names": names,
        "invoice_total": invoice_total,
        "invoice_count": len(invoices),
        "invoices_with_tax": with_tax,
        "invoices_without_tax": without_tax,
        "hsn_codes": hsn,
        "sac_codes": sac,
        "bank_rows": bank_rows,
        "cash_bank_rows": cash_rows,
        "state_count": len(states),
        "registered": bool(gstins),
        "interstate": len(states) > 1,
        "irn_present": irn_present,
        "purchase_tax": sum(tax for tax in taxes if tax),
        "blocked_credit_tax": blocked_tax,
        "blocked_credit_heads": blocked_heads,
        "reverse_charge_tax": reverse_charge_tax,
        "largest_supplier_total": max(supplier_totals.values(), default=0.0),
        "kinds": sorted(plan.by_kind()),
    }


def analyse(
    paths: list[Path | str] | Path | str,
    answers: dict | None = None,
    *,
    max_files: int | None = None,
) -> dict:
    """Inventory the folder, then explain how its documents fit together."""
    if isinstance(paths, (str, Path)):
        paths = [paths]
    clean_answers = sanitize_answers(answers)
    plan = plan_folder(list(paths), max_files=max_files)

    banks: list[dict] = []
    invoices: list[dict] = []
    gstr_rows: dict[str, list[dict]] = {}
    gstr_files: list[dict] = []
    skipped: list[dict] = []

    for item in plan.canonical:
        if item.kind == "bank":
            banks.append(_parse_bank(item) or {})
        elif item.kind in {"invoice", "vendor_statement"}:
            invoices.extend(_parse_invoices(item))
        elif item.kind in GSTR_KINDS:
            rows = _parse_gstr(item)
            gstr_rows[item.kind] = rows
            gstr_files.append({"path": str(item.path), "period": _first_period(rows)})
        elif item.kind in {"tally", "zoho", "sap"}:
            continue
        else:
            skipped.append({"path": str(item.path), "reason": item.error or "not an accounting document"})

    facts = _facts(plan, invoices, banks, gstr_rows)
    traits = packs_module.infer_traits(facts)
    open_questions = packs_module.questions(traits, clean_answers)
    pack = packs_module.resolve_pack(traits, clean_answers)

    findings: list[Finding] = []
    links: list[dict] = []
    findings.extend(_check_balance_chain(banks, pack))
    payment_links, payment_findings = _check_payment_matches(invoices, banks, pack)
    links.extend(payment_links)
    findings.extend(payment_findings)
    findings.extend(_check_invoice_conflicts(invoices))
    gstr_links, gstr_findings = _check_gstr(invoices, gstr_rows.get("gstr_2b") or [], pack)
    links.extend(gstr_links)
    findings.extend(gstr_findings)

    months = _months_present(banks, invoices, gstr_files)
    coverage_findings, missing = _check_coverage(plan, pack, months)
    findings.extend(coverage_findings)

    tax_profile = tax_rules.profile_for(pack, traits, clean_answers)
    for finding in tax_rules.assess(tax_profile, facts):
        findings.append(Finding(**finding))

    conclusion = _conclusion(plan, traits, pack, findings, missing, months)
    return {
        "summary": plan.summary(),
        "truncated": plan.truncated,
        "warnings": plan.warnings(),
        "linked": [dict(entry) for entry in plan.linked],
        "traits": traits.to_dict(),
        "pack": pack.to_dict(),
        "tax": tax_profile.to_dict(),
        "questions": open_questions,
        "months": sorted(months),
        "links": links,
        "findings": [finding.to_dict() for finding in findings],
        "missing": missing,
        "duplicates": [
            {"path": str(item.path), "duplicate_of": item.duplicate_of, "reason": item.duplicate_reason}
            for item in plan.duplicates
        ],
        "unreadable": [{"path": str(item.path), "reason": item.error} for item in plan.unreadable],
        "converted": [
            {"path": str(item.path), "from": item.suffix} for item in plan.converted
        ],
        "skipped": skipped,
        "conclusion": conclusion,
    }


def _first_period(rows: list[dict]) -> str | None:
    for row in rows:
        for key in ("period", "return_period", "fp"):
            value = row.get(key)
            if value:
                return str(value)
    return None


def _conclusion(plan: FolderPlan, traits, pack, findings, missing, months) -> list[str]:
    lines: list[str] = []
    summary = plan.summary()
    if summary.get("truncated") and summary.get("discovered", 0) > summary["files"]:
        lines.append(
            f"{summary['files']} of {summary['discovered']} files read (limit {summary['limit']}): "
            f"{summary['usable']} usable, {summary['duplicates']} duplicates collapsed, "
            f"{summary['unreadable']} unreadable."
        )
    else:
        lines.append(
            f"{summary['files']} files read: {summary['usable']} usable, "
            f"{summary['duplicates']} duplicates collapsed, {summary['unreadable']} unreadable."
        )
    lines.append(
        f"Judged as '{pack.label}': tolerance ₹{pack.amount_tolerance:,.0f}, "
        f"{pack.date_window_days}-day payment window."
    )
    if months:
        lines.append("Period covered: " + ", ".join(months) + ".")
    high = [finding for finding in findings if finding.severity == "high"]
    medium = [finding for finding in findings if finding.severity == "medium"]
    if high:
        lines.append(f"{len(high)} serious disagreement(s): " + "; ".join(f.title for f in high[:3]) + ".")
    if medium:
        lines.append(f"{len(medium)} item(s) to confirm: " + "; ".join(f.title for f in medium[:3]) + ".")
    if missing:
        lines.append("Missing before this folder is complete: " + "; ".join(m["document"] for m in missing) + ".")
    if not high and not medium and not missing:
        lines.append("Nothing disagrees and nothing expected is missing.")
    lines.extend(plan.warnings())
    return lines


def format_report(result: dict) -> str:
    lines = ["# Folder health", ""]
    lines.extend(result.get("conclusion") or [])
    links = result.get("links") or []
    if links:
        lines += ["", "## Links found"]
        lines += [f"- {link['reason']}" for link in links]
    findings = result.get("findings") or []
    if findings:
        lines += ["", "## Findings"]
        for finding in findings:
            lines.append(f"- [{finding['severity']}] {finding['title']} — {finding['detail']}")
    duplicates = result.get("duplicates") or []
    if duplicates:
        lines += ["", "## Duplicates collapsed"]
        lines += [f"- {item['path']} → kept {item['duplicate_of']} ({item['reason']})" for item in duplicates]
    unreadable = result.get("unreadable") or []
    if unreadable:
        lines += ["", "## Could not be read"]
        lines += [f"- {item['path']}: {item['reason']}" for item in unreadable]
    linked = result.get("linked") or []
    if linked:
        lines += ["", "## Linked items not opened"]
        lines += [
            f"- {entry.get('path')}: {entry.get('reason')}"
            for entry in linked
            if isinstance(entry, dict)
        ]
    questions = result.get("questions") or []
    if questions:
        lines += ["", "## Questions for the CA"]
        lines += [f"- {question['prompt']}" for question in questions]
    return "\n".join(lines)
