"""Tax rules as data: what the law expects of this client, checked as advisory flags.

Every number here is a threshold from a notification or a section, dated in
``RULES_AS_OF``.  Nothing here rewrites an amount or blocks a pack: each check
returns a finding for the CA to weigh, exactly like the rest of the project's
validators.  Rates and limits move; update the tables and the tests together.
"""
from __future__ import annotations

from dataclasses import dataclass

RULES_AS_OF = "FY 2026-27"

SOURCES = (
    "CGST Act 2017 s.10 (composition) and Rule 7",
    "Notification 14/2019-Central Tax (₹1.5 crore / ₹75 lakh)",
    "Notification 2/2019-Central Tax (Rate) (₹50 lakh services, 6%)",
    "CGST Act 2017 s.22 and Notification 10/2019-Central Tax (₹40 lakh goods)",
    "Notification 13/2020-Central Tax as amended by 10/2023 (e-invoicing ₹5 crore)",
    "CGST Act 2017 s.17(5) (blocked credits), s.9(3) (reverse charge)",
)

#: States and Union Territories on the lower composition limit, and the eight
#: named for the ₹75 lakh band.
LOW_LIMIT_STATES = (
    "arunachal pradesh",
    "manipur",
    "meghalaya",
    "mizoram",
    "nagaland",
    "sikkim",
    "tripura",
    "uttarakhand",
)
#: States where the ₹40 lakh goods threshold does not apply at all.
NO_40_LAKH_STATES = LOW_LIMIT_STATES + ("puducherry", "telangana")
#: Four states where the service threshold is ₹10 lakh rather than ₹20 lakh.
TEN_LAKH_SERVICE_STATES = ("manipur", "mizoram", "nagaland", "tripura")

COMPOSITION = {
    "limit": 15_000_000.0,
    "limit_low_states": 7_500_000.0,
    "service_limit": 5_000_000.0,
    "rates": {"goods": 0.01, "services": 0.06, "restaurant": 0.05},
    "returns": "CMP-08 quarterly, GSTR-4 annually",
}

REGISTRATION = {
    "goods": 4_000_000.0,
    "goods_low_state": 2_000_000.0,
    "services": 2_000_000.0,
    "services_low_state": 1_000_000.0,
}

E_INVOICING = {
    "threshold": 50_000_000.0,       # aggregate turnover above this, any year since 2017-18
    "reporting_threshold": 100_000_000.0,
    "reporting_days": 30,
}

PURCHASE_TDS = {"section": "194Q", "threshold": 5_000_000.0, "rate": 0.001}

#: s.17(5) heads a CA sees on purchase invoices.  Word lists, not a legal test:
#: a match is "look at this", never "this is blocked".
BLOCKED_CREDIT_WORDS = {
    "motor vehicle": ("motor vehicle", "car purchase", "car loan", "vehicle insurance"),
    "food and beverages": ("restaurant", "catering", "food", "beverage", "hotel stay"),
    "club membership": ("club membership", "club fee"),
    "health insurance": ("health insurance", "mediclaim"),
    "works contract (immovable property)": ("works contract", "civil work", "construction of building"),
    "employee benefits": ("staff welfare", "gift", "employee gift"),
}

#: Services where the recipient pays the tax (s.9(3) / notified categories).
REVERSE_CHARGE_WORDS = (
    "goods transport",
    "gta",
    "legal service",
    "advocate",
    "director",
    "sponsorship",
    "import of service",
    "arbitral",
)


@dataclass(frozen=True)
class TaxProfile:
    scheme: str                 # regular | composition
    registered: bool
    registration_threshold: float
    composition_limit: float
    composition_rate: float
    composition_base: str       # turnover | taxable supplies
    e_invoicing: bool
    sector: str

    def to_dict(self) -> dict:
        return {
            "scheme": self.scheme,
            "registered": self.registered,
            "registration_threshold": self.registration_threshold,
            "composition_limit": self.composition_limit,
            "composition_rate": self.composition_rate,
            "composition_base": self.composition_base,
            "e_invoicing": self.e_invoicing,
            "sector": self.sector,
            "rules_as_of": RULES_AS_OF,
            "sources": list(SOURCES),
        }


def _state_key(state: str | None) -> str:
    return (state or "").strip().lower()


def registration_threshold(sector: str, state: str | None = None) -> float:
    low = _state_key(state)
    if sector == "services":
        return (
            REGISTRATION["services_low_state"]
            if low in TEN_LAKH_SERVICE_STATES
            else REGISTRATION["services"]
        )
    if low in NO_40_LAKH_STATES:
        return REGISTRATION["goods_low_state"]
    return REGISTRATION["goods"]


def composition_limit(sector: str, state: str | None = None) -> float:
    if sector == "services":
        return COMPOSITION["service_limit"]
    return (
        COMPOSITION["limit_low_states"]
        if _state_key(state) in LOW_LIMIT_STATES
        else COMPOSITION["limit"]
    )


def profile_for(pack, traits, answers: dict | None = None, state: str | None = None) -> TaxProfile:
    answers = answers or {}
    scheme = answers.get("scheme") or getattr(traits, "scheme", "unknown")
    sector = getattr(traits, "sector", "unknown")
    if sector not in {"goods", "services", "mixed"}:
        sector = "goods" if pack.key in {"micro_proprietor", "small_regular"} else "services"
    composition = scheme == "composition"
    return TaxProfile(
        scheme="composition" if composition else "regular",
        registered=bool(answers.get("registered", True)),
        registration_threshold=registration_threshold(
            "services" if sector == "services" else "goods", state
        ),
        composition_limit=composition_limit("services" if sector == "services" else "goods", state),
        composition_rate=(
            COMPOSITION["rates"]["services"]
            if sector == "services"
            else COMPOSITION["rates"]["goods"]
        ),
        composition_base="taxable supplies" if sector != "services" else "turnover",
        e_invoicing=float(getattr(traits, "turnover", 0) or 0) > E_INVOICING["threshold"],
        sector=sector,
    )


