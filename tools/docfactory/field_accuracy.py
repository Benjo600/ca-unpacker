"""Deterministic accuracy report for transaction fields with row-level truth."""

from collections import defaultdict, deque
from decimal import Decimal
from itertools import combinations
from pathlib import Path
import unicodedata


FIELDS = ("date", "narration", "amount")
ROW_COUNTS = (
    "truth_rows", "parsed_rows", "aligned_rows", "missing_rows", "extra_rows",
    "inferred_extra_rows", "ambiguous_truth_rows",
)


def _date(value):
    from apps.engine.parsers.bank.money import is_plausible_iso_date, normalize_date

    normalized = normalize_date(str(value or ""))
    return normalized if is_plausible_iso_date(normalized) else None


def _narration(value, bank):
    text = unicodedata.normalize("NFKC", str(value or ""))
    if bank:
        from apps.engine.parsers.bank.money import strip_drcr_marker
        from apps.engine.parsers.bank.patterns import clean_text

        text = strip_drcr_marker(clean_text(text))
    return " ".join(text.casefold().split()) or None


def _money(value):
    from apps.engine.recon_parsing import parse_money_value

    if value is None or value == "":
        # For a movement, an empty side and explicit zero are equivalent.
        return Decimal(0)
    text = str(value).strip()
    if text.endswith("-"):
        text = "-" + text[:-1]
    return parse_money_value(text)


def _amount(debit, credit):
    if debit in (None, "") and credit in (None, ""):
        return None
    sides = (_money(debit), _money(credit))
    return sides if all(value is not None for value in sides) else None


def _expected(fact, bank):
    date, narration, debit, credit, *_ = fact
    marker = str(credit or "").strip().casefold()
    if bank and marker in {"dr", "cr"}:
        debit, credit = (debit, "") if marker == "dr" else ("", debit)
    return _date(date), _narration(narration, bank), _amount(debit, credit)


def _observed(row, bank):
    narration = row.get("description") if bank else (row.get("narration") or row.get("description"))
    return _date(row.get("date")), _narration(narration, bank), _amount(row.get("debit"), row.get("credit"))


def _is_bank_bridge(row):
    flags = row.get("flags") or row.get("validation_flags") or []
    return (
        "inferred_from_balance" in flags
        and str(row.get("description") or "").startswith("Inferred from the balance gap")
    )


def _align(truth, parsed, columns):
    """Exact groups first, then only reciprocal unique two-field candidates.

    Uncertain rows stay missing/extra instead of guessing based on positions.
    Duplicate exact field tuples consume one parsed row per truth row.
    """
    def project(values):
        key = tuple(values[col] for col in columns)
        return key if all(value is not None for value in key) else None

    exact = defaultdict(deque)
    for j, values in enumerate(parsed):
        if (key := project(values)) is not None:
            exact[key].append(j)
    matches = {}
    for i, values in enumerate(truth):
        if (key := project(values)) is not None and exact.get(key):
            matches[i] = exact[key].popleft()

    remaining_truth = {i for i in range(len(truth)) if i not in matches}
    matched_parsed = set(matches.values())
    remaining_parsed = {j for j in range(len(parsed)) if j not in matched_parsed}

    def signatures(values):
        for cols in combinations(columns, 2):
            pair = tuple(values[col] for col in cols)
            if all(value is not None for value in pair):
                yield cols, pair

    def index_rows(rows, remaining):
        index = defaultdict(set)
        for i in sorted(remaining):
            for signature in signatures(rows[i]):
                index[signature].add(i)
        return index

    def unique_candidate(values, target_index):
        candidate = None
        for signature in signatures(values):
            hits = target_index.get(signature)
            if not hits:
                continue
            if len(hits) > 1:
                return None, True
            only = next(iter(hits))
            if candidate is not None and candidate != only:
                return None, True
            candidate = only
        return candidate, candidate is not None

    tail_truth = index_rows(truth, remaining_truth)
    tail_parsed = index_rows(parsed, remaining_parsed)
    ambiguous = 0
    for i in sorted(remaining_truth):
        j, has_candidate = unique_candidate(truth[i], tail_parsed)
        if j is not None:
            reverse, _ = unique_candidate(parsed[j], tail_truth)
            if reverse == i:
                matches[i] = j
                continue
        ambiguous += int(has_candidate)
    return matches, ambiguous


