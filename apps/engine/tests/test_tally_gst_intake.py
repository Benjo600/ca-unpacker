"""A Tally daybook and a matching GST return produce financial fields, not just labels."""
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook

from apps.engine.clients import create_client
from apps.engine.db import ExtractedRow, get_session, reset_engine
from apps.engine.dump import ingest_paths, start_job
from apps.engine.periods import create_period
from apps.engine.pipeline import get_period_pack

CLIENT = "29AABCR9603R1ZM"
VENDOR = "27AAPFU0939F1ZV"


def _ledger(name, amount, flag=""):
    return f"""
    <ALLLEDGERENTRIES.LIST><LEDGERNAME>{name}</LEDGERNAME>
    <AMOUNT>{amount}</AMOUNT>{flag}</ALLLEDGERENTRIES.LIST>
    """


def _voucher(reference, ledgers):
    return f"""
    <VOUCHER VCHTYPE="Purchase"><DATE>20260712</DATE>
    <VOUCHERNUMBER>{reference}</VOUCHERNUMBER><PARTYLEDGERNAME>Ledger Vendor</PARTYLEDGERNAME>
    <PARTYGSTIN>{VENDOR}</PARTYGSTIN><TAXABLEVALUE>1000</TAXABLEVALUE>
    {''.join(ledgers)}</VOUCHER>
    """


def _xlsx_row(path, invoice):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        for sheet in book.worksheets:
            rows = iter(sheet.values)
            headers = next(rows, ())
            if "Invoice no" not in headers:
                continue
            pos = headers.index("Invoice no")
            for row in rows:
                if row[pos] == invoice:
                    return dict(zip(headers, row))
    finally:
        book.close()
    raise AssertionError(f"Missing invoice {invoice} in {path}")


def test_tally_voucher_total_and_portal_fields_reach_client_workbooks(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "test-library"))
    reset_engine()
    try:
        client = create_client("Synthetic Recipient", gstin=CLIENT)
        period = create_period(client["id"], "Jul 2026")
        xml = tmp_path / "Tally_Daybook.xml"
        tax, expense = _ledger("Input IGST @ 18%", 180), _ledger("Goods Purchases", 1000)
        party = _ledger("Ledger Vendor", -1180, "<ISPARTYLEDGER>Yes</ISPARTYLEDGER>")
        xml.write_text("<ENVELOPE><BODY>" + _voucher("BOOK-101", (tax, expense, party))
                       + _voucher("BOOK-102", (expense, tax)) + "</BODY></ENVELOPE>", encoding="utf-8")
        gst = tmp_path / "GSTR-2B_July.json"
        gst.write_text(json.dumps({"data": {"gstin": CLIENT, "rtnprd": "072026", "docdata": {"b2b": [
            {"ctin": VENDOR, "trdnm": "Ledger Vendor", "inv": [
                {"inum": "BOOK-101", "dt": "12-07-2026", "val": 1180, "txval": 1000, "iamt": 180},
            ]}
        ]}}}), encoding="utf-8")
        ingest_paths(start_job(period["id"])["id"], [str(xml), str(gst)])
        with get_session() as session:
            extracts = session.query(ExtractedRow).filter_by(period_id=period["id"]).all()
            data = {(row.kind, payload["invoice_number"]): payload
                    for row in extracts if (payload := json.loads(row.payload_json)).get("invoice_number")}
        books = data[("tally", "BOOK-101")]
        assert (books["invoice_value"], books["amount_signed"], books["igst"]) == (1180, -1180, 180)
        ambiguous = data[("tally", "BOOK-102")]
        assert ambiguous["invoice_value"] is None
        assert "voucher_total_unverified" in ambiguous["flags"]
        portal = data[("gstr_2b", "BOOK-101")]
        assert (portal["gstin"], portal["invoice_value"], portal["taxable"], portal["igst"]) == (VENDOR, 1180, 1000, 180)

        pack = get_period_pack(period["id"])
        outputs = {item["key"]: Path(item["path"]) for item in pack["outputs"]}
        purchase = _xlsx_row(outputs["purchase"], "BOOK-101")
        assert (purchase["Invoice value"], purchase["Taxable"], purchase["IGST"]) == (1180, 1000, 180)
        assert _xlsx_row(outputs["purchase"], "BOOK-102")["Invoice value"] is None
        gst_row = _xlsx_row(outputs["gstr_2b"], "BOOK-101")
        assert (gst_row["Taxable"], gst_row["IGST"]) == (1000, 180)
    finally:
        reset_engine()


@pytest.mark.parametrize(
    "ledgers,explicit_total,expected",
    [
        ((_ledger("Input IGST", 180), _ledger("ledger vendor", -1180)), "", -1180),
        ((_ledger("Vendor Account", -1180, "<ISPARTYLEDGER>Yes</ISPARTYLEDGER>"),), "", -1180),
        ((_ledger("Ledger Vendor", -1180), _ledger("Other Vendor", -400,
          "<ISPARTYLEDGER>Yes</ISPARTYLEDGER>")), "", None),
        ((_ledger("Unrelated tax", 180),), "<AMOUNT>-1180</AMOUNT>", -1180),
    ],
)
def test_tally_uses_only_supported_voucher_total_evidence(tmp_path, ledgers, explicit_total, expected):
    from apps.engine.parsers.tally import parse_tally_file

    source = tmp_path / "tally.xml"
    voucher = _voucher("BOOK-103", ledgers).replace("</VOUCHER>", explicit_total + "</VOUCHER>")
    source.write_text("<ENVELOPE>" + voucher + "</ENVELOPE>", encoding="utf-8")
    row, = parse_tally_file(source)["rows"]
    assert row["amount_signed"] == expected
    assert ("voucher_total_unverified" in row["flags"]) == (expected is None)
