"""What the CA actually sees in the workbook: readable widths, complete fields,
honest flags and one clock.

Every test here pins a defect found by opening a real pack built from
``test-dump``: rupee columns rendering as ``#####``, a supplier column with the
field label in it, an empty tax-rate column, duplicate and impossible-tax rows
with no flag, two generation timestamps for one pack, and a cover that counted
two different things under one word.
"""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook, load_workbook

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from apps.engine import timestamps as clock
from apps.engine.currency import excel_number_format
from apps.engine.pack.formatting import (
    INR_MONEY_FORMAT,
    render_cell_text,
    rendered_length,
)
from apps.engine.pack.style import set_widths
from apps.engine.pack.table_xlsx import write_purchase_workbook
from apps.engine.pdf_extract import LineBox
from apps.engine.pipeline import LINE_COLS, PURCHASE_COLS
from apps.engine.preflight import (
    DUPLICATE_FLAG,
    INTERSTATE_FLAG,
    PreflightReport,
    duplicate_invoice_marks,
    flag_register_rows,
    interstate_split_tax,
    run_preflight,
)

CLIENT_GSTIN = "29AABCS1429B1ZQ"  # Karnataka
SUPPLIER_GSTIN = "27AAPFU0939F1ZV"  # Maharashtra


def _line(text: str, page: int = 1) -> LineBox:
    return LineBox(page=page, text=text, x=20.0, y=700.0, width=400.0, height=12.0)


def _invoice(**overrides) -> dict:
    row = {
        "supplier_name": "Acme Traders",
        "supplier_gstin": SUPPLIER_GSTIN,
        "invoice_number": "INV-1",
        "invoice_date": "2026-07-12",
        "taxable_value": 10000.0,
        "tax": 1800.0,
        "cgst": 900.0,
        "sgst": 900.0,
        "invoice_value": 11800.0,
        "hsn": "998314",
        "flags": [],
        "source": "Tax_Invoice.pdf",
    }
    row.update(overrides)
    return row