def measure_fields(entry, actual, ocr_available):
    kind = entry.get("kind")
    bank = kind == "bank"
    extension = Path(entry.get("path") or "").suffix.casefold()
    family = (
        "bank_scan" if bank and (entry.get("facts_mode") == "amounts" or extension != ".pdf")
        else "bank_pdf" if bank else kind if kind == "vendor_statement"
        else entry.get("family") or "unknown"
    )
    origin = entry.get("truth_origin") or "synthetic_fixture"
    if origin not in {"synthetic_fixture", "independent_anonymized", "unlabelled"}:
        origin = "unlabelled"
    counters = {"family": family, "truth_origin": origin}
    facts = entry.get("facts")
    if (
        not (bank or kind == "vendor_statement") or not isinstance(facts, list)
        or not facts or any(not isinstance(row, list) or len(row) < 4 for row in facts)
    ):
        return {**counters, "status": "not_annotated"}
    if "ocr" in (entry.get("requires") or []) and not ocr_available:
        return {**counters, "status": "ocr_unavailable", "excluded_truth_rows": len(facts)}

    truth = [_expected(fact, bank) for fact in facts]
    observations = (actual or {}).get("payload_rows") or []
    same_kind = not actual or actual.get("kind") == kind
    eligible = [row for row in observations if not (bank and _is_bank_bridge(row))]
    parsed = [_observed(row, bank) for row in eligible] if same_kind else []
    columns = (0, 2) if entry.get("facts_mode") == "amounts" else (0, 1, 2)
    matches, ambiguous = _align(truth, parsed, columns)
    fields = {}
    for col, name in enumerate(FIELDS):
        expected = sum(values[col] is not None for values in truth) if col in columns else 0
        correct = sum(
            truth[i][col] is not None and truth[i][col] == parsed[j][col] for i, j in matches.items()
        ) if expected else 0
        fields[name] = {"correct": correct, "expected": expected}
    return {
        **counters,
        "status": "measured",
        "truth_rows": len(truth),
        "parsed_rows": len(observations),
        "aligned_rows": len(matches),
        "missing_rows": len(truth) - len(matches),
        "extra_rows": len(observations) - len(matches),
        "inferred_extra_rows": len(observations) - len(eligible),
        "ambiguous_truth_rows": ambiguous,
        "fields": fields,
    }


def summarize_fields(measurements):
    families = {}
    for measurement in measurements:
        key = (measurement["family"], measurement["truth_origin"])
        group = families.setdefault(key, {
            "family": key[0], "truth_origin": key[1], "documents": 0,
            "measured_documents": 0, "unannotated_documents": 0, "ocr_unavailable_documents": 0,
            "excluded_truth_rows": 0,
            **{name: 0 for name in ROW_COUNTS},
            "fields": {name: {"correct": 0, "expected": 0} for name in FIELDS},
        })
        group["documents"] += 1
        status = measurement["status"]
        if status == "measured":
            group["measured_documents"] += 1
            for name in ROW_COUNTS:
                group[name] += measurement[name]
            for field in FIELDS:
                for count in ("correct", "expected"):
                    group["fields"][field][count] += measurement["fields"][field][count]
        elif status == "ocr_unavailable":
            group["ocr_unavailable_documents"] += 1
            group["excluded_truth_rows"] += measurement["excluded_truth_rows"]
        else:
            group["unannotated_documents"] += 1
    for group in families.values():
        for counts in group["fields"].values():
            counts["accuracy"] = (counts["correct"] / counts["expected"]) if counts["expected"] else None
    return {
        "schema_version": 1,
        "method": "Exact one-to-one field matches; otherwise two trusted fields must identify a unique row on both sides.",
        "denominator": "All annotated expected values for measured documents, including missing or ambiguously aligned rows.",
        "caveat": "Synthetic fixture scores do not measure production or independently anonymized document accuracy.",
        "families": [families[key] for key in sorted(families)],
    }