def _finding(code: str, severity: str, title: str, detail: str, evidence: list[dict] | None = None) -> dict:
    return {
        "code": code,
        "severity": severity,
        "title": title,
        "detail": detail,
        "evidence": evidence or [],
    }


def assess(profile: TaxProfile, facts: dict) -> list[dict]:
    """Advisory findings for this profile.  Never changes an amount or a status."""
    findings: list[dict] = []
    turnover = float(facts.get("invoice_total") or 0.0)
    tax_charged = int(facts.get("invoices_with_tax") or 0)
    tax_free = int(facts.get("invoices_without_tax") or 0)

    if profile.scheme == "composition":
        if tax_charged:
            findings.append(
                _finding(
                    "composition_charges_tax",
                    "high",
                    "Composition dealer appears to charge GST",
                    f"{tax_charged} invoices carry tax, but a composition dealer cannot charge GST "
                    "and must issue a bill of supply. Either the scheme is wrong or the invoices are.",
                )
            )
        if facts.get("interstate"):
            findings.append(
                _finding(
                    "composition_interstate",
                    "high",
                    "Inter-state supply under composition",
                    "The folder contains supplies across states. A composition dealer cannot make "
                    "inter-state supplies, so the scheme may not apply.",
                )
            )
        if facts.get("purchase_tax"):
            findings.append(
                _finding(
                    "composition_no_credit",
                    "medium",
                    "Input credit claimed by a composition dealer",
                    f"₹{float(facts['purchase_tax']):,.2f} of tax appears on purchases. Composition "
                    "dealers cannot claim input tax credit; that cost belongs in the expense.",
                )
            )
        if turnover > profile.composition_limit:
            findings.append(
                _finding(
                    "composition_over_limit",
                    "high",
                    "Turnover above the composition limit",
                    f"Invoices in this folder total ₹{turnover:,.2f}, above the "
                    f"₹{profile.composition_limit:,.0f} limit for this scheme and state.",
                )
            )
    else:
        if turnover and turnover < profile.registration_threshold and tax_charged:
            findings.append(
                _finding(
                    "tax_charged_below_threshold",
                    "low",
                    "GST charged below the registration threshold",
                    f"₹{turnover:,.2f} is below the ₹{profile.registration_threshold:,.0f} "
                    "threshold. Voluntary registration is allowed, so confirm the client chose it.",
                )
            )
        if not facts.get("registered", profile.registered) and turnover > profile.registration_threshold:
            findings.append(
                _finding(
                    "registration_likely_required",
                    "high",
                    "Turnover is above the registration threshold",
                    f"₹{turnover:,.2f} is above ₹{profile.registration_threshold:,.0f}. "
                    "The client should be registered unless an exemption applies.",
                )
            )
        if profile.e_invoicing and not facts.get("irn_present"):
            findings.append(
                _finding(
                    "e_invoicing_missing",
                    "medium",
                    "E-invoicing may be required",
                    "Turnover is above ₹5 crore, so B2B invoices need an invoice reference number. "
                    "None of the invoices in this folder carries one.",
                )
            )
        blocked = float(facts.get("blocked_credit_tax") or 0.0)
        if blocked:
            heads = ", ".join(facts.get("blocked_credit_heads") or [])
            findings.append(
                _finding(
                    "blocked_credit",
                    "medium",
                    "Credit taken on a blocked head",
                    f"₹{blocked:,.2f} of tax sits on purchases that look like {heads}. "
                    "Section 17(5) blocks credit on these; check before claiming.",
                )
            )
        rcm = float(facts.get("reverse_charge_tax") or 0.0)
        if rcm:
            findings.append(
                _finding(
                    "reverse_charge",
                    "medium",
                    "Possible reverse-charge purchase",
                    f"₹{rcm:,.2f} of tax appears on services the recipient usually pays tax on "
                    "(goods transport, legal, director, sponsorship). Check who discharges it.",
                )
            )
        supplier_total = float(facts.get("largest_supplier_total") or 0.0)
        if supplier_total > PURCHASE_TDS["threshold"]:
            findings.append(
                _finding(
                    "purchase_tds",
                    "low",
                    f"Purchase TDS may apply under {PURCHASE_TDS['section']}",
                    f"One supplier exceeds ₹{PURCHASE_TDS['threshold']:,.0f} in this folder. Above that "
                    f"line {PURCHASE_TDS['rate'] * 100:.1f}% is withheld; the folder alone cannot prove "
                    "the yearly total.",
                )
            )

    if tax_free and tax_charged:
        findings.append(
            _finding(
                "mixed_tax_treatment",
                "info",
                "Some invoices charge tax and some do not",
                f"{tax_charged} invoices carry tax and {tax_free} do not. Exempt supplies are normal; "
                "confirm the exempt ones are genuinely exempt.",
            )
        )
    return findings


def blocked_credit_heads(descriptions: list[str]) -> list[str]:
    """Which s.17(5) heads the purchase descriptions touch."""
    seen: list[str] = []
    for description in descriptions:
        text = (description or "").lower()
        for head, words in BLOCKED_CREDIT_WORDS.items():
            if head in seen:
                continue
            if any(word in text for word in words):
                seen.append(head)
    return seen


def looks_like_reverse_charge(description: str | None) -> bool:
    text = (description or "").lower()
    return any(word in text for word in REVERSE_CHARGE_WORDS)