# ---------------------------------------------------------------------------
# 1. Unreadable amounts
# ---------------------------------------------------------------------------
class WidthTests(unittest.TestCase):
    def test_a_rupee_amount_is_measured_with_its_format(self) -> None:
        # The format, not the number, decides the width: symbol, Indian
        # grouping, two decimals and the literal suffix all occupy space.
        self.assertEqual(render_cell_text(168372.5, INR_MONEY_FORMAT), "₹1,68,372.50")
        self.assertEqual(
            render_cell_text(168372.5, excel_number_format("INR", inferred=True)),
            "₹168,372.50 (inferred)",
        )
        self.assertEqual(rendered_length(12345678.9, INR_MONEY_FORMAT), 15)

    def test_a_narrow_money_column_is_widened_to_the_amount(self) -> None:
        book = Workbook()
        sheet = book.active
        sheet.cell(1, 1, "Stated close")
        sheet.cell(2, 1, 168372.5)
        sheet.cell(2, 1).number_format = excel_number_format("INR", inferred=True)

        set_widths(sheet, [16], rows=(1, 2))

        needed = rendered_length(168372.5, excel_number_format("INR", inferred=True))
        self.assertGreaterEqual(sheet.column_dimensions["A"].width, needed)

    def test_the_laid_out_width_stays_the_floor(self) -> None:
        book = Workbook()
        sheet = book.active
        sheet.cell(1, 1, "Short")
        set_widths(sheet, [34], rows=(1, 1))
        self.assertEqual(sheet.column_dimensions["A"].width, 34)

    def test_wrapped_text_is_clipped_by_design_not_by_width(self) -> None:
        from openpyxl.styles import Alignment

        book = Workbook()
        sheet = book.active
        cell = sheet.cell(1, 1, "A very long description " * 8)
        cell.alignment = Alignment(wrap_text=True)
        set_widths(sheet, [40], rows=(1, 1))
        self.assertEqual(sheet.column_dimensions["A"].width, 40)

    def test_a_cover_without_a_table_is_left_as_the_writer_drew_it(self) -> None:
        book = Workbook()
        sheet = book.active
        sheet.cell(1, 1, "Sharma Textiles Pvt Ltd  ·  Jul 2026  ·  7 files  ·  149 rows")
        set_widths(sheet, [36])
        self.assertEqual(sheet.column_dimensions["A"].width, 36)

    def test_balance_check_money_columns_fit_the_inferred_amount(self) -> None:
        from apps.engine.pack.bank_xlsx import write_bank_workbook

        files = [
            {
                "rows": [
                    {
                        "date": "2026-07-01",
                        "description": "Opening",
                        "debit": 2500.0,
                        "credit": 500.0,
                        "balance": 168372.5,
                        "source": "HDFC_Statement_Jul2026.pdf#p1@40.0,686.7,321.0,15.1",
                        "currency_code": "INR",
                        "currency_status": "inferred",
                        "flags": [],
                    }
                ],
                "check": {
                    "row_count": 1,
                    "status": "match",
                    "opening_balance": 170872.5,
                    "stated_closing": 168372.5,
                    "computed_closing": 168372.5,
                    "opening_inferred": True,
                    "flags": [],
                },
                "meta": {"filename": "HDFC_Statement_Jul2026.pdf", "profile_label": "HDFC Bank"},
                "currency": {"currency_code": "INR", "currency_status": "inferred"},
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Bank_Statement_Cleaned.xlsx"
            write_bank_workbook(path, files)
            book = load_workbook(path)
            cover = book["Balance Check"]
            for column in ("H", "I"):
                width = cover.column_dimensions[column].width
                self.assertGreaterEqual(width, 22, f"{column} is too narrow for its amount")
            # Every transaction amount fits too, which is what turned the whole
            # Debit/Credit/Balance block into #####.
            sheet = book["Transactions"]
            for column, value in (("D", 2500.0), ("E", 500.0), ("F", 168372.5)):
                width = sheet.column_dimensions[column].width
                needed = rendered_length(value, excel_number_format("INR", inferred=True))
                self.assertGreaterEqual(width, needed, f"{column} is too narrow for its amount")

    def test_a_long_source_citation_does_not_bleed_into_the_next_column(self) -> None:
        from apps.engine.pack.bank_xlsx import write_bank_workbook

        source = "HDFC_MehtaTrading_Jul2026_complex.pdf#p1@40.0,686.7,377.2,15.1"
        files = [
            {
                "rows": [
                    {
                        "date": "2026-07-01",
                        "description": "NEFT",
                        "debit": 100.0,
                        "balance": 100.0,
                        "source": source,
                        "currency_code": "INR",
                        "currency_status": "inferred",
                        "flags": [],
                    }
                ],
                "check": {"row_count": 1, "status": "match", "flags": []},
                "meta": {"filename": "HDFC_MehtaTrading_Jul2026_complex.pdf"},
                "currency": {"currency_code": "INR", "currency_status": "inferred"},
            }
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bank.xlsx"
            write_bank_workbook(path, files)
            sheet = load_workbook(path)["Transactions"]
            self.assertGreaterEqual(sheet.column_dimensions["G"].width, len(source))

    def test_every_pack_writer_fits_the_money_it_prints(self) -> None:
        """Recon, treatment and file review widen their money columns too."""
        from apps.engine.pack.file_review_xlsx import write_file_review_workbook
        from apps.engine.pack.recon_xlsx import write_master_grid
        from apps.engine.pack.treatment_xlsx import write_treatment_workbook

        money = 12345678999.90  # ₹12,34,56,78,999.90 - wider than the old layout
        recon = {
            "rows": [
                {
                    "status": "amount_mismatch",
                    "reason": "the amounts differ",
                    "party": "Mehta Exports Pvt Ltd",
                    "invoice_2b": "MEHTA/26-27/0881",
                    "invoice_books": "MEHTA/26-27/0881",
                    "amount_2b": money,
                    "amount_books": money - 1,
                    "amount_diff": -1.0,
                    "source_2b": "GSTR-2B_July.json#2b.b2b[0].inv[0]",
                    "source_books": "DAYBOOK.xml#row5",
                }
            ],
            "counts": {"amount_mismatch": 1},
            "totals": {"portal_total": money, "books_total": money - 1, "gap": -1.0},
            "decisions": {"counts": {"undecided": 1}},
        }
        treatment = {
            "flags": [
                {
                    "severity": "review",
                    "area": "GST",
                    "title": "Interest on a late payment",
                    "detail": "Interest paid to the department",
                    "basis": "s.50 CGST Act",
                    "law_ref": "s.50 CGST Act, 2017",
                    "observed": {"total": money},
                }
            ],
            "expense_heads": [
                {
                    "head": "Professional fees",
                    "count": 3,
                    "amount": money,
                    "keywords": ["fees", "consulting"],
                    "samples": [{"date": "2026-07-01", "party": "Acme", "narration": "fees"}],
                }
            ],
            "unmapped": {"count": 1, "amount": money, "samples": []},
            "profile": {"summary": "A private limited company"},
        }
        review = {
            "readiness": "gaps",
            "checklist": [
                {
                    "grade": "essential",
                    "label": "Bank statement",
                    "status": "missing",
                    "evidence": "",
                    "why": "Proof of every receipt and payment",
                    "action": "Ask the client",
                }
            ],
            "checks": [],
            "counts": {"essential_missing": 1},
            "profile": {"summary": "A private limited company"},
        }
        identity = {"generated": "08-12-2026 20:17"}
        with tempfile.TemporaryDirectory() as tmp:
            written = [
                write_master_grid(Path(tmp) / "Master_Reconciliation_Grid.xlsx", recon, identity=identity),
                write_treatment_workbook(Path(tmp) / "Treatment_Review.xlsx", treatment, identity=identity),
                write_file_review_workbook(Path(tmp) / "File_Review.xlsx", review, identity=identity),
            ]
            for path in written:
                book = load_workbook(path)
                for sheet in book.worksheets:
                    widths = {
                        key: dimension.width or 0
                        for key, dimension in sheet.column_dimensions.items()
                    }
                    for row in sheet.iter_rows():
                        for cell in row:
                            if not isinstance(cell.value, (int, float)) or isinstance(
                                cell.value, bool
                            ):
                                continue
                            need = rendered_length(cell.value, cell.number_format)
                            self.assertLessEqual(
                                need,
                                widths.get(cell.column_letter, 8.43),
                                f"{path.name}/{sheet.title}!{cell.coordinate}",
                            )


# ---------------------------------------------------------------------------
# 1b. Money: rupee grouping and the sign
# ---------------------------------------------------------------------------
class MoneyFormatTests(unittest.TestCase):
    """Pinned against Excel 16 itself, not against a guess.

    Excel was asked to draw every tier with and without a sign. Two facts came
    back: a conditional format may not have a fourth section, and Excel adds
    the minus for a negative value by itself (a literal '-' in the section
    prints "--₹1.00"). What Excel did *not* do correctly was the 1-lakh tier,
    where the section carried one digit group too many and drew a stray leading
    comma - "₹,1,68,372.50".
    """

    POSITIVE = {
        0: "₹0.00",
        999: "₹999.00",
        99999: "₹99,999.00",
        100000: "₹1,00,000.00",
        168372.5: "₹1,68,372.50",
        999999: "₹9,99,999.00",
        1000000: "₹10,00,000.00",
        9999999: "₹99,99,999.00",
        10000000: "₹1,00,00,000.00",
        12345678: "₹1,23,45,678.00",
        123456789: "₹12,34,56,789.00",
    }

    NEGATIVE = {
        -1: "-₹1.00",
        -1234.5: "-₹1,234.50",
        -99999: "-₹99,999.00",
        -100000: "-₹1,00,000.00",
        -168372.5: "-₹1,68,372.50",
        -10000000: "-₹1,00,00,000.00",
        -123456789: "-₹12,34,56,789.00",
    }

    def test_positive_amounts_keep_the_indian_grouping(self) -> None:
        for value, expected in self.POSITIVE.items():
            self.assertEqual(render_cell_text(value, INR_MONEY_FORMAT), expected, value)

    def test_negative_amounts_carry_a_literal_minus_at_every_tier(self) -> None:
        for value, expected in self.NEGATIVE.items():
            drawn = render_cell_text(value, INR_MONEY_FORMAT)
            self.assertEqual(drawn, expected, value)
            self.assertTrue(drawn.startswith("-₹"), drawn)

    def test_the_lakh_tier_has_no_stray_separator(self) -> None:
        # The defect Excel showed: a fourth digit group in the 1-lakh section
        # drew "₹,1,68,372.50".
        for value in (100000, 168372.5, 9999999):
            self.assertNotIn("₹,", render_cell_text(value, INR_MONEY_FORMAT), value)

    def test_the_format_does_not_spell_its_own_minus(self) -> None:
        """Excel adds the sign; a literal '-' in a conditional section doubles it."""
        self.assertIsNone(re.search(r"(?:^|;)\s*\[[^\]]*\]\s*-", INR_MONEY_FORMAT))
        self.assertNotIn('"₹"-', INR_MONEY_FORMAT)

    def test_zero_is_unchanged(self) -> None:
        self.assertEqual(render_cell_text(0, INR_MONEY_FORMAT), "₹0.00")
        self.assertEqual(render_cell_text(0.0, INR_MONEY_FORMAT), "₹0.00")

    def test_a_negative_is_one_character_wider_so_the_column_must_fit_it(self) -> None:
        self.assertEqual(
            rendered_length(-168372.5, INR_MONEY_FORMAT),
            rendered_length(168372.5, INR_MONEY_FORMAT) + 1,
        )
        self.assertEqual(rendered_length(-168372.5, INR_MONEY_FORMAT), 13)

    def test_a_generated_pack_keeps_the_value_numeric_and_fits_the_minus(self) -> None:
        from apps.engine.pack.recon_xlsx import write_master_grid

        rows = [
            {"status": "amount_mismatch", "amount_diff": -1234.5, "amount_2b": 100000.0},
            {"status": "books_only", "amount_diff": -168372.5, "amount_books": 168372.5},
            {"status": "portal_only", "amount_diff": -10000000.0, "amount_2b": 10000000.0},
            {"status": "matched", "amount_diff": 1234.5, "amount_2b": 1234.5},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Master_Reconciliation_Grid.xlsx"
            write_master_grid(
                path,
                {"rows": rows, "counts": {}, "totals": {"gap": -10125393.0}, "decisions": {}},
                identity={"generated": "08-12-2026 20:17"},
            )
            book = load_workbook(path)
            sheet = book["Grid"]
            headers = [cell.value for cell in sheet[1]]
            column = headers.index("Amount diff") + 1
            for offset, value in enumerate((-1234.5, -168372.5, -10000000.0, 1234.5), start=2):
                cell = sheet.cell(offset, column)
                self.assertIsInstance(cell.value, (int, float))
                self.assertEqual(cell.value, value)
                self.assertEqual(cell.number_format, INR_MONEY_FORMAT)
                width = sheet.column_dimensions[cell.column_letter].width
                self.assertGreaterEqual(
                    width, rendered_length(cell.value, cell.number_format), cell.coordinate
                )
            # The cover's "Money at stake" block shows the shortfall too.
            cover_blob = " ".join(
                str(c.value)
                for row in book["Cover"].iter_rows()
                for c in row
                if isinstance(c.value, (int, float)) and not isinstance(c.value, bool)
            )
            self.assertIn("-10125393", cover_blob)

    def test_a_prose_amount_puts_the_sign_before_the_symbol(self) -> None:
        from apps.engine.pack.formatting import money_text

        self.assertEqual(money_text(-1234.5), "-₹1,234.50")
        self.assertEqual(money_text(1234.5), "₹1,234.50")
        self.assertEqual(money_text(-168372.5), "-₹1,68,372.50")
        self.assertEqual(money_text(None), "")
        self.assertEqual(money_text(""), "")

    def test_the_treatment_sheet_prints_a_negative_threshold_with_the_minus_first(self) -> None:
        from apps.engine.pack.treatment_xlsx import write_treatment_workbook

        treatment = {
            "flags": [
                {
                    "severity": "review",
                    "area": "Bank",
                    "title": "Reversal",
                    "detail": "A payment reversed",
                    "basis": "matched to a credit",
                    "observed": {"total": -1234.5},
                    "threshold": {"amount": -5000},
                }
            ],
            "expense_heads": [],
            "profile": {},
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Treatment_Review.xlsx"
            write_treatment_workbook(path, treatment, identity={"generated": "08-12-2026 20:17"})
            sheet = load_workbook(path)["Treatment notes"]
            headers = [cell.value for cell in sheet[1]]
            amounts = sheet.cell(2, headers.index("Amounts") + 1).value
            limits = sheet.cell(2, headers.index("Working limit") + 1).value
        self.assertIn("-₹1,234.50", str(amounts))
        self.assertNotIn("₹-", str(amounts))
        self.assertIn("-₹5,000.00", str(limits))
        self.assertNotIn("₹-", str(limits))


# ---------------------------------------------------------------------------
# 2. Supplier extraction
# ---------------------------------------------------------------------------
class SupplierNameTests(unittest.TestCase):
    def test_the_label_word_is_not_part_of_the_name(self) -> None:
        from apps.engine.parsers.invoice import _supplier_name

        name = _supplier_name([_line("Supplier name Mehta Exports Pvt Ltd")])
        self.assertEqual(name, "Mehta Exports Pvt Ltd")
        self.assertNotIn("name ", name)
        self.assertNotIn("supplier", name.lower())

    def test_the_printed_capitalisation_is_kept(self) -> None:
        from apps.engine.parsers.invoice import _supplier_name

        self.assertEqual(
            _supplier_name([_line("Supplier: Acme Traders Pvt Ltd")]), "Acme Traders Pvt Ltd"
        )
        self.assertEqual(_supplier_name([_line("Sold by Beta Supplies & Co")]), "Beta Supplies & Co")

    def test_a_gstin_line_is_never_mistaken_for_a_name(self) -> None:
        from apps.engine.parsers.invoice import _supplier_name

        self.assertIsNone(_supplier_name([_line("Supplier GSTIN 27AAPFU0939F1ZV")]))

    def test_the_fixture_invoice_gives_the_name_and_not_the_label(self) -> None:
        from apps.engine.parsers.invoice import parse_invoice_file
        from apps.engine.tests.dump_paths import INVOICES

        path = INVOICES / "Tax_Invoice_Mehta_two_lines.pdf"
        self.assertTrue(path.is_file(), path)
        row = parse_invoice_file(path)["rows"][0]
        self.assertEqual(row["supplier_name"], "Mehta Exports Pvt Ltd")

    def test_an_invoice_with_no_printed_supplier_says_so(self) -> None:
        """A blank supplier cell must never be silent: the row carries the reason."""
        from apps.engine.parsers.invoice import parse_invoice_file
        from apps.engine.tests.dump_paths import INVOICES

        path = INVOICES / "Tax_Invoice_Acme.pdf"
        self.assertTrue(path.is_file(), path)
        row = parse_invoice_file(path)["rows"][0]
        self.assertIsNone(row["supplier_name"])
        self.assertIn("supplier_missing", row["flags"])
        self.assertEqual(row["supplier_gstin"], SUPPLIER_GSTIN)


# ---------------------------------------------------------------------------
# 3. Tax rate
# ---------------------------------------------------------------------------
class TaxRateTests(unittest.TestCase):
    def test_the_implied_rate_lands_on_a_slab(self) -> None:
        from apps.engine.parsers.invoice import implied_tax_rate

        self.assertEqual(implied_tax_rate(10000, 1800), 18)
        self.assertEqual(implied_tax_rate(1000, 50), 5)
        self.assertEqual(implied_tax_rate(400, 12), 3)
        self.assertEqual(implied_tax_rate(1000, 0), 0)

    def test_rounding_on_a_printed_amount_still_lands_on_the_slab(self) -> None:
        from apps.engine.parsers.invoice import implied_tax_rate

        self.assertEqual(implied_tax_rate(1234.56, 222.22), 18)  # 18.0002 %
        self.assertEqual(implied_tax_rate(999.99, 120.00), 12)  # 12.0001 %

    def test_a_non_slab_or_missing_amount_stays_blank(self) -> None:
        from apps.engine.parsers.invoice import implied_tax_rate

        self.assertIsNone(implied_tax_rate(1000, 25))  # 2.5 % is not a GST slab
        self.assertIsNone(implied_tax_rate(1000, 171))  # 17.1 %
        self.assertIsNone(implied_tax_rate(None, 18))
        self.assertIsNone(implied_tax_rate(0, 18))

    def test_an_invoice_with_no_printed_rate_derives_it(self) -> None:
        from apps.engine.parsers.invoice import parse_invoice_file
        from apps.engine.tests.dump_paths import INVOICES

        parsed = parse_invoice_file(INVOICES / "Tax_Invoice_Acme.pdf")
        row = parsed["rows"][0]
        self.assertEqual(row["taxable_value"], 10000.0)
        self.assertEqual(row["tax"], 1800.0)
        self.assertEqual(row["tax_rate"], 18.0)
        self.assertEqual(parsed["line_items"][0]["tax_rate"], 18.0)


# ---------------------------------------------------------------------------
# 4 and 5. Flags carried into the register rows
# ---------------------------------------------------------------------------
class RegisterFlagTests(unittest.TestCase):
    def test_only_the_repeats_are_marked_so_the_count_matches_the_report(self) -> None:
        rows = [
            _invoice(invoice_number="PUR-88"),
            _invoice(invoice_number="PUR-88"),
            _invoice(invoice_number="PUR-91"),
            _invoice(invoice_number="PUR-88"),
        ]
        marked = duplicate_invoice_marks(rows)
        self.assertEqual(marked, {2, 4})
        flagged = flag_register_rows(
            rows, direction="purchase", client_gstin=CLIENT_GSTIN
        )
        with_flag = [row for row in flagged if DUPLICATE_FLAG in row["flags"]]
        self.assertEqual(len(with_flag), len(marked))

    def test_the_register_and_the_report_agree_on_the_duplicate_count(self) -> None:
        rows = [
            _invoice(invoice_number="PUR-88", cgst=None, sgst=None),
            _invoice(invoice_number="PUR-88", cgst=None, sgst=None),
            _invoice(invoice_number="PUR-88", cgst=None, sgst=None),
        ]
        flagged = flag_register_rows(rows, direction="purchase", client_gstin=CLIENT_GSTIN)
        carried = sum(1 for row in flagged if DUPLICATE_FLAG in row["flags"])
        with tempfile.TemporaryDirectory() as dest:
            report = run_preflight(purchase_rows=rows, dest_dir=dest)
        issue = next(item for item in report.issues if item.code == "duplicate_invoice")
        self.assertEqual(carried, issue.count)

    def test_an_existing_string_flag_list_keeps_its_flags(self) -> None:
        rows = [
            _invoice(invoice_number="A", flags=["hsn_length"], cgst=None, sgst=None),
            _invoice(invoice_number="A", flags=["hsn_length"], cgst=None, sgst=None),
        ]
        flagged = flag_register_rows(rows, direction="purchase", client_gstin=CLIENT_GSTIN)
        self.assertEqual(flagged[1]["flags"], ["hsn_length", DUPLICATE_FLAG])

    def test_split_tax_across_two_states_is_flagged(self) -> None:
        row = _invoice()
        self.assertTrue(
            interstate_split_tax(row, direction="purchase", client_gstin=CLIENT_GSTIN)
        )
        flagged = flag_register_rows([row], direction="purchase", client_gstin=CLIENT_GSTIN)
        self.assertIn(INTERSTATE_FLAG, flagged[0]["flags"])

    def test_a_same_state_supply_is_not_flagged(self) -> None:
        row = _invoice()
        self.assertFalse(
            interstate_split_tax(row, direction="purchase", client_gstin=SUPPLIER_GSTIN)
        )

    def test_an_igst_supply_is_not_flagged(self) -> None:
        row = _invoice(cgst=None, sgst=None, igst=1800.0)
        self.assertFalse(
            interstate_split_tax(row, direction="purchase", client_gstin=CLIENT_GSTIN)
        )

    def test_the_sales_side_uses_the_party_as_the_buyer(self) -> None:
        row = {
            "party_gstin": SUPPLIER_GSTIN,
            "invoice_number": "SAL-1",
            "taxable_value": 5000.0,
            "cgst": 450.0,
            "sgst": 450.0,
        }
        self.assertTrue(interstate_split_tax(row, direction="sales", client_gstin=CLIENT_GSTIN))

    def test_the_tax_heads_are_never_rewritten(self) -> None:
        row = _invoice()
        flagged = flag_register_rows([row], direction="purchase", client_gstin=CLIENT_GSTIN)
        self.assertEqual(flagged[0]["cgst"], 900.0)
        self.assertEqual(flagged[0]["sgst"], 900.0)
        self.assertIsNone(flagged[0].get("igst"))

    def test_the_report_explains_the_impossible_split(self) -> None:
        with tempfile.TemporaryDirectory() as dest:
            report = run_preflight(
                purchase_rows=[_invoice()],
                dest_dir=dest,
                client_gstin=CLIENT_GSTIN,
            )
        issue = next(item for item in report.issues if item.code == INTERSTATE_FLAG)
        self.assertEqual(issue.count, 1)
        self.assertIn("IGST", issue.message)
        self.assertIn("supplier state 27", issue.samples[0].detail)
        self.assertIn("buyer state 29", issue.samples[0].detail)

    def test_a_missing_supplier_is_reported_not_invented(self) -> None:
        with tempfile.TemporaryDirectory() as dest:
            report = run_preflight(
                purchase_rows=[_invoice(supplier_name=None)],
                dest_dir=dest,
            )
        issue = next(item for item in report.issues if item.code == "supplier_missing")
        self.assertEqual(issue.count, 1)
        self.assertIn("nothing was invented", issue.message)


# ---------------------------------------------------------------------------
# 6. One timestamp
# ---------------------------------------------------------------------------
class TimestampTests(unittest.TestCase):
    def test_the_generation_token_is_local_wall_clock(self) -> None:
        moment = datetime.now().astimezone()
        token = clock.generation_token(moment)
        self.assertEqual(token[:19], moment.strftime("%Y-%m-%dT%H:%M:%S"))
        self.assertNotIn("+", token)  # the shape the Reports list reads

    def test_an_old_utc_token_still_matches_its_pack(self) -> None:
        """Backwards compatibility: packs already on disk must keep resolving."""
        moment = datetime(2026, 12, 8, 14, 47, 0, tzinfo=timezone.utc)
        legacy = moment.replace(tzinfo=None).isoformat(timespec="microseconds")
        self.assertIn(legacy, clock.generation_aliases(moment))
        self.assertIn(clock.generation_token(moment), clock.generation_aliases(moment))

    def test_the_cover_stamp_is_one_shape(self) -> None:
        moment = datetime(2026, 12, 8, 20, 17, tzinfo=timezone.utc)
        self.assertEqual(clock.display_stamp(moment), clock.as_local(moment).strftime(
            "%d-%m-%Y %H:%M"
        ))
        self.assertRegex(clock.display_stamp(moment), r"^\d{2}-\d{2}-\d{4} \d{2}:\d{2}$")

    def test_the_summary_keeps_the_offset(self) -> None:
        stamp = clock.iso_local(datetime(2026, 12, 8, 14, 47, tzinfo=timezone.utc))
        self.assertRegex(stamp, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$")

    def test_reading_a_summary_prefers_the_offset_then_the_old_token(self) -> None:
        moment = datetime(2026, 12, 8, 20, 17, tzinfo=clock.as_local().tzinfo)
        self.assertEqual(
            clock.summary_stamp({"generated_at": clock.iso_local(moment)}),
            moment.replace(microsecond=0).isoformat(),
        )
        # A pack written before this change only carries the UTC token.
        legacy = {"generation": "2026-12-08T14:47:00.000000"}
        self.assertEqual(
            clock.summary_stamp(legacy),
            clock.as_local(datetime(2026, 12, 8, 14, 47, tzinfo=timezone.utc))
            .replace(microsecond=0)
            .isoformat(),
        )
        self.assertEqual(clock.summary_stamp({}), "")
        self.assertEqual(clock.summary_stamp(None), "")
        self.assertEqual(clock.summary_stamp({"generation": "not a time"}), "")

    def test_an_old_pack_on_disk_still_matches_its_database_row(self) -> None:
        from types import SimpleNamespace

        from apps.engine.pipeline import _generation, _same_generation

        created = datetime(2026, 12, 8, 14, 47, tzinfo=timezone.utc)
        # What an older build wrote: UTC, timezone stripped.
        legacy = {"generation": created.replace(tzinfo=None).isoformat(timespec="microseconds")}
        self.assertTrue(_same_generation(SimpleNamespace(created_at=created), legacy))
        # SQLite hands the row back naive; it must still match.
        self.assertTrue(
            _same_generation(SimpleNamespace(created_at=created.replace(tzinfo=None)), legacy)
        )
        # A pack written now carries the local token.
        self.assertTrue(
            _same_generation(SimpleNamespace(created_at=created), {"generation": _generation(created)})
        )
        # A different moment is still a different pack.
        self.assertFalse(
            _same_generation(
                SimpleNamespace(created_at=created),
                {"generation": "2026-12-08T14:47:01.000000"},
            )
        )

    def test_a_writer_prints_the_stamp_it_was_handed(self) -> None:
        from apps.engine.pack.style import cover_identity

        self.assertEqual(
            cover_identity({"generated": "08-12-2026 20:17"})["generated"],
            "08-12-2026 20:17",
        )
        # An ISO moment is converted to the cover's own display shape, in local
        # time, so two writers cannot disagree about the clock.
        iso = clock.iso_local(datetime(2026, 12, 8, 14, 47, tzinfo=timezone.utc))
        self.assertEqual(
            cover_identity({"generated_at": iso})["generated"],
            clock.display_stamp(datetime(2026, 12, 8, 14, 47, tzinfo=timezone.utc)),
        )

    def test_the_preflight_cover_prints_the_pack_clock_not_utc(self) -> None:
        from apps.engine.pack.preflight_xlsx import write_preflight_report

        report = PreflightReport(
            issues=(), generated_at="2026-12-08T14:47:00+00:00"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Preflight_Report.xlsx"
            write_preflight_report(
                path, report, identity={"generated": "08-12-2026 20:17"}
            )
            cover = load_workbook(path)["Contents"]
            text = " ".join(
                str(cell.value) for row in cover.iter_rows() for cell in row if cell.value
            )
        self.assertIn("generated 08-12-2026 20:17", text)

    def test_a_lone_report_still_prints_a_local_stamp(self) -> None:
        from apps.engine.pack.preflight_xlsx import _report_stamp

        self.assertEqual(_report_stamp(PreflightReport(generated_at="2026-12-08T14:47:00+00:00")),
                         clock.display_stamp(datetime(2026, 12, 8, 14, 47, tzinfo=timezone.utc)))
        self.assertEqual(_report_stamp(PreflightReport()), "")
        self.assertEqual(_report_stamp(PreflightReport(generated_at="nonsense")), "")


# ---------------------------------------------------------------------------
# 7. Row-count wording
# ---------------------------------------------------------------------------
class CoverCountTests(unittest.TestCase):
    def _cover_text(self, path: Path) -> str:
        cover = load_workbook(path)["Contents"]
        return " ".join(
            str(cell.value) for row in cover.iter_rows() for cell in row if cell.value
        )

    def test_the_purchase_cover_names_what_each_count_counts(self) -> None:
        invoices = [_invoice(invoice_number="PUR-1"), _invoice(invoice_number="PUR-2")]
        items = [
            {"invoice_number": "PUR-1", "description": "A", "amount": 1.0},
            {"invoice_number": "PUR-1", "description": "B", "amount": 1.0},
            {"invoice_number": "PUR-2", "description": "C", "amount": 1.0},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Purchase_Register_Extracted.xlsx"
            write_purchase_workbook(
                path, invoices, items, PURCHASE_COLS, LINE_COLS,
                identity={"generated": "08-12-2026 20:17"},
            )
            text = self._cover_text(path)
        self.assertIn("2 invoices · 3 line items", text)
        self.assertNotIn("5 rows", text)

    def test_a_single_sheet_cover_still_counts_rows(self) -> None:
        from apps.engine.pack.table_xlsx import write_table

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "Sales_Register_Extracted.xlsx"
            write_table(
                path, "Sales register", [_invoice()], PURCHASE_COLS,
                identity={"generated": "08-12-2026 20:17"},
            )
            self.assertIn("1 row", self._cover_text(path))


# ---------------------------------------------------------------------------
# 9. The GST return message names both GSTINs
# ---------------------------------------------------------------------------
class GstReturnMessageTests(unittest.TestCase):
    def test_a_wrong_client_names_both_gstins(self) -> None:
        from apps.engine.parsers.gstr import gst_return_identity_issue

        parsed = {
            "declared_gstins": ["29AABCR9603R1ZM"],
            "declared_periods": ["072026"],
        }
        code, message = gst_return_identity_issue(parsed, CLIENT_GSTIN, "Jul 2026")
        self.assertEqual(code, "gstr_wrong_client")
        self.assertIn("29AABCR9603R1ZM", message)
        self.assertIn(CLIENT_GSTIN, message)
        # The review sheet and the pre-flight drill-down both truncate at 160.
        self.assertLessEqual(len(message), 160)


if __name__ == "__main__":
    unittest.main()
