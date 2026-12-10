import json
from types import SimpleNamespace

import pytest

from apps.engine.evidence_review import build_review, read_review, source_signature

ACCOUNT = "123456789012"
INR = {"currency_code": "INR", "currency_status": "confirmed"}


def bank(name, rows, **meta):
    return {"meta": {"filename": name, "account_number": ACCOUNT, "ifsc": "TEST0000123", **meta},
            "currency": INR, "rows": rows, "check": {}}


def cash_row(amount=300000):
    return {"date": "2026-07-10", "credit": amount, "description": "Cash deposit", "source": "bank.pdf#p2"}


def contra(amount=180000):
    return {"date": "15-07-2026", "voucher_number": "C14", "source": "books.xml",
            "review_source": "books.xml#voucher4", "review_cash_deposit":
            {"account": ACCOUNT, "currency": "INR", "amount": amount}}


def rule(report, key):
    return [finding for finding in report["findings"] if finding["rule_id"] == key]


def test_cash_difference_reports_both_sources_not_taxable_income():
    statement = bank("bank.pdf", [cash_row()])
    report = build_review(bank_files=[statement], books_rows=[contra()])
    (finding,) = rule(report, "cash_deposit_support")
    assert finding["state"] == "review"
    assert finding["sources"] == ["bank.pdf#p2", "books.xml#voucher4"]
    assert "300,000.00" in finding["detail"] and "180,000.00" in finding["detail"]
    assert "120,000.00" in finding["detail"]
    assert ACCOUNT not in json.dumps(report)
    assert statement["rows"][0] == cash_row()


def test_cash_requires_account_currency_and_non_overlapping_records():
    statement = bank("bank.pdf", [cash_row(), cash_row()])
    (finding,) = rule(build_review(bank_files=[statement], books_rows=[contra()]), "cash_deposit_support")
    assert finding["state"] == "needs_evidence"
    assert "No difference" in finding["detail"]
    statement = bank("bank.pdf", [cash_row()], account_number="XXXX9012")
    (finding,) = rule(build_review(bank_files=[statement], books_rows=[contra()]), "cash_deposit_support")
    assert "No combined amount" in finding["detail"]
    invented = bank("bank.pdf", [{**cash_row(), "needs_approval": True}])
    assert not rule(build_review(bank_files=[invented], books_rows=[contra()]), "cash_deposit_support")


def test_cash_amount_from_classified_tally_contra_has_a_voucher_pointer(tmp_path):
    from apps.engine.parsers.tally import parse_tally_file

    fixture = tmp_path / "Tally.xml"
    fixture.write_text(f"""<ENVELOPE><VOUCHER VCHTYPE="Contra"><DATE>20260715</DATE>
    <VOUCHERNUMBER>C14</VOUCHERNUMBER><NARRATION>Cash deposited at branch</NARRATION>
    <CURRENCYNAME>INR</CURRENCYNAME><ALLLEDGERENTRIES.LIST><LEDGERNAME>Cash</LEDGERNAME>
    <AMOUNT>180000</AMOUNT></ALLLEDGERENTRIES.LIST><ALLLEDGERENTRIES.LIST>
    <LEDGERNAME>Bank A/C {ACCOUNT}</LEDGERNAME><AMOUNT>-180000</AMOUNT>
    </ALLLEDGERENTRIES.LIST></VOUCHER></ENVELOPE>""")
    (row,) = parse_tally_file(fixture)["rows"]
    assert row["review_cash_deposit"] == {"account": ACCOUNT, "currency": "INR", "amount": 180000}
    assert row["review_source"] == "Tally.xml#voucher1"
    fixture.write_text(fixture.read_text().replace("Cash deposited at branch", "Cash withdrawal"))
    assert "review_cash_deposit" not in parse_tally_file(fixture)["rows"][0]


def test_card_purchases_are_not_compared_to_bank_settlement():
    debit = {"date": "02-07-2026", "debit": 90000,
             "description": "Credit card payment ending 4111", "source": "bank.pdf#p2"}
    credit = {"date": "04-07-2026", "credit": 90000,
              "description": "Payment received", "source": "card.pdf#p2"}
    purchase = {"date": "02-07-2026", "debit": 60000,
                "description": "Equipment purchase", "source": "card.pdf#p1"}
    statement = bank("bank.pdf", [debit])
    card = bank("card.pdf", [credit, purchase], document_type="credit_card", card_last4="4111")
    assert not rule(build_review(bank_files=[statement, card]), "card_payment_link")
    credit["credit"] = 70000
    (finding,) = rule(build_review(bank_files=[statement, card]), "card_payment_link")
    assert finding["state"] == "needs_evidence"
    assert "20,000.00" in finding["detail"] and "60,000.00" not in finding["detail"]
    assert finding["sources"] == ["bank.pdf#p2", "card.pdf#p2"]
    credit["credit"] = 90000
    assert len(rule(build_review(bank_files=[bank("bank.pdf", [debit, debit]), card]), "card_payment_link")) == 2


