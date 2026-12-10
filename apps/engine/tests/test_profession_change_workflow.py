"""Profession changes must refresh checks without relabeling saved evidence."""
from __future__ import annotations

from pathlib import Path

import pytest

from apps.engine.clients import get_client, update_client_profile
from apps.engine.periods import get_period
from apps.engine.pipeline import get_period_pack, open_pack_path, parse_period
from apps.engine.settings import set_default_profession
from apps.engine.tests.test_pack_integrity import _make_period, workspace


def _items(pack, profession):
    assert pack["file_review"]["profile"]["profession_key"] == profession
    return {item["key"] for item in pack["file_review"]["checklist"]}


def test_changed_default_and_client_override_use_correct_document_checks(workspace):
    _, source = workspace
    set_default_profession("ca_firm")
    period_id = _make_period("Synthetic profession review", source)
    first = get_period_pack(period_id)
    assert "engagement_letter" in _items(first, "ca_firm")
    assert isinstance(first["evidence_review"], dict)
    review_file = Path(open_pack_path(period_id, "file_review"))
    old_workbook = review_file.read_bytes()

    set_default_profession("lawyer")
    stale = get_period_pack(period_id)
    assert stale["profile_review_stale"]
    assert stale["evidence_review"] is None
    assert stale["file_review"] == first["file_review"]
    assert stale["treatment"] == first["treatment"]
    assert {"file_review", "treatment"}.isdisjoint(item["key"] for item in stale["outputs"])
    assert Path(open_pack_path(period_id, "bank")).exists()
    with pytest.raises(ValueError, match="not available"):
        open_pack_path(period_id, "file_review")
    assert review_file.read_bytes() == old_workbook

    parse_period(period_id)
    lawyer = _items(get_period_pack(period_id), "lawyer")
    assert "matter_fee_register" in lawyer and "engagement_letter" not in lawyer

    client_id = get_period(period_id)["client_id"]
    assert get_client(client_id)["profile"]["profession_key"] == ""
    update_client_profile(client_id, {"profession_key": "salaried"})
    assert get_period_pack(period_id)["profile_review_stale"]

    parse_period(period_id)
    salaried = _items(get_period_pack(period_id), "salaried")
    assert "payslips" in salaried and "matter_fee_register" not in salaried
    assert "sales_record" not in salaried and "expense_bills" not in salaried
    set_default_profession("transporter")
    assert _items(get_period_pack(period_id), "salaried") == salaried

    update_client_profile(client_id, {})
    parse_period(period_id)
    transporter = _items(get_period_pack(period_id), "transporter")
    assert "freight_trip_register" in transporter and "payslips" not in transporter
