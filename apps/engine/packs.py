"""Rule packs: the same engine, judged at the strictness of the client in front of it.

A ₹20-lakh sole proprietor and a ₹4-crore private limited company should not be
held to the same tolerances.  The traits are inferred from the documents first;
only what the documents cannot prove is turned into a question for the CA.  The
answers are remembered per client, so the questions are asked once.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class RulePack:
    key: str
    label: str
    description: str
    amount_tolerance: float
    date_window_days: int
    materiality: float
    required_documents: tuple[str, ...]
    match_payments: bool = True
    strict_duplicates: bool = True

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "description": self.description,
            "amount_tolerance": self.amount_tolerance,
            "date_window_days": self.date_window_days,
            "materiality": self.materiality,
            "required_documents": list(self.required_documents),
            "match_payments": self.match_payments,
            "strict_duplicates": self.strict_duplicates,
        }


PACKS: dict[str, RulePack] = {
    "micro_proprietor": RulePack(
        key="micro_proprietor",
        label="Micro proprietor",
        description="Small turnover, usually cash and UPI, few documents. Tolerant matching.",
        amount_tolerance=25.0,
        date_window_days=10,
        materiality=5000.0,
        required_documents=("bank", "invoice", "gstr_3b"),
    ),
    "small_regular": RulePack(
        key="small_regular",
        label="Small registered business",
        description="Regular GST, one or two bank accounts, monthly returns.",
        amount_tolerance=5.0,
        date_window_days=7,
        materiality=2000.0,
        required_documents=("bank", "invoice", "gstr_2b", "gstr_3b"),
    ),
    "services_professional": RulePack(
        key="services_professional",
        label="Professional / services",
        description="Few large invoices, long payment terms, GST on services.",
        amount_tolerance=5.0,
        date_window_days=15,
        materiality=2500.0,
        required_documents=("bank", "invoice", "gstr_2b", "gstr_3b"),
    ),
    "company_regular": RulePack(
        key="company_regular",
        label="Company (audit-ready)",
        description="Company accounts: strict matching, books and both returns expected.",
        amount_tolerance=1.0,
        date_window_days=3,
        materiality=1000.0,
        required_documents=("bank", "invoice", "gstr_2b", "gstr_3b", "gstr_1", "books"),
    ),
}

DEFAULT_PACK = "small_regular"

#: How the words on the documents map to a sector.
_GOODS_HINTS = ("hsn", "goods", "stock", "purchase order", "dispatch", "lr no")
_SERVICES_HINTS = ("sac", "service", "consulting", "professional fee", "retainer")

SECTOR_BY_CODE_PREFIX = {
    "99": "services",  # SAC codes start at 99
}


@dataclass
class Traits:
    entity: str = "unknown"          # proprietor | company | unknown
    turnover_band: str = "unknown"   # micro | small | large | unknown
    scheme: str = "unknown"          # regular | composition | unknown
    sector: str = "unknown"          # goods | services | mixed | unknown
    cash_heavy: bool | None = None
    state_count: int = 0
    invoice_count: int = 0
    turnover: float = 0.0
    evidence: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "entity": self.entity,
            "turnover_band": self.turnover_band,
            "scheme": self.scheme,
            "sector": self.sector,
            "cash_heavy": self.cash_heavy,
            "state_count": self.state_count,
            "invoice_count": self.invoice_count,
            "turnover": self.turnover,
            "evidence": dict(self.evidence),
        }


def _turnover_band(total: float) -> str:
    if total <= 0:
        return "unknown"
    if total < 2_000_000:
        return "micro"
    if total < 20_000_000:
        return "small"
    return "large"


def infer_traits(facts: dict) -> Traits:
    """Guess the client from the documents alone.  Every guess carries its reason."""
    traits = Traits()
    notes = traits.evidence

    names = " ".join(facts.get("names") or []).lower()
    legal_forms = {
        "proprietor": ("proprietor", "prop.", "sole prop"),
        "company": ("private limited", "pvt ltd", "pvt. ltd", "limited", "ltd", "llp"),
    }
    for entity, markers in legal_forms.items():
        hit = next((marker for marker in markers if marker in names), None)
        if hit:
            traits.entity = entity
            notes["entity"] = f"the name contains '{hit}'"
            break

    turnover = float(facts.get("invoice_total") or 0.0)
    traits.turnover = turnover
    traits.turnover_band = _turnover_band(turnover)
    if traits.turnover_band != "unknown":
        notes["turnover"] = (
            f"invoices in this folder total ₹{turnover:,.2f}, which puts the set in the "
            f"{traits.turnover_band} band"
        )

    taxed = int(facts.get("invoices_with_tax") or 0)
    untaxed = int(facts.get("invoices_without_tax") or 0)
    traits.invoice_count = int(facts.get("invoice_count") or (taxed + untaxed))
    if taxed and not untaxed:
        traits.scheme = "regular"
        notes["scheme"] = f"{taxed} invoices charge tax, so the client is registered under the regular scheme"
    elif untaxed and not taxed:
        traits.scheme = "composition"
        notes["scheme"] = f"{untaxed} invoices charge no tax, which suggests the composition scheme"
    elif taxed and untaxed:
        traits.scheme = "regular"
        notes["scheme"] = "some invoices charge tax and some do not; regular scheme assumed, exempt supplies treated as exempt"

    service_codes = int(facts.get("sac_codes") or 0)
    goods_codes = int(facts.get("hsn_codes") or 0)
    if service_codes and not goods_codes:
        traits.sector = "services"
        notes["sector"] = f"{service_codes} line items use service accounting codes"
    elif goods_codes and not service_codes:
        traits.sector = "goods"
        notes["sector"] = f"{goods_codes} line items use goods codes (HSN)"
    elif goods_codes and service_codes:
        traits.sector = "mixed"
        notes["sector"] = "the folder mixes goods codes and service codes"

    cash_rows = int(facts.get("cash_bank_rows") or 0)
    bank_rows = int(facts.get("bank_rows") or 0)
    if bank_rows:
        share = cash_rows / bank_rows
        traits.cash_heavy = share >= 0.35
        notes["cash"] = f"{cash_rows} of {bank_rows} bank entries look like cash withdrawals or deposits"

    traits.state_count = int(facts.get("state_count") or 0)
    if traits.state_count:
        notes["states"] = f"{traits.state_count} different place-of-supply states appear"
    return traits


_QUESTIONS = (
    {
        "id": "scheme",
        "prompt": "Is this client under the composition scheme?",
        "trait": "scheme",
        "options": [
            {"value": "regular", "label": "No — regular GST"},
            {"value": "composition", "label": "Yes — composition"},
        ],
    },
    {
        "id": "entity",
        "prompt": "How is this client registered?",
        "trait": "entity",
        "options": [
            {"value": "proprietor", "label": "Proprietor / partnership"},
            {"value": "company", "label": "Company or LLP"},
        ],
    },
    {
        "id": "cash",
        "prompt": "Does the client routinely deal in cash above ₹10,000?",
        "trait": "cash_heavy",
        "options": [
            {"value": False, "label": "No — mostly bank"},
            {"value": True, "label": "Yes — cash is normal"},
        ],
    },
)


def questions(traits: Traits, answers: dict | None = None) -> list[dict]:
    """Only ask what the documents could not settle, with the guess attached."""
    answers = answers or {}
    asked: list[dict] = []
    for question in _QUESTIONS:
        trait = question["trait"]
        if question["id"] in answers:
            continue
        current = getattr(traits, trait)
        settled = current not in (None, "unknown")
        if settled:
            continue
        guess = None
        if trait == "scheme":
            guess = "regular" if traits.entity == "company" else None
        asked.append(
            {
                "id": question["id"],
                "prompt": question["prompt"],
                "trait": trait,
                "options": question["options"],
                "guess": guess,
                "why": traits.evidence.get(trait) or traits.evidence.get("scheme") or "",
            }
        )
    return asked


def resolve_pack(traits: Traits, answers: dict | None = None) -> RulePack:
    """Pick the pack from traits and the CA's answers."""
    answers = answers or {}
    scheme = answers.get("scheme", traits.scheme)
    entity = answers.get("entity", traits.entity)
    cash = answers.get("cash", traits.cash_heavy)
    band = traits.turnover_band
    sector = traits.sector

    # What one folder shows is a floor on the year, not a measurement of it: a
    # handful of invoices can never prove a client is small, so the micro band
    # only decides the pack once there is more than a single example.  A total
    # already above the large threshold does prove the client is large on its
    # own.
    if band == "micro" and traits.invoice_count < 3:
        band = "unknown"

    if scheme == "composition" or band == "micro":
        key = "micro_proprietor"
    elif entity == "company" or band == "large":
        key = "company_regular"
    elif sector == "services":
        key = "services_professional"
    else:
        key = "small_regular"

    pack = PACKS[key]
    if cash:
        # Cash-heavy clients have slacker paperwork; widen the window, keep the
        # amount tolerance honest.
        pack = RulePack(
            **{
                **pack.__dict__,
                "date_window_days": pack.date_window_days + 7,
                "description": pack.description + " Cash-heavy practices get a wider date window.",
            }
        )
    return pack
