"""Category allocation and defaults for the document factory.

The numbers are the planning allocation for a 20,000,000 document run.  A
category is marked ``supported`` only when an existing, tested generator can
produce it.  Everything else keeps the reason it is missing, so the shortfall
is visible in the plan instead of being padded with meaningless files.

Variant weights are integer percentages that must add up to 100 for every
category.  They are the mix inside one shard, not a second allocation.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

PLANNED_TOTAL = 20_000_000
DEFAULT_SEED = 2026
DEFAULT_SHARD_SIZE = 250
DEFAULT_MIN_FREE_BYTES = 5 * 1024**3


def default_root() -> Path:
    """Test data never lives in the repository or next to the app's library."""
    override = os.environ.get("CA_FACTORY_ROOT")
    if override:
        return Path(override).expanduser()
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "CAUnpackerTestFactory"


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    family: str
    target: int
    builder: str | None = None
    variants: tuple[tuple[str, int], ...] = field(default_factory=tuple)
    status: str = "supported"
    limitation: str = ""

    @property
    def supported(self) -> bool:
        return self.status == "supported" and self.builder is not None

    @property
    def weight_total(self) -> int:
        return sum(weight for _name, weight in self.variants)


# The five families ``build_corpus.py`` already writes, plus vendor statements
# which the engine can already parse but no generator covered until now.
CATEGORIES: tuple[Category, ...] = (
    Category(
        key="bank_statements",
        label="Bank statements",
        family="banks",
        target=4_000_000,
        builder="banks",
        variants=(
            ("clean_text", 23),
            ("multipage", 11),
            ("indian_grouping", 10),
            ("dr_cr_suffix", 10),
            ("month_name_dates", 6),
            ("zero_opening", 5),
            ("wrapped_narration", 6),
            ("duplicate_rows", 4),
            ("broken_closing", 5),
            ("broken_running", 4),
            ("scanned_image", 5),
            ("rotated_image", 2),
            ("lowres_image", 2),
            ("skewed_scan", 2),
            ("stamped_scan", 2),
            ("encrypted", 1),
            ("unsupported_layout", 2),
        ),
    ),
    Category(
        key="invoices",
        label="Sales and purchase invoices",
        family="invoices",
        target=3_600_000,
        builder="invoices",
        variants=(
            ("cgst_sgst", 18),
            ("igst", 16),
            ("many_items", 7),
            ("exempt", 5),
            ("discount", 5),
            ("round_off", 5),
            ("multipage", 3),
            ("invalid_gstin", 5),
            ("invalid_hsn", 5),
            ("broken_math", 5),
            ("image_only", 5),
            ("western_grouping", 3),
            ("date_text_month", 3),
            ("currency_usd_note", 2),
            ("broken_tax_halves", 3),
            ("rcm_zero_tax", 2),
            ("password_protected", 3),
            ("missing_page", 3),
            ("very_large_invoice", 2),
        ),
    ),
    Category(
        key="gst_returns",
        label="GST invoices and returns",
        family="gst",
        target=2_400_000,
        builder="gst",
        variants=(
            ("2b_valid", 22),
            ("2b_empty", 5),
            ("2b_malformed", 5),
            ("2b_schema", 5),
            ("1_valid", 20),
            ("1_empty", 5),
            ("1_malformed", 5),
            ("3b_valid", 23),
            ("3b_empty", 5),
            ("3b_malformed", 5),
        ),
    ),
    Category(
        key="sap_accounting",
        label="SAP and accounting exports",
        family="books",
        target=4_000_000,
        builder="books",
        variants=(
            ("sap_csv", 36),
            ("sap_pdf", 24),
            ("tally_xml", 8),
            ("tally_zip", 4),
            ("tally_large", 2),
            ("zoho_csv", 7),
            ("zoho_xlsx", 5),
            ("sap_renamed_headers", 4),
            ("sap_unicode", 2),
            ("zoho_semicolon", 2),
            ("zoho_amount_text", 2),
            ("zoho_hidden_rows", 4),
        ),
    ),
    Category(
        key="registers",
        label="Sales and purchase registers",
        family="books",
        target=2_000_000,
        builder="books",
        variants=(
            ("tally_xml", 40),
            ("tally_zip", 15),
            ("zoho_csv", 30),
            ("zoho_xlsx", 15),
        ),
    ),
    Category(
        key="vendor_statements",
        label="Vendor and customer statements",
        family="vendors",
        target=1_600_000,
        builder="vendor_statements",
        variants=(("csv", 45), ("xlsx", 35), ("csv_semicolon", 10), ("csv_unicode", 5), ("xlsx_text", 5)),
    ),
    Category(
        key="credit_debit_notes",
        label="Credit and debit notes",
        family="notes",
        target=700_000,
        builder="credit_notes",
        variants=(("credit_note", 70), ("debit_note", 30)),
    ),
    Category(
        key="receipts_expenses",
        label="Receipts and expense documents",
        family="expenses",
        target=700_000,
        status="unsupported",
        limitation=(
            "No generator yet: receipts and expense documents need a layout the "
            "engine can assert against, and no parser contract exists for them."
        ),
    ),
    Category(
        key="supporting_documents",
        label="Supporting documents",
        family="support",
        target=600_000,
        builder="supporting_documents",
        variants=(
            ("gst_certificate", 25),
            ("tds_certificate", 20),
            ("rent_agreement", 20),
            ("insurance_policy", 15),
            ("pan_card", 10),
            ("bank_letter", 10),
        ),
    ),
    Category(
        key="malformed_edge",
        label="Malformed, duplicate and edge-case documents",
        family="junk",
        target=400_000,
        status="partial",
        limitation=(
            "Partly covered: broken variants are ~15% of bank, invoice and GST "
            "shards. A dedicated malformed-document generator does not exist yet."
        ),
    ),
)

BY_KEY = {category.key: category for category in CATEGORIES}
SUPPORTED = tuple(category for category in CATEGORIES if category.supported)
SUPPORTED_TARGET = sum(category.target for category in SUPPORTED)


def validate() -> None:
    """Fail loudly on a malformed allocation instead of generating a bad mix."""
    for category in CATEGORIES:
        if category.supported:
            if not category.variants:
                raise ValueError(f"{category.key} is supported but has no variants")
            if category.weight_total != 100:
                raise ValueError(
                    f"{category.key} variant weights total {category.weight_total}, expected 100"
                )
    if len({category.key for category in CATEGORIES}) != len(CATEGORIES):
        raise ValueError("duplicate category key")


validate()
