from __future__ import annotations

from datetime import timedelta

import pytest

from apps.engine.clients import create_client, delete_client
from apps.engine.db import (
    Client, Period, ReconAuditEvent, ReconException, ReconMatch, ReconRecordLink,
    ReconRuleSet, ReconRun, get_session, reset_engine, utcnow,
)
from apps.engine.periods import create_period, delete_period
from apps.engine.recon_service import (
    _latest_rule_set, _resolve_rules, get_exception_detail, get_exceptions,
    get_match_detail, get_ruleset, get_run, list_rule_sets, list_runs, save_rule_set,
)


@pytest.fixture(autouse=True)
def library(monkeypatch, tmp_path):
    reset_engine()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    yield
    reset_engine()


def _rule(client_id):
    return save_rule_set({
        "name": "Client-specific", "workflow_id": "gst_2b_purchase_register", "client_id": client_id,
    })


def _run(client_id, period_id, created_at=None, status="completed"):
    with get_session() as session:
        row = ReconRun(
            run_uuid=f"synthetic-{client_id}-{period_id}-{status}",
            client_id=client_id, period_id=period_id, workflow_id="gst_2b_purchase_register",
            created_at=created_at or utcnow(), status=status,
        )
        session.add(row)
        session.flush()
        match = ReconMatch(run_id=row.id)
        session.add(match)
        session.flush()
        exception = ReconException(run_id=row.id, match_id=match.id)
        session.add(exception)
        session.flush()
        session.add_all([
            ReconAuditEvent(run_id=row.id, match_id=match.id, exception_id=exception.id),
            ReconRecordLink(run_id=row.id, match_id=match.id),
        ])
        ids = row.id, match.id, exception.id
        session.commit()
        return ids


def test_deleting_workspace_clears_only_its_reconciliation_and_reserves_ids():
    first = create_client("First")
    second = create_client("Second")
    p1 = create_period(first["id"], "Aug 2026")
    p2 = create_period(second["id"], "Aug 2026")
    first_run, _, _ = _run(first["id"], p1["id"])
    second_run, _, _ = _run(second["id"], p2["id"])
    first_rule = _rule(first["id"])
    second_rule = _rule(second["id"])

    delete_period(p2["id"])
    delete_client(second["id"])
    newer = create_client("Fresh")
    p3 = create_period(newer["id"], "Aug 2026")
    assert newer["id"] > second["id"]
    assert p3["id"] > p2["id"]
    assert [r["id"] for r in list_runs()["runs"]] == [first_run]
    assert [r["id"] for r in list_rule_sets()["rulesets"]] == [first_rule["id"]]

    with get_session() as session:
        assert session.get(ReconRun, second_run) is None
        assert session.get(ReconRuleSet, second_rule["id"]) is None
        for model in (ReconAuditEvent, ReconException, ReconMatch, ReconRecordLink):
            assert session.query(model).filter_by(run_id=second_run).count() == 0
            assert session.query(model).filter_by(run_id=first_run).count() == 1


def test_legacy_reused_ids_do_not_expose_or_apply_old_data():
    client = create_client("New owner of recycled ID")
    period = create_period(client["id"], "Aug 2026")
    old_time = utcnow() - timedelta(days=60)
    run_id, match_id, exception_id = _run(client["id"], period["id"], old_time)
    with get_session() as session:
        row = ReconRuleSet(
            name="Old owner rule", client_id=client["id"],
            workflow_id="gst_2b_purchase_register", created_at=old_time,
        )
        session.add(row)
        session.flush()
        ruleset_id = row.id
        session.commit()
        assert _latest_rule_set(session, "gst_2b_purchase_register", client["id"]) is None
        with pytest.raises(ValueError):
            _resolve_rules(session, "gst_2b_purchase_register", client["id"], ruleset_id)

    assert list_runs()["runs"] == []
    assert get_exceptions()["exceptions"] == []
    assert list_rule_sets()["rulesets"] == []
    for read, identifier in (
        (get_run, run_id), (get_match_detail, match_id),
        (get_exception_detail, exception_id), (get_ruleset, ruleset_id),
    ):
        with pytest.raises(ValueError):
            read(identifier)

    delete_client(client["id"])
    with get_session() as session:
        # Don't destroy ambiguous legacy rows during migration or a later delete.
        assert session.get(ReconRun, run_id) is not None
        assert session.get(ReconRuleSet, ruleset_id) is not None


def test_cross_client_rule_selection_is_refused():
    first = create_client("First")
    second = create_client("Second")
    ruleset = _rule(first["id"])
    with get_session() as session:
        with pytest.raises(ValueError, match="not available for this client"):
            _resolve_rules(session, "gst_2b_purchase_register", second["id"], ruleset["id"])


def test_deletion_waits_for_active_reconciliation():
    client = create_client("First")
    period = create_period(client["id"], "Aug 2026")
    _run(client["id"], period["id"], status="running")
    with pytest.raises(ValueError, match="still running"):
        delete_period(period["id"])
    with pytest.raises(ValueError, match="still running"):
        delete_client(client["id"])
    with get_session() as session:
        assert session.get(Client, client["id"]) is not None
        assert session.get(Period, period["id"]) is not None