def test_statement_gap_needs_distinct_dated_ranges_and_printed_balances():
    april = bank("apr.pdf", [{"date": "30-04-2026"}])
    june = bank("jun.pdf", [{"date": "01-06-2026"}])
    april["check"] = {"opening_balance": 0, "stated_closing": 80000}
    june["check"] = {"opening_balance": 120000, "stated_closing": 150000}
    (finding,) = rule(build_review(bank_files=[april, june]), "statement_boundary")
    assert "40,000.00" in finding["detail"] and "possible" in finding["detail"]
    assert finding["sources"] == ["apr.pdf", "jun.pdf"]
    june["check"]["opening_inferred"] = True
    assert not rule(build_review(bank_files=[april, june]), "statement_boundary")


def test_gst_review_and_unverified_inputs_never_claim_compliance():
    f = SimpleNamespace(parse_outcome="failed", original_name="tax.pdf", parse_reason_message="Unread")
    row = {"status": "books_only", "amount_books": 500,
           "source_books_all": ["invoice.pdf#p4"], "reason": "No match in the supplied portal records"}
    report = build_review(files=[f], recon_rows=[row])
    assert report["kind"] == "advisory"
    assert report["finding_counts"] == {"needs_evidence": 1, "review": 1}
    assert rule(report, "gst_purchase_support")[0]["sources"] == ["invoice.pdf#p4"]
    unverified = rule(report, "document_unverified")[0]
    # The collapsed row has to say which document it is about, or ten findings
    # read as ten copies of one sentence.
    assert unverified["title"] == "tax.pdf — a source was not verified"
    assert unverified["state"] == "needs_evidence"
    assert unverified["detail"] == "Unread"


def test_unverified_source_without_a_name_still_reads_as_a_sentence():
    f = SimpleNamespace(parse_outcome="unclassified", original_name="", parse_reason_message="")
    report = build_review(files=[f])
    (finding,) = rule(report, "document_unverified")
    assert finding["title"] == "A source was not verified"
    assert finding["detail"] == "This document has no verified extracted data."


def test_snapshot_is_not_current_when_a_source_is_removed_or_replaced():
    source = SimpleNamespace(id=1, content_sha256="first", storage_key="1/1/name.pdf",
                             detected_kind="bank", override_kind=None, currency_override=None,
                             parse_outcome="processed", processed_at=None)
    report = build_review(files=[source])
    report["source_signature"] = source_signature([source])
    raw = json.dumps(report)
    assert read_review(raw, [source])
    assert read_review(raw, []) is None
    source.content_sha256 = "replacement"
    assert read_review(raw, [source]) is None


def test_review_snapshot_stays_private_and_dashboard_flags_stale_data(tmp_path, monkeypatch):
    from pathlib import Path
    from apps.engine import pipeline
    from apps.engine.clients import create_client
    from apps.engine.dashboard import get_dashboard
    from apps.engine.db import StoredFile, get_session, reset_engine
    from apps.engine.dump import start_job
    from apps.engine.library import files_root
    from apps.engine.periods import create_period

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    reset_engine()
    try:
        client = create_client("Synthetic Ravi")
        period = create_period(client["id"], "Jul 2026")
        job = start_job(period["id"])
        library_copy = files_root() / "ravi.txt"
        library_copy.write_text("synthetic statement placeholder; parser mocked")
        with get_session() as session:
            stored = StoredFile(job_id=job["id"], period_id=period["id"], detected_kind="bank",
                                original_name="bank.pdf", storage_key="ravi.txt", size=20)
            session.add(stored)
            session.commit()
            file_id = stored.id

        def fake_dispatch(stored, path, kind):
            data = bank("bank.pdf", [cash_row()], account_number=ACCOUNT)
            data["check"] = {"opening_balance": 0, "stated_closing": 300000, "status": "match", "row_count": 1}
            return data["rows"], data

        monkeypatch.setattr(pipeline, "_dispatch_stored", fake_dispatch)
        output = pipeline.parse_period(period["id"])
        assert not output.get("blocked")
        view = pipeline.get_period_pack(period["id"])
        assert view["evidence_review"]["findings"][0]["rule_id"] == "cash_deposit_support"
        external = json.loads((Path(view["path"]) / "pack_summary.json").read_text(encoding="utf-8"))
        assert "evidence_review" not in external
        assert not any("Cash deposits need supporting records" in str(v) for v in external.values())
        queue = get_dashboard()["evidence_queue"]
        assert queue[0]["checked"] and queue[0]["needs_evidence"] == 1
        with get_session() as session:
            session.get(StoredFile, file_id).content_sha256 = "changed"
            session.commit()
        assert not get_dashboard()["evidence_queue"][0]["checked"]
        assert pipeline.get_period_pack(period["id"])["evidence_review"] is None
    finally:
        reset_engine()
