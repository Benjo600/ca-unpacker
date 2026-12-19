"""Persistence, workflow orchestration and investigation services.

The matching algorithms live in :mod:`apps.engine.recon_engine`.  This module
owns database transactions, rule snapshots, run history, exceptions, manual
decisions and the audit trail.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Iterable, Mapping, Sequence

from sqlalchemy import and_, func, or_, select, text

from apps.engine.db import (
    Client,
    ExtractedRow,
    Period,
    ReconAuditEvent,
    ReconException,
    ReconMatch,
    ReconRecordLink,
    ReconRuleSet,
    ReconRun,
    StoredFile,
    get_session,
)
from apps.engine.recon_datasets import (
    WORKFLOWS,
    WORKFLOW_BY_ID,
    dataset_payload,
    dataset_sources,
    datasets_for_period,
    financial_year,
    period_meta,
    workflow_definition,
)
from apps.engine.recon_engine import (
    CLASSIFICATION_LABELS,
    DEFAULT_RULES,
    ENGINE_VERSION,
    EXCEPTION_LABELS,
    RELEASED_MATCH_REASON,
    STATUS_LABELS,
    compare_pair,
    match_dataset,
    normalise_rules,
    normalize_currency,
    public_reason_code,
    rule_summary,
    sanitise_rules,
)
from apps.engine.timestamps import iso_local

RESOLVED_EXCEPTION_STATUSES = {
    "resolved",
    "approved",
    "timing_difference",
    "approved_adjustment",
    "closed",
}
OPEN_EXCEPTION_STATUSES = {"open", "investigating", "assigned", "reopened"}
EXCEPTION_STATUSES = (
    "open",
    "investigating",
    "assigned",
    "resolved",
    "approved",
    "timing_difference",
    "approved_adjustment",
    "reopened",
    "closed",
)
RUN_STATUSES = ("queued", "running", "completed", "failed", "cancelled")
MATCHED_STATUSES = {"matched", "accepted", "manual", "timing_difference", "approved_adjustment"}
PROPOSED_STATUSES = {"proposed"}
UNMATCHED_STATUSES = {"unmatched"}
DUPLICATE_STATUSES = {"duplicate"}
REVERSAL_STATUSES = {"reversal_candidate"}

PACK_MARKER_ACCEPTED = "pack_decision_accepted"
PACK_MARKER_REJECTED = "pack_decision_rejected"
PACK_MARKER_CLEARED = "pack_decision_cleared"
PACK_MARKER_ACTIONS = (
    PACK_MARKER_ACCEPTED,
    PACK_MARKER_REJECTED,
    PACK_MARKER_CLEARED,
)
_PACK_MARKER_DECISIONS = {
    PACK_MARKER_ACCEPTED: "accepted",
    PACK_MARKER_REJECTED: "rejected",
    PACK_MARKER_CLEARED: None,
}
_PACK_MARKER_DEFAULT_REASONS = {
    PACK_MARKER_ACCEPTED: "Accepted in the monthly pack.",
    PACK_MARKER_REJECTED: "Rejected in the monthly pack.",
    PACK_MARKER_CLEARED: "Decision cleared in the monthly pack.",
}

_EXECUTION_LOCK = threading.RLock()
_RUN_THREADS: set[threading.Thread] = set()
_RUN_THREADS_LOCK = threading.Lock()
_CANCELLED_RUNS: set[int] = set()
_CANCELLED_LOCK = threading.Lock()


class ReconciliationCancelled(Exception):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _local_iso(value: datetime | None) -> str | None:
    """Presentation helper: DB keeps UTC, API reports local time with offset."""
    return iso_local(value) if value is not None else None


def _json_load(text: str | None, fallback):
    try:
        value = json.loads(text or "")
    except (TypeError, ValueError, json.JSONDecodeError):
        return fallback
    return value


def _json_dump(value: Any, *, strict: bool = False) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        default=str,
        separators=(",", ":"),
        allow_nan=not strict,
    )


def _actor(value: str | None) -> str:
    return str(value or "").strip() or "local user"


def _require_reason(value: str | None, action: str) -> str:
    reason = str(value or "").strip()
    if len(reason) < 3:
        raise ValueError(f"Record a reason before you {action}.")
    return reason


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _decode(row: ReconMatch) -> dict:
    return {
        "id": row.id,
        "run_id": row.run_id,
        "ordinal": row.ordinal,
        "classification": row.classification,
        "classification_label": CLASSIFICATION_LABELS.get(
            row.classification, row.classification.replace("_", " ").title()
        ),
        "status": row.status,
        "status_label": STATUS_LABELS.get(row.status, row.status.replace("_", " ").title()),
        "match_type": row.match_type,
        "confidence": row.confidence,
        "requires_review": bool(row.requires_review),
        "reason_code": public_reason_code(row.reason_code),
        "explanation": row.explanation,
        "matched_fields": _json_load(row.matched_fields_json, []),
        "differences": _json_load(row.differences_json, {}),
        "tolerances": _json_load(row.tolerances_json, []),
        "exception_categories": _json_load(row.exception_categories_json, []),
        "allocations": _json_load(row.allocations_json, []),
        "candidates": _json_load(row.candidates_json, []),
        "left": _json_load(row.left_records_json, []),
        "right": _json_load(row.right_records_json, []),
        "left_ids": _json_load(row.left_row_ids_json, []),
        "right_ids": _json_load(row.right_row_ids_json, []),
        "left_amount": row.left_amount,
        "right_amount": row.right_amount,
        "difference_amount": row.difference_amount,
        "currency": row.currency or "",
        "decided_by": row.decided_by,
        "decided_at": _local_iso(row.decided_at),
        "decision_reason": row.decision_reason,
        "is_superseded": bool(row.is_superseded),
        "created_at": _local_iso(row.created_at),
    }


def _sanitise_rule_snapshot(raw: Any) -> dict:
    if not isinstance(raw, Mapping):
        return {}
    snapshot = dict(raw)
    if "config" in snapshot:
        snapshot["config"] = sanitise_rules(
            snapshot.get("config") if isinstance(snapshot.get("config"), Mapping) else {}
        )
    return snapshot


def _decode_run(row: ReconRun) -> dict:
    return {
        "id": row.id,
        "run_uuid": row.run_uuid,
        "client_id": row.client_id,
        "client_name": row.client_name,
        "period_id": row.period_id,
        "period_label": row.period_label,
        "financial_year": row.financial_year,
        "workflow_id": row.workflow_id,
        "workflow_label": row.workflow_label,
        "status": row.status,
        "completion_status": row.completion_status,
        "progress": row.progress,
        "actor": row.actor or "",
        "counts": _json_load(row.counts_json, {}),
        "totals": _json_load(row.totals_json, {}),
        "checks": _json_load(row.checks_json, []),
        "source_files": _json_load(row.source_files_json, []),
        "source_dataset_ids": _json_load(row.source_dataset_ids_json, {}),
        "ruleset_id": row.ruleset_id,
        "ruleset_version": row.ruleset_version,
        "rules_snapshot": _sanitise_rule_snapshot(
            _json_load(row.rules_snapshot_json, {})
        ),
        "error_message": row.error_message or "",
        "parent_run_id": row.parent_run_id,
        "input_hash": row.input_hash or "",
        "started_at": _local_iso(row.started_at),
        "completed_at": _local_iso(row.completed_at),
        "created_at": _local_iso(row.created_at),
    }


def _decode_exception(row: ReconException) -> dict:
    return {
        "id": row.id,
        "run_id": row.run_id,
        "match_id": row.match_id,
        "category": row.category,
        "category_label": EXCEPTION_LABELS.get(
            row.category, row.category.replace("_", " ").title()
        ),
        "status": row.status,
        "severity": row.severity,
        "title": row.title,
        "description": row.description,
        "amount": row.amount,
        "currency": row.currency or "",
        "assigned_to": row.assigned_to or "",
        "resolution_reason": row.resolution_reason or "",
        "evidence": _json_load(row.evidence_json, []),
        "previous_status": row.previous_status or "",
        "source_refs": _json_load(row.source_refs_json, []),
        "created_at": _local_iso(row.created_at),
        "updated_at": _local_iso(row.updated_at),
        "resolved_at": _local_iso(row.resolved_at),
    }


def _decode_audit(row: ReconAuditEvent) -> dict:
    return {
        "id": row.id,
        "run_id": row.run_id,
        "match_id": row.match_id,
        "exception_id": row.exception_id,
        "actor": row.actor,
        "action": row.action,
        "previous_status": row.previous_status or "",
        "new_status": row.new_status or "",
        "reason": row.reason or "",
        "record_refs": _json_load(row.record_refs_json, []),
        "evidence_refs": _json_load(row.evidence_refs_json, []),
        "created_at": _local_iso(row.created_at),
    }


def _audit(
    session,
    run_id: int,
    action: str,
    *,
    actor: str,
    match_id: int | None = None,
    exception_id: int | None = None,
    previous_status: str | None = None,
    new_status: str | None = None,
    reason: str | None = None,
    record_refs: Sequence[Any] | None = None,
    evidence_refs: Sequence[Any] | None = None,
) -> ReconAuditEvent:
    event = ReconAuditEvent(
        run_id=run_id,
        match_id=match_id,
        exception_id=exception_id,
        actor=_actor(actor),
        action=action,
        previous_status=previous_status,
        new_status=new_status,
        reason=reason,
        record_refs_json=_json_dump(list(record_refs or [])),
        evidence_refs_json=_json_dump(list(evidence_refs or [])),
        created_at=_now(),
    )
    session.add(event)
    return event


def _live_run():
    # Old builds could reuse IDs after deletion. A historical record created
    # before either present-day owner cannot be attributed to those owners.
    return (
        select(Period.id)
        .join(Client, Client.id == Period.client_id)
        .where(
            Period.id == ReconRun.period_id,
            Client.id == ReconRun.client_id,
            Period.created_at <= ReconRun.created_at,
            Client.created_at <= ReconRun.created_at,
        )
        .correlate(ReconRun)
        .exists()
    )


def _live_ruleset():
    return or_(
        ReconRuleSet.client_id.is_(None),
        select(Client.id)
        .where(
            Client.id == ReconRuleSet.client_id,
            Client.created_at <= ReconRuleSet.created_at,
        )
        .correlate(ReconRuleSet)
        .exists(),
    )


def _get_live_run(session, run_id: int):
    return session.query(ReconRun).filter(ReconRun.id == run_id, _live_run()).one_or_none()


def _get_live_ruleset(session, ruleset_id: int):
    return (
        session.query(ReconRuleSet)
        .filter(ReconRuleSet.id == ruleset_id, _live_ruleset())
        .one_or_none()
    )


def _get_live_detail(session, model, record_id: int):
    return (
        session.query(model)
        .join(ReconRun, ReconRun.id == model.run_id)
        .filter(model.id == record_id, _live_run())
        .one_or_none()
    )


def delete_workspace_reconciliation(
    session, *, client_id: int | None = None, period_id: int | None = None
) -> None:
    """Delete only reconciliation data owned by the explicitly deleted workspace.

    Pre-existing orphaned rows are left in the database for recovery, but are
    not returned as active history or used as rules for a different customer.
    """
    if (client_id is None) == (period_id is None):
        raise ValueError("Choose exactly one client or period.")
    scope = ReconRun.client_id == client_id if client_id is not None else ReconRun.period_id == period_id
    runs = session.query(ReconRun).filter(scope, _live_run())
    if runs.filter(ReconRun.status.in_(("queued", "running"))).first() is not None:
        raise ValueError("A reconciliation is still running. Wait for it to finish.")
    run_ids = select(ReconRun.id).where(scope, _live_run())
    for model in (ReconAuditEvent, ReconRecordLink, ReconException, ReconMatch):
        session.query(model).filter(model.run_id.in_(run_ids)).delete(synchronize_session=False)
    runs.delete(synchronize_session=False)
    if client_id is not None:
        session.query(ReconRuleSet).filter(
            ReconRuleSet.client_id == client_id, _live_ruleset()
        ).delete(synchronize_session=False)


# ---------------------------------------------------------------------------
# Rules
# ---------------------------------------------------------------------------

# The name used by defaults generated before defaults were workflow-specific.
# Kept so existing libraries still load and can be relabelled, never crashed on.
LEGACY_DEFAULT_RULE_SET_NAME = "Default reconciliation rules"


def default_rule_set_name(workflow_id: str | None) -> str:
    """Name a generated default so two workflows' defaults are distinguishable.

    A rule set belongs to one workflow.  Two auto-created defaults used to be
    called "Default reconciliation rules", which told a reader nothing about
    which reconciliation they applied to.
    """

    workflow = WORKFLOW_BY_ID.get(str(workflow_id or ""))
    label = str((workflow or {}).get("label") or "").strip()
    if label:
        return f"Default rules for {label}"
    return LEGACY_DEFAULT_RULE_SET_NAME


def _is_legacy_system_default(row: ReconRuleSet) -> bool:
    return (
        str(row.name or "") == LEGACY_DEFAULT_RULE_SET_NAME
        and str(row.created_by or "") == "system"
    )


def _latest_rule_set(session, workflow_id: str, client_id: int | None = None):
    query = session.query(ReconRuleSet).filter(_live_ruleset())
    if client_id is not None:
        exact = (
            query.filter(
                ReconRuleSet.workflow_id == workflow_id,
                ReconRuleSet.client_id == client_id,
                ReconRuleSet.is_default == 1,
            )
            .order_by(ReconRuleSet.version.desc(), ReconRuleSet.id.desc())
            .first()
        )
        if exact is not None:
            return exact
    return (
        query.filter(
            ReconRuleSet.workflow_id == workflow_id,
            ReconRuleSet.client_id.is_(None),
            ReconRuleSet.is_default == 1,
        )
        .order_by(ReconRuleSet.version.desc(), ReconRuleSet.id.desc())
        .first()
    )


def get_ruleset(ruleset_id: int) -> dict:
    session = get_session()
    try:
        row = _get_live_ruleset(session, int(ruleset_id))
        if row is None:
            raise ValueError("That reconciliation rule set was not found.")
        return _decode_ruleset(row)
    finally:
        session.close()


def _decode_ruleset(row: ReconRuleSet) -> dict:
    name = row.name
    if _is_legacy_system_default(row):
        # Presentation-only relabel: the row is untouched, but a CA sees which
        # workflow each old default belongs to.
        name = default_rule_set_name(row.workflow_id)
    raw_config = _json_load(row.config_json, {})
    if not isinstance(raw_config, Mapping):
        raw_config = {}
    config = sanitise_rules(raw_config)
    return {
        "id": row.id,
        "name": name,
        "workflow_id": row.workflow_id,
        "client_id": row.client_id,
        "version": row.version,
        "is_default": bool(row.is_default),
        "config": config,
        "config_json": dict(config),
        "notes": row.notes or "",
        "created_by": row.created_by or "",
        "created_at": _local_iso(row.created_at),
    }


def list_rule_sets(workflow_id: str | None = None) -> dict:
    session = get_session()
    try:
        query = session.query(ReconRuleSet).filter(_live_ruleset())
        if workflow_id:
            query = query.filter(ReconRuleSet.workflow_id == str(workflow_id))
        rows = query.order_by(
            ReconRuleSet.workflow_id.asc(),
            ReconRuleSet.name.asc(),
            ReconRuleSet.version.desc(),
        ).all()
        return {
            "rulesets": [_decode_ruleset(row) for row in rows],
            "defaults": normalise_rules(DEFAULT_RULES),
            "default_summary": rule_summary(DEFAULT_RULES),
            "workflows": [
                {
                    "id": workflow["id"],
                    "label": workflow["label"],
                    "group": workflow.get("group", ""),
                }
                for workflow in WORKFLOWS
            ],
        }
    finally:
        session.close()


def save_rule_set(payload: Mapping[str, Any], actor: str | None = None) -> dict:
    workflow_id = str(payload.get("workflow_id") or "*").strip() or "*"
    if workflow_id != "*" and workflow_id not in WORKFLOW_BY_ID:
        raise ValueError("Choose a valid reconciliation workflow.")
    name = str(payload.get("name") or "Reconciliation rules").strip()
    if not name:
        raise ValueError("Give the rule set a name.")
    raw_config = payload.get("config")
    if raw_config is None:
        raw_config = payload
    config = normalise_rules(raw_config)
    client_id = payload.get("client_id")
    try:
        client_id = int(client_id) if client_id not in (None, "") else None
    except (TypeError, ValueError):
        raise ValueError("Client was not found.")
    session = get_session()
    try:
        session.execute(text("BEGIN IMMEDIATE"))
        if client_id is not None and session.get(Client, client_id) is None:
            raise ValueError("Client was not found.")
        existing = (
            session.query(ReconRuleSet)
            .filter(
                _live_ruleset(),
                ReconRuleSet.name == name,
                ReconRuleSet.workflow_id == workflow_id,
                ReconRuleSet.client_id == client_id,
            )
            .order_by(ReconRuleSet.version.desc())
            .first()
        )
        version = (existing.version + 1) if existing else 1
        if payload.get("is_default", True):
            session.query(ReconRuleSet).filter(
                _live_ruleset(),
                ReconRuleSet.workflow_id == workflow_id,
                ReconRuleSet.client_id == client_id,
            ).update({ReconRuleSet.is_default: 0}, synchronize_session=False)
        row = ReconRuleSet(
            name=name,
            workflow_id=workflow_id,
            client_id=client_id,
            version=version,
            is_default=1 if payload.get("is_default", True) else 0,
            config_json=_json_dump(config, strict=True),
            notes=str(payload.get("notes") or "").strip() or None,
            created_by=_actor(actor),
            created_at=_now(),
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        return _decode_ruleset(row)
    finally:
        session.close()


def _resolve_rules(
    session,
    workflow_id: str,
    client_id: int,
    ruleset_id: int | None,
) -> tuple[ReconRuleSet | None, dict]:
    row = None
    if ruleset_id not in (None, ""):
        try:
            row = _get_live_ruleset(session, int(ruleset_id))
        except (TypeError, ValueError):
            row = None
        if row is None or row.client_id not in (None, client_id):
            raise ValueError("That reconciliation rule set is not available for this client.")
    if row is None:
        row = _latest_rule_set(session, workflow_id, client_id)
    if row is None:
        row = ReconRuleSet(
            name=default_rule_set_name(workflow_id),
            workflow_id=workflow_id,
            client_id=None,
            version=1,
            is_default=1,
            config_json=_json_dump(normalise_rules(DEFAULT_RULES), strict=True),
            notes="Created automatically from the built-in safe defaults.",
            created_by="system",
            created_at=_now(),
        )
        session.add(row)
        session.flush()
    elif _is_legacy_system_default(row):
        # Idempotent relabel of an auto-created default from an older library.
        # The config, version and history are untouched.
        row.name = default_rule_set_name(row.workflow_id)
        session.flush()
    config = sanitise_rules(_json_load(row.config_json, {}))
    return row, config


# ---------------------------------------------------------------------------
# Run creation and execution
# ---------------------------------------------------------------------------


def _period_context(period_id: int) -> tuple[Period, Client]:
    session = get_session()
    try:
        period = session.get(Period, int(period_id))
        if period is None:
            raise ValueError("Period was not found.")
        client = session.get(Client, period.client_id)
        if client is None:
            raise ValueError("Client was not found.")
        return period, client
    finally:
        session.close()


def _missing_message(workflow: Mapping, missing: Sequence[str]) -> str:
    if len(missing) == 2:
        return (
            f"{workflow['label']} needs both {workflow['left_label']} and "
            f"{workflow['right_label']} for this period. Nothing is calculated until both are present."
        )
    return (
        f"{workflow['label']} needs {missing[0]} for this period. "
        "Nothing is calculated until it is present."
    )


def prepare_run(
    period_id: int,
    workflow_id: str,
    *,
    ruleset_id: int | None = None,
    actor: str | None = None,
    parent_run_id: int | None = None,
) -> dict:
    workflow = workflow_definition(workflow_id)
    if workflow is None:
        raise ValueError("That reconciliation workflow is not available.")
    period, client = _period_context(period_id)
    datasets = datasets_for_period(period.id)
    left_rows = datasets.get(workflow["left_key"]) or []
    right_rows = datasets.get(workflow["right_key"]) or []
    missing = []
    if not left_rows:
        missing.append(workflow["left_label"])
    if not right_rows:
        missing.append(workflow["right_label"])
    if missing:
        return {
            "available": False,
            "workflow": workflow,
            "missing": missing,
            "message": _missing_message(workflow, missing),
            "datasets": {
                key: len(value or [])
                for key, value in datasets.items()
                if key != "all_books"
            },
        }
    meta = period_meta(period, client)
    session = get_session()
    try:
        session.execute(text("BEGIN IMMEDIATE"))
        current_period = session.get(Period, period.id)
        if (
            current_period is None
            or current_period.client_id != client.id
            or current_period.created_at != period.created_at
        ):
            raise ValueError("That period changed before reconciliation started.")
        if parent_run_id is not None:
            parent = _get_live_run(session, parent_run_id)
            if parent is None or parent.period_id != period.id:
                raise ValueError("That prior reconciliation is not available for this period.")
        ruleset, config = _resolve_rules(
            session, workflow["id"], client.id, ruleset_id
        )
        source_rows = [*left_rows, *right_rows]
        sources = dataset_sources(source_rows)
        source_ids = {
            "left": [source["file_id"] for source in dataset_sources(left_rows)],
            "right": [source["file_id"] for source in dataset_sources(right_rows)],
        }
        snapshot = {
            "engine_version": ENGINE_VERSION,
            "ruleset": {
                "id": ruleset.id if ruleset else None,
                "name": ruleset.name if ruleset else "Built-in defaults",
                "version": ruleset.version if ruleset else 1,
                "client_id": ruleset.client_id if ruleset else None,
                "workflow_id": ruleset.workflow_id if ruleset else workflow["id"],
            },
            "config": config,
            "summary": rule_summary(config),
        }
        run = ReconRun(
            run_uuid=uuid.uuid4().hex,
            client_id=client.id,
            period_id=period.id,
            workflow_id=workflow["id"],
            workflow_label=workflow["label"],
            client_name=client.name,
            period_label=period.label,
            financial_year=meta["financial_year"],
            status="queued",
            completion_status="in_progress",
            progress=0,
            source_dataset_ids_json=_json_dump(source_ids),
            source_files_json=_json_dump(sources),
            ruleset_id=ruleset.id if ruleset else None,
            ruleset_version=ruleset.version if ruleset else 1,
            rules_snapshot_json=_json_dump(snapshot, strict=True),
            counts_json="{}",
            totals_json="{}",
            checks_json="[]",
            actor=_actor(actor),
            parent_run_id=parent_run_id,
            created_at=_now(),
        )
        session.add(run)
        session.flush()
        _audit(
            session,
            run.id,
            "run_queued",
            actor=_actor(actor),
            new_status="queued",
            reason=f"{workflow['label']} started for {client.name} · {period.label}.",
            record_refs=[source["file_id"] for source in sources],
        )
        session.commit()
        payload = _decode_run(run)
        payload["available"] = True
        payload["datasets"] = dataset_payload(workflow, datasets)
        return payload
    finally:
        session.close()


def start_reconciliation(
    period_id: int,
    workflow_id: str,
    *,
    ruleset_id: int | None = None,
    actor: str | None = None,
    background: bool = True,
    parent_run_id: int | None = None,
) -> dict:
    prepared = prepare_run(
        period_id,
        workflow_id,
        ruleset_id=ruleset_id,
        actor=actor,
        parent_run_id=parent_run_id,
    )
    if not prepared.get("available"):
        return prepared
    run_id = int(prepared["id"])
    if background:
        thread = threading.Thread(
            target=_execute_run_thread,
            args=(run_id,),
            name=f"recon-run-{run_id}",
            daemon=True,
        )
        with _RUN_THREADS_LOCK:
            _RUN_THREADS.add(thread)
        thread.start()
        prepared["status"] = "queued"
        return prepared
    _execute_run(run_id)
    payload = get_run(run_id)
    payload["available"] = payload.get("status") != "failed"
    return payload


def cancel_run(run_id: int, actor: str | None = None) -> dict:
    session = get_session()
    try:
        run = _get_live_run(session, int(run_id))
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        if run.status not in {"queued", "running"}:
            return {"ok": False, "error": "Only a queued or running reconciliation can be cancelled."}
        with _CANCELLED_LOCK:
            _CANCELLED_RUNS.add(run.id)
        run.status = "cancelled"
        run.completion_status = "cancelled"
        run.error_message = "Cancelled by the user."
        run.completed_at = _now()
        run.progress = 100
        _audit(
            session,
            run.id,
            "run_cancelled",
            actor=_actor(actor),
            previous_status="running",
            new_status="cancelled",
            reason="Cancelled by the user before results were stored.",
        )
        session.commit()
        return {"ok": True, "run_id": run.id, "status": "cancelled"}
    finally:
        session.close()


def _check_cancelled(run_id: int) -> None:
    with _CANCELLED_LOCK:
        cancelled = run_id in _CANCELLED_RUNS
    if not cancelled:
        session = get_session()
        try:
            run = _get_live_run(session, run_id)
            cancelled = run is not None and run.status == "cancelled"
        finally:
            session.close()
    if cancelled:
        raise ReconciliationCancelled()


def _execute_run_thread(run_id: int) -> None:
    try:
        _execute_run(run_id)
    finally:
        with _RUN_THREADS_LOCK:
            _RUN_THREADS.discard(threading.current_thread())
        with _CANCELLED_LOCK:
            _CANCELLED_RUNS.discard(run_id)


def _set_progress(run_id: int, progress: int) -> None:
    session = get_session()
    try:
        run = _get_live_run(session, run_id)
        if run is not None:
            run.progress = max(0, min(100, int(progress)))
            session.commit()
    finally:
        session.close()


def _execute_run(run_id: int) -> None:
    with _EXECUTION_LOCK:
        session = get_session()
        run = None
        try:
            run = _get_live_run(session, run_id)
            if run is None:
                return
            with _CANCELLED_LOCK:
                cancelled_before_start = run_id in _CANCELLED_RUNS
            if run.status == "cancelled" or cancelled_before_start:
                return
            workflow = workflow_definition(run.workflow_id)
            if workflow is None:
                raise ValueError("The workflow for this run no longer exists.")
            run.status = "running"
            run.progress = 5
            run.started_at = _now()
            session.commit()
            _audit(
                session,
                run.id,
                "run_started",
                actor=run.actor or "local user",
                previous_status="queued",
                new_status="running",
            )
            session.commit()
        except BaseException as exc:
            session.rollback()
            session.close()
            _fail_run(run_id, str(exc) or "The reconciliation could not start.")
            return
        finally:
            # The actual worker uses its own transaction below.
            if session.is_active:
                session.close()

        try:
            period, client = _period_context(run.period_id)
            datasets = datasets_for_period(period.id)
            left_rows = datasets.get(workflow["left_key"]) or []
            right_rows = datasets.get(workflow["right_key"]) or []
            if not left_rows or not right_rows:
                raise ValueError(
                    _missing_message(
                        workflow,
                        [
                            workflow["left_label"] if not left_rows else "",
                            workflow["right_label"] if not right_rows else "",
                        ],
                    )
                )
            _check_cancelled(run.id)
            _set_progress(run.id, 25)
            snapshot = _json_load(run.rules_snapshot_json, {})
            config = sanitise_rules(snapshot.get("config") if isinstance(snapshot, Mapping) else {})
            result = match_dataset(
                left_rows,
                right_rows,
                config,
                mode=workflow["mode"],
            )
            _check_cancelled(run.id)
            _set_progress(run.id, 65)
            _check_cancelled(run.id)

            session = get_session()
            try:
                run = _get_live_run(session, run_id)
                if run is None:
                    return
                # A rerun always gets a new run row; this cleanup only matters
                # if an interrupted run is retried in place.
                session.query(ReconException).filter(
                    ReconException.run_id == run_id
                ).delete(synchronize_session=False)
                session.query(ReconRecordLink).filter(
                    ReconRecordLink.run_id == run_id
                ).delete(synchronize_session=False)
                session.query(ReconMatch).filter(
                    ReconMatch.run_id == run_id
                ).delete(synchronize_session=False)
                session.flush()
                _persist_engine_result(session, run, result, workflow)
                run.input_hash = _input_hash(left_rows, right_rows, config)
                run.counts_json = _json_dump(result.get("counts") or {})
                run.totals_json = _json_dump(result.get("totals") or {})
                run.checks_json = _json_dump(result.get("checks") or [])
                run.status = "completed"
                run.progress = 90
                run.completed_at = _now()
                session.flush()
                _refresh_run_summary(session, run)
                processed = int(
                    (result.get("totals") or {}).get("left_rows", 0)
                    or 0
                ) + int((result.get("totals") or {}).get("right_rows", 0) or 0)
                _audit(
                    session,
                    run.id,
                    "run_completed",
                    actor=run.actor or "local user",
                    previous_status="running",
                    new_status="completed",
                    reason=f"Processed {processed} records and stored the evidence snapshot.",
                )
                run.progress = 100
                session.commit()
                session.refresh(run)
                # Persist the direct object payload after refresh so callers
                # polling immediately see the final summary.
            finally:
                session.close()
        except ReconciliationCancelled:
            # The run row was already marked cancelled by cancel_run().  Do not
            # overwrite it with a failed status, and repair the status if the
            # worker had already moved it to running.
            with _CANCELLED_LOCK:
                _CANCELLED_RUNS.discard(run_id)
            cleanup = get_session()
            try:
                current = _get_live_run(cleanup, run_id)
                if current is not None and current.status in {"queued", "running"}:
                    current.status = "cancelled"
                    current.completion_status = "cancelled"
                    current.error_message = "Cancelled by the user."
                    current.completed_at = _now()
                    current.progress = 100
                    cleanup.commit()
            finally:
                cleanup.close()
        except BaseException as exc:
            _fail_run(run_id, str(exc) or "The reconciliation failed.")


def _input_hash(left_rows: Sequence[Mapping], right_rows: Sequence[Mapping], config: Mapping) -> str:
    digest = hashlib.sha256()
    for side, rows in (("left", left_rows), ("right", right_rows)):
        digest.update(side.encode())
        for row in rows:
            payload = {
                key: value
                for key, value in row.items()
                if not str(key).startswith("_ca_")
            }
            digest.update(_json_dump(payload).encode("utf-8"))
    digest.update(_json_dump(config).encode("utf-8"))
    return digest.hexdigest()


def _fail_run(run_id: int, message: str) -> None:
    session = get_session()
    try:
        run = _get_live_run(session, run_id)
        if run is None:
            return
        previous = run.status
        run.status = "failed"
        run.completion_status = "failed"
        run.error_message = message[:1000]
        run.completed_at = _now()
        run.progress = 100
        _audit(
            session,
            run.id,
            "run_failed",
            actor=run.actor or "local user",
            previous_status=previous,
            new_status="failed",
            reason=message[:1000],
        )
        session.commit()
    finally:
        session.close()


def _source_refs(records: Iterable[Mapping]) -> list[dict]:
    refs = []
    for record in records:
        refs.append(
            {
                "row_id": record.get("row_id"),
                "file_id": record.get("file_id"),
                "file_name": record.get("file_name") or record.get("source") or "",
                "page": record.get("source_page"),
                "bbox": record.get("source_bbox"),
                "reference": record.get("reference"),
                "party": record.get("party"),
                "amount": record.get("amount"),
            }
        )
    return refs


def _balance_side_records(value: Any, side: str) -> list[dict]:
    """Turn a balance aggregate into the match-record shape used by the UI."""

    if isinstance(value, list):
        return value
    if not isinstance(value, Mapping):
        return []
    rows = value.get("rows") or []
    first = rows[0] if isinstance(rows, list) and rows else {}
    closing = value.get("closing")
    if closing is None:
        closing = value.get("movement")
    if closing is None:
        closing = value.get("opening")
    account = value.get("account") or first.get("account") or ""
    return [
        {
            "row_id": first.get("row_id"),
            "file_id": first.get("file_id"),
            "file_name": first.get("file_name") or "",
            "kind": first.get("kind") or "",
            "reference": account,
            "normalized_reference": account,
            "party": first.get("party") or account,
            "gstin": "",
            "date": "",
            "amount": closing,
            "taxable": None,
            "tax": None,
            "currency": "",
            "direction": "",
            "description": f"{side.title()} balance for {account}" if account else f"{side.title()} balance",
            "document_type": "balance",
            "source": first.get("source") or "",
            "source_page": first.get("source_page"),
            "source_bbox": first.get("source_bbox"),
            "aggregate": _json_load(_json_dump(value), {}),
            "raw": value,
        }
    ]


def _balance_fields(row: Mapping) -> list[dict]:
    left = _balance_side_records(row.get("left"), "left")
    right = _balance_side_records(row.get("right"), "right")
    left_agg = left[0].get("aggregate") if left else None
    right_agg = right[0].get("aggregate") if right else None
    if not left_agg or not right_agg:
        return []
    fields = []
    for key, label in (
        ("opening", "Opening balance"),
        ("movement", "Period movement"),
        ("closing", "Closing balance"),
    ):
        left_value = left_agg.get(key)
        right_value = right_agg.get(key)
        matched = None
        if left_value is not None and right_value is not None:
            matched = abs(float(left_value) - float(right_value)) <= 1.0
        fields.append(
            {
                "field": label,
                "left": left_value,
                "right": right_value,
                "matched": matched,
                "note": "Compared from stored balance values",
            }
        )
    fields.append(
        {
            "field": "Account",
            "left": left_agg.get("account"),
            "right": right_agg.get("account"),
            "matched": left_agg.get("account") == right_agg.get("account"),
            "note": "Grouped by account code/name",
        }
    )
    return fields


def _persist_engine_result(session, run: ReconRun, result: Mapping, workflow: Mapping) -> None:
    rows = result.get("rows") or []
    ordinal = 0
    is_balance = workflow.get("mode") == "balance"
    for row in rows:
        raw_left = row.get("left") or []
        raw_right = row.get("right") or []
        if is_balance:
            left = _balance_side_records(raw_left, "left")
            right = _balance_side_records(raw_right, "right")
            status_value = str(row.get("status") or "")
            if status_value == "matched":
                classification = "exact"
                status = "matched"
                confidence = 100
                requires_review = 0
            elif status_value in {"left_only", "right_only"}:
                classification = "unmatched"
                status = "unmatched"
                confidence = 0
                requires_review = 1
            else:
                classification = "review"
                status = "proposed"
                confidence = 70
                requires_review = 1
        else:
            left = raw_left if isinstance(raw_left, list) else []
            right = raw_right if isinstance(raw_right, list) else []
            classification = str(row.get("classification") or "review")
            status = str(row.get("status") or "proposed")
            confidence = int(row.get("confidence") or 0)
            requires_review = 1 if row.get("requires_review") else 0
        left_amount = sum(float(record.get("amount") or 0) for record in left)
        right_amount = sum(float(record.get("amount") or 0) for record in right)
        differences = dict(row.get("differences") or {})
        currency = ""
        for record in [*left, *right]:
            if record.get("currency"):
                currency = str(record.get("currency"))
                break
        matched_fields = row.get("matched_fields") or (
            _balance_fields(row) if is_balance else []
        )
        match = ReconMatch(
            run_id=run.id,
            ordinal=ordinal,
            classification=classification,
            status=status,
            match_type=str(row.get("match_type") or ("balance" if is_balance else "none")),
            confidence=confidence,
            requires_review=requires_review,
            reason_code=str(row.get("reason_code") or ""),
            explanation=str(row.get("explanation") or ""),
            matched_fields_json=_json_dump(matched_fields),
            differences_json=_json_dump(differences),
            tolerances_json=_json_dump(row.get("tolerances") or []),
            exception_categories_json=_json_dump(row.get("exception_categories") or []),
            allocations_json=_json_dump(row.get("allocations") or []),
            candidates_json=_json_dump(row.get("candidates") or []),
            left_records_json=_json_dump(left),
            right_records_json=_json_dump(right),
            left_row_ids_json=_json_dump(row.get("left_ids") or []),
            right_row_ids_json=_json_dump(row.get("right_ids") or []),
            left_amount=left_amount,
            right_amount=right_amount,
            difference_amount=_as_float(differences.get("amount")),
            currency=currency or None,
            is_superseded=0,
            created_at=_now(),
            updated_at=_now(),
        )
        session.add(match)
        session.flush()
        for record in left:
            session.add(
                ReconRecordLink(
                    run_id=run.id,
                    match_id=match.id,
                    side="left",
                    row_id=record.get("row_id"),
                    record_json=_json_dump(record),
                    created_at=_now(),
                )
            )
        for record in right:
            session.add(
                ReconRecordLink(
                    run_id=run.id,
                    match_id=match.id,
                    side="right",
                    row_id=record.get("row_id"),
                    record_json=_json_dump(record),
                    created_at=_now(),
                )
            )
        categories = list(row.get("exception_categories") or [])
        if not categories and match.status == "proposed":
            categories = ["unmatched_transaction"]
        if match.status == "duplicate" and "duplicate_records" not in categories:
            categories = ["duplicate_records"]
        if match.status == "reversal_candidate" and "possible_reversal" not in categories:
            categories = ["possible_reversal"]
        if match.status == "unmatched" and not categories:
            categories = ["unmatched_transaction"]
        source_refs = _source_refs([*left, *right])
        for category in dict.fromkeys(categories):
            exception = _create_exception(
                session,
                run,
                match,
                category,
                amount=max(left_amount, right_amount),
                currency=currency or None,
                source_refs=source_refs,
                description=match.explanation,
            )
            session.add(exception)
        ordinal += 1
    session.commit()


def _exception_title(run: ReconRun, match: ReconMatch, category: str) -> str:
    label = EXCEPTION_LABELS.get(category, category.replace("_", " ").title())
    left = _json_load(match.left_records_json, [])
    right = _json_load(match.right_records_json, [])
    reference = ""
    party = ""
    for record in [*left, *right]:
        reference = reference or str(record.get("reference") or "")
        party = party or str(record.get("party") or "")
    bits = [label]
    if reference:
        bits.append(reference)
    elif party:
        bits.append(party)
    bits.append(f"run {run.run_uuid[:8]}")
    return " · ".join(bits)


def _exception_severity(category: str, amount: float | None) -> str:
    if category in {"duplicate_records", "possible_reversal", "currency_mismatch", "balance_variance"}:
        return "high"
    if amount is not None and abs(amount) >= 100000:
        return "high"
    if category in {"unmatched_transaction", "amount_mismatch", "multiple_possible_matches"}:
        return "medium"
    return "low"


def _create_exception(
    session,
    run: ReconRun,
    match: ReconMatch,
    category: str,
    *,
    amount: float | None,
    currency: str | None,
    source_refs: Sequence[Mapping],
    description: str = "",
    status: str = "open",
    resolution_reason: str | None = None,
) -> ReconException:
    exception = ReconException(
        run_id=run.id,
        match_id=match.id,
        category=category,
        status=status,
        severity=_exception_severity(category, amount),
        title=_exception_title(run, match, category),
        description=(description or "")[:2000],
        amount=amount,
        currency=currency,
        resolution_reason=resolution_reason,
        evidence_json="[]",
        source_refs_json=_json_dump(list(source_refs)),
        resolved_at=_now() if status in RESOLVED_EXCEPTION_STATUSES else None,
        created_at=_now(),
        updated_at=_now(),
    )
    session.add(exception)
    session.flush()
    return exception


def _match_exposure(match: ReconMatch) -> float:
    """Money exposed by one unresolved match row, counted once.

    Mirrors the engine's unresolved convention: the left/source value when
    present, otherwise the right/destination value.  Never adds both sides of
    one matched pair.
    """
    left = abs(_as_float(match.left_amount) or 0.0)
    right = abs(_as_float(match.right_amount) or 0.0)
    return left if left else right


def _unresolved_exposure(session, run_id: int) -> float:
    """Total value of unresolved exposures in a run, each exposure once.

    A single record can carry several open exception categories (for example
    unmatched_transaction + timing_difference); those describe one exposure
    and must not multiply the amount.  Rejecting or unmatching a paired match
    releases both sides into separate rows; they came from one original pair
    and are counted as one exposure (the left/source value when present).
    """
    open_exceptions = (
        session.query(ReconException)
        .filter(
            ReconException.run_id == run_id,
            ReconException.status.notin_(list(RESOLVED_EXCEPTION_STATUSES)),
        )
        .all()
    )
    if not open_exceptions:
        return 0.0
    matches = (
        session.query(ReconMatch)
        .filter(ReconMatch.run_id == run_id, ReconMatch.is_superseded == 0)
        .all()
    )
    by_id = {match.id: match for match in matches}
    open_match_ids = {
        exception.match_id
        for exception in open_exceptions
        if exception.match_id in by_id
    }
    grouped: dict[Any, list[ReconMatch]] = {}
    for match in matches:
        code = str(match.reason_code or "")
        if code == RELEASED_MATCH_REASON or code.startswith(f"{RELEASED_MATCH_REASON}:"):
            if ":" in code:
                key: Any = ("released", code.split(":", 1)[1])
            else:
                # Older persisted runs had no parent marker; released rows
                # from one original match shared its ordinal.
                key = ("released-legacy", int(match.ordinal or 0))
            # Keep the whole released pair together even after one side's
            # exception was resolved, so partial resolution cannot switch the
            # pair's exposure to the other side's (possibly larger) amount.
            grouped.setdefault(key, []).append(match)
        elif match.id in open_match_ids:
            grouped.setdefault(("match", match.id), []).append(match)
    total = 0.0
    for key, group in grouped.items():
        if not any(item.id in open_match_ids for item in group):
            continue
        if key[0] in {"released", "released-legacy"}:
            left = sum(abs(_as_float(item.left_amount) or 0.0) for item in group)
            right = sum(abs(_as_float(item.right_amount) or 0.0) for item in group)
            total += left if left else right
        else:
            total += _match_exposure(group[0])
    # An exception with no live match row (legacy/orphaned) still counts once
    # per logical match, not once per category row.
    orphans: dict[Any, set[int]] = {}
    for exception in open_exceptions:
        if exception.match_id in by_id:
            continue
        key = exception.match_id if exception.match_id is not None else ("exception", exception.id)
        orphans.setdefault(key, set()).add(exception.id)
    if orphans:
        by_exception = {exception.id: exception for exception in open_exceptions}
        for ids in orphans.values():
            total += max(
                (abs(_as_float(by_exception[identifier].amount) or 0.0) for identifier in ids),
                default=0.0,
            )
    return round(total, 2)


def _refresh_run_summary(session, run: ReconRun) -> dict:
    matches = (
        session.query(ReconMatch)
        .filter(ReconMatch.run_id == run.id, ReconMatch.is_superseded == 0)
        .all()
    )
    counts = {
        "exact": 0,
        "strong": 0,
        "probable": 0,
        "partial": 0,
        "review": 0,
        "unmatched": 0,
        "duplicate": 0,
        "reversal_candidate": 0,
        "manual": 0,
        "matched": 0,
        "proposed": 0,
        "total": len(matches),
    }
    matched_records = 0
    unmatched_records = 0
    proposed_records = 0
    duplicate_records = 0
    reversal_records = 0
    matched_amount = 0.0
    for match in matches:
        # Counts are a status histogram: one bucket per live row.  The
        # classification-specific keys stay present for compatibility but are
        # not incremented alongside the status bucket.
        record_count = len(_json_load(match.left_records_json, [])) + len(
            _json_load(match.right_records_json, [])
        )
        if match.status in MATCHED_STATUSES:
            counts["matched"] += 1
            matched_records += record_count
            matched_amount += float(match.left_amount or 0)
        elif match.status in PROPOSED_STATUSES:
            counts["proposed"] += 1
            proposed_records += record_count
        elif match.status in DUPLICATE_STATUSES:
            counts["duplicate"] += 1
            duplicate_records += record_count
        elif match.status in REVERSAL_STATUSES:
            counts["reversal_candidate"] += 1
            reversal_records += record_count
        elif match.status in UNMATCHED_STATUSES:
            counts["unmatched"] += 1
            unmatched_records += record_count
        else:
            counts["unmatched"] += 1
            unmatched_records += record_count
    total_records = sum(
        len(_json_load(match.left_records_json, [])) + len(_json_load(match.right_records_json, []))
        for match in matches
    )
    exceptions = (
        session.query(ReconException)
        .filter(ReconException.run_id == run.id)
        .all()
    )
    open_exceptions = [
        exception for exception in exceptions if exception.status not in RESOLVED_EXCEPTION_STATUSES
    ]
    unresolved_value = _unresolved_exposure(session, run.id)
    amount_discrepancies = sum(
        1
        for exception in exceptions
        if exception.category in {"amount_mismatch", "partial_settlement"}
    )
    base_totals = _json_load(run.totals_json, {})
    totals = {
        **base_totals,
        "left_rows": sum(
            len(_json_load(match.left_records_json, [])) for match in matches
        ),
        "right_rows": sum(
            len(_json_load(match.right_records_json, [])) for match in matches
        ),
        "records_processed": total_records,
        "matched_records": matched_records,
        "unmatched_records": unmatched_records,
        "proposed_records": proposed_records,
        "duplicate_records": duplicate_records,
        "reversal_records": reversal_records,
        "matched_amount": None if base_totals.get("mixed_currencies") else matched_amount,
        "unresolved_amount": None if base_totals.get("mixed_currencies") else unresolved_value,
        "open_exceptions": len(open_exceptions),
        "total_exceptions": len(exceptions),
        "amount_discrepancies": amount_discrepancies,
        "match_rate": round((matched_records / total_records * 100.0), 2) if total_records else 0.0,
    }
    run.counts_json = _json_dump(counts)
    run.totals_json = _json_dump(totals)
    if run.status in {"failed", "cancelled"}:
        completion = run.status
    elif open_exceptions:
        completion = "completed_with_exceptions"
    else:
        completion = "completed"
    run.completion_status = completion
    run.updated_at = _now()
    return {"counts": counts, "totals": totals, "completion_status": completion}


# ---------------------------------------------------------------------------
# Run and control-centre queries
# ---------------------------------------------------------------------------


def get_run(run_id: int) -> dict:
    session = get_session()
    try:
        run = _get_live_run(session, int(run_id))
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        payload = _decode_run(run)
        exception_counts = dict(
            session.query(ReconException.status, func.count(ReconException.id))
            .filter(ReconException.run_id == run.id)
            .group_by(ReconException.status)
            .all()
        )
        category_counts = dict(
            session.query(ReconException.category, func.count(ReconException.id))
            .filter(ReconException.run_id == run.id)
            .group_by(ReconException.category)
            .all()
        )
        payload["exception_counts"] = exception_counts
        payload["exception_category_counts"] = category_counts
        payload["audit_count"] = int(
            session.query(func.count(ReconAuditEvent.id))
            .filter(ReconAuditEvent.run_id == run.id)
            .scalar()
            or 0
        )
        return payload
    finally:
        session.close()


def _run_filter_query(session, filters: Mapping[str, Any] | None):
    filters = filters or {}
    query = session.query(ReconRun).filter(_live_run())
    client_id = _as_int(filters.get("client_id"))
    if client_id:
        query = query.filter(ReconRun.client_id == client_id)
    period_id = _as_int(filters.get("period_id"))
    if period_id:
        query = query.filter(ReconRun.period_id == period_id)
    fy = str(filters.get("financial_year") or "").strip()
    if fy:
        query = query.filter(ReconRun.financial_year == fy)
    workflow_id = str(filters.get("workflow_id") or "").strip()
    if workflow_id:
        query = query.filter(ReconRun.workflow_id == workflow_id)
    status = str(filters.get("run_status") or filters.get("status") or "").strip()
    if status:
        query = query.filter(ReconRun.status == status)
    source_file_id = _as_int(filters.get("source_file_id"))
    if source_file_id:
        # Match the exact JSON member, not a prefix of a larger id (1 vs 10).
        query = query.filter(
            or_(
                ReconRun.source_files_json.like(f'%"file_id":{source_file_id},%'),
                ReconRun.source_files_json.like(f'%"file_id":{source_file_id}}}%'),
            )
        )
    exception_status = str(filters.get("exception_status") or "").strip()
    if exception_status:
        subquery = select(ReconException.run_id).where(
            ReconException.status == exception_status
        )
        query = query.filter(ReconRun.id.in_(subquery))
    search = str(filters.get("search") or "").strip()
    if search:
        needle = f"%{search}%"
        query = query.filter(
            or_(
                ReconRun.client_name.ilike(needle),
                ReconRun.period_label.ilike(needle),
                ReconRun.workflow_label.ilike(needle),
                ReconRun.run_uuid.ilike(needle),
            )
        )
    return query


def _as_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def list_runs(
    filters: Mapping[str, Any] | None = None,
    *,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    page = max(1, int(page or 1))
    page_size = min(200, max(1, int(page_size or 50)))
    session = get_session()
    try:
        query = _run_filter_query(session, filters)
        total = int(query.count())
        rows = (
            query.order_by(ReconRun.created_at.desc(), ReconRun.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return {
            "runs": [_decode_run(row) for row in rows],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
        }
    finally:
        session.close()


def _exception_counts_for_runs(session, run_ids: Sequence[int]) -> dict[int, dict]:
    if not run_ids:
        return {}
    result: dict[int, dict] = {}
    counts = (
        session.query(
            ReconException.run_id,
            ReconException.status,
            func.count(ReconException.id),
        )
        .filter(ReconException.run_id.in_(list(run_ids)))
        .group_by(ReconException.run_id, ReconException.status)
        .all()
    )
    for run_id, status, count in counts:
        bucket = result.setdefault(int(run_id), {})
        bucket[status] = int(count)
    return result


def control_centre(filters: Mapping[str, Any] | None = None) -> dict:
    filters = filters or {}
    session = get_session()
    try:
        query = _run_filter_query(session, filters)
        all_runs = query.order_by(ReconRun.created_at.desc(), ReconRun.id.desc()).all()
        run_ids = [run.id for run in all_runs]
        exception_counts = _exception_counts_for_runs(session, run_ids)
        latest_by_scope: dict[tuple[int, str], ReconRun] = {}
        for run in all_runs:
            if run.status != "completed":
                continue
            key = (run.period_id, run.workflow_id)
            if key not in latest_by_scope:
                latest_by_scope[key] = run
        scope_runs = list(latest_by_scope.values())
        scope_run_ids = [run.id for run in scope_runs]
        open_exceptions_query = session.query(ReconException).filter(
            ReconException.run_id.in_(scope_run_ids or [-1]),
            ReconException.status.notin_(list(RESOLVED_EXCEPTION_STATUSES)),
        )
        open_exceptions = (
            open_exceptions_query.order_by(
                ReconException.amount.desc(), ReconException.id.desc()
            )
            .limit(25)
            .all()
        )
        open_count = int(open_exceptions_query.count())
        unresolved_value = 0.0
        unresolved_mixed = False
        for scope_run in scope_runs:
            scope_totals = _json_load(scope_run.totals_json, {})
            if scope_totals.get("mixed_currencies"):
                unresolved_mixed = True
                continue
            unresolved_value += _unresolved_exposure(session, scope_run.id)
        unresolved_value = round(unresolved_value, 2)
        category_rows = (
            session.query(ReconException.category, func.count(ReconException.id))
            .filter(
                ReconException.run_id.in_(scope_run_ids or [-1]),
                ReconException.status.notin_(list(RESOLVED_EXCEPTION_STATUSES)),
            )
            .group_by(ReconException.category)
            .order_by(func.count(ReconException.id).desc())
            .all()
        )
        completion_counts = {
            status: int(
                session.query(func.count(ReconRun.id))
                .filter(ReconRun.id.in_(run_ids or [-1]), ReconRun.completion_status == status)
                .scalar()
                or 0
            )
            for status in (
                "in_progress",
                "completed",
                "completed_with_exceptions",
                "failed",
                "cancelled",
            )
        }
        recent_runs = [_decode_run(run) for run in all_runs[:12]]
        for payload in recent_runs:
            payload["exception_counts"] = exception_counts.get(payload["id"], {})
        total_runs = len(all_runs)
        records_processed = 0
        matched_records = 0
        unmatched_records = 0
        requiring = 0
        duplicates = 0
        amount_discrepancies = 0
        debit_total = 0.0
        credit_total = 0.0
        currencies: set[str] = set()
        undirected_total = 0.0
        records_amount_total = 0.0
        for run in scope_runs:
            totals = _json_load(run.totals_json, {})
            buckets = totals.get("by_currency") or {}
            if buckets:
                currencies.update(buckets)
            elif (totals.get("left_rows") or 0) or (totals.get("right_rows") or 0):
                currencies.add("unknown")
            records_processed += int(
                (totals.get("left_rows") or 0) + (totals.get("right_rows") or 0)
            )
            matched_records += int(totals.get("matched_records") or 0)
            unmatched_records += int(totals.get("unmatched_records") or 0)
            run_exception_counts = exception_counts.get(run.id, {})
            requiring += sum(
                int(count)
                for status, count in run_exception_counts.items()
                if status not in RESOLVED_EXCEPTION_STATUSES
            )
            duplicates += int(totals.get("duplicate_records") or 0)
            amount_discrepancies += int(totals.get("amount_discrepancies") or 0)
            debit_total += float(totals.get("debit_total") or 0)
            credit_total += float(totals.get("credit_total") or 0)
            # Older persisted runs predate the undirected bucket; treat what is
            # left over after debit and credit as undirected so the aggregate
            # still adds up to the money actually present in the run.
            run_undirected = totals.get("undirected_total")
            if run_undirected is None:
                run_undirected = max(
                    0.0,
                    float(totals.get("left_amount") or 0)
                    + float(totals.get("right_amount") or 0)
                    - float(totals.get("debit_total") or 0)
                    - float(totals.get("credit_total") or 0),
                )
            undirected_total += float(run_undirected)
            records_amount_total += float(
                totals.get("records_amount_total")
                or (
                    float(totals.get("left_amount") or 0)
                    + float(totals.get("right_amount") or 0)
                )
            )
        match_rate = (
            round(matched_records / records_processed * 100.0, 2)
            if records_processed
            else 0.0
        )
        exceptions_payload = []
        run_map = {run.id: run for run in all_runs}
        for exception in open_exceptions:
            payload = _decode_exception(exception)
            run = run_map.get(exception.run_id)
            if run is not None:
                payload["run_uuid"] = run.run_uuid
                payload["workflow_label"] = run.workflow_label
                payload["client_name"] = run.client_name
                payload["period_label"] = run.period_label
            exceptions_payload.append(payload)
        return {
            "generated_at": iso_local(),
            "metrics": {
                "total_runs": total_runs,
                "records_processed": records_processed,
                "matched_records": matched_records,
                "unmatched_records": unmatched_records,
                "requires_investigation": requiring,
                "duplicate_records": duplicates,
                "amount_discrepancies": amount_discrepancies,
                "match_rate": match_rate,
                "mixed_currencies": len(currencies) > 1,
                "total_currency": next(iter(currencies), None) if len(currencies) == 1 else None,
                "debit_total": None if len(currencies) > 1 else debit_total,
                "credit_total": None if len(currencies) > 1 else credit_total,
                "undirected_total": None if len(currencies) > 1 else undirected_total,
                "records_amount_total": None if len(currencies) > 1 else records_amount_total,
                "unresolved_exception_value": None if len(currencies) > 1 or unresolved_mixed else unresolved_value,
                "open_exceptions": open_count,
                "completion_counts": completion_counts,
            },
            "recent_runs": recent_runs,
            "outstanding_exceptions": exceptions_payload,
            "exception_categories": [
                {
                    "category": category,
                    "label": EXCEPTION_LABELS.get(
                        category, category.replace("_", " ").title()
                    ),
                    "count": int(count),
                }
                for category, count in category_rows
            ],
            "filters": recon_filter_options(session),
        }
    finally:
        session.close()


def recon_filter_options(session=None) -> dict:
    owned = session is None
    session = session or get_session()
    try:
        clients = session.query(Client).order_by(Client.name.asc()).all()
        periods = (
            session.query(Period, Client)
            .join(Client, Period.client_id == Client.id)
            .order_by(Period.created_at.desc(), Period.id.desc())
            .all()
        )
        years = sorted(
            {
                financial_year(period.label)
                for period, _client in periods
            },
            reverse=True,
        )
        source_files = (
            session.query(StoredFile.id, StoredFile.original_name, StoredFile.period_id)
            .order_by(StoredFile.original_name.asc())
            .all()
        )
        # How many documents each month holds, so a period with nothing in it is
        # labelled instead of offered as if it could be reconciled.
        file_counts = dict(
            session.query(StoredFile.period_id, func.count(StoredFile.id))
            .group_by(StoredFile.period_id)
            .all()
        )
        categories = sorted(
            {
                row[0]
                for row in session.query(ReconException.category).distinct().all()
                if row[0]
            }
        )
        statuses = sorted(
            {
                row[0]
                for row in session.query(ReconException.status).distinct().all()
                if row[0]
            }
        )
        return {
            "clients": [
                {"id": client.id, "name": client.name, "gstin": client.gstin or ""}
                for client in clients
            ],
            "periods": [
                {
                    "id": period.id,
                    "label": period.label,
                    "client_id": client.id,
                    "client_name": client.name,
                    "financial_year": financial_year(period.label),
                    "file_count": int(file_counts.get(period.id, 0) or 0),
                }
                for period, client in periods
            ],
            "financial_years": years,
            "workflows": [
                {
                    "id": workflow["id"],
                    "label": workflow["label"],
                    "group": workflow.get("group", ""),
                }
                for workflow in WORKFLOWS
            ],
            "source_files": [
                {
                    "id": file_id,
                    "name": name,
                    "period_id": period_id,
                }
                for file_id, name, period_id in source_files
            ],
            "run_statuses": list(RUN_STATUSES),
            "exception_statuses": list(
                dict.fromkeys([*EXCEPTION_STATUSES, *statuses])
            ),
            "exception_categories": [
                {
                    "id": category,
                    "label": EXCEPTION_LABELS.get(
                        category, category.replace("_", " ").title()
                    ),
                }
                for category in categories
            ],
        }
    finally:
        if owned:
            session.close()


# ---------------------------------------------------------------------------
# Workbench and detail
# ---------------------------------------------------------------------------


def _match_row_payload(row: ReconMatch, exceptions: Sequence[ReconException] | None = None) -> dict:
    payload = _decode(row)
    payload["exceptions"] = [_decode_exception(item) for item in exceptions or []]
    return payload


def get_run_rows(run_id: int, filters: Mapping[str, Any] | None = None) -> dict:
    filters = filters or {}
    page = max(1, int(filters.get("page") or 1))
    page_size = min(500, max(10, int(filters.get("page_size") or 100)))
    session = get_session()
    try:
        run = _get_live_run(session, int(run_id))
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        query = session.query(ReconMatch).filter(
            ReconMatch.run_id == run.id, ReconMatch.is_superseded == 0
        )
        status = str(filters.get("status") or "all")
        if status == "matched":
            query = query.filter(ReconMatch.status.in_(list(MATCHED_STATUSES)))
        elif status == "review":
            query = query.filter(ReconMatch.status.in_(["proposed", "reversal_candidate"]))
        elif status == "unmatched":
            query = query.filter(ReconMatch.status.in_(["unmatched", "rejected"]))
        elif status == "duplicate":
            query = query.filter(ReconMatch.status == "duplicate")
        elif status == "reversal":
            query = query.filter(ReconMatch.status == "reversal_candidate")
        elif status == "proposed":
            query = query.filter(ReconMatch.status == "proposed")
        classification = str(filters.get("classification") or "").strip()
        if classification:
            query = query.filter(ReconMatch.classification == classification)
        category = str(filters.get("category") or "").strip()
        if category:
            query = query.filter(
                ReconMatch.exception_categories_json.like(f'%"{category}"%')
            )
        exception_status = str(filters.get("exception_status") or "").strip()
        if exception_status:
            subquery = select(ReconException.match_id).where(
                ReconException.run_id == run.id,
                ReconException.status == exception_status,
            )
            query = query.filter(ReconMatch.id.in_(subquery))
        search = str(filters.get("search") or "").strip()
        if search:
            needle = f"%{search}%"
            query = query.filter(
                or_(
                    ReconMatch.left_records_json.ilike(needle),
                    ReconMatch.right_records_json.ilike(needle),
                    ReconMatch.explanation.ilike(needle),
                    ReconMatch.reason_code.ilike(needle),
                )
            )
        total = int(query.count())
        rows = (
            query.order_by(ReconMatch.ordinal.asc(), ReconMatch.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        ids = [row.id for row in rows]
        exceptions_by_match: dict[int, list[ReconException]] = {}
        if ids:
            exceptions = (
                session.query(ReconException)
                .filter(ReconException.match_id.in_(ids))
                .order_by(ReconException.id.asc())
                .all()
            )
            for exception in exceptions:
                exceptions_by_match.setdefault(exception.match_id, []).append(exception)
        return {
            "run": _decode_run(run),
            "rows": [
                _match_row_payload(row, exceptions_by_match.get(row.id, []))
                for row in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
            "filter": {
                key: filters.get(key)
                for key in (
                    "status",
                    "classification",
                    "category",
                    "exception_status",
                    "search",
                )
                if filters.get(key)
            },
        }
    finally:
        session.close()


def get_match_detail(match_id: int) -> dict:
    session = get_session()
    try:
        match = _get_live_detail(session, ReconMatch, int(match_id))
        if match is None:
            raise ValueError("That reconciliation row was not found.")
        run = _get_live_run(session, match.run_id)
        exceptions = (
            session.query(ReconException)
            .filter(ReconException.match_id == match.id)
            .order_by(ReconException.id.asc())
            .all()
        )
        exception_ids = [exception.id for exception in exceptions]
        audit_query = session.query(ReconAuditEvent).filter(
            or_(
                ReconAuditEvent.match_id == match.id,
                ReconAuditEvent.exception_id.in_(exception_ids or [-1]),
            )
        )
        audit_rows = audit_query.order_by(
            ReconAuditEvent.created_at.desc(), ReconAuditEvent.id.desc()
        ).all()
        record_ids = [
            *_json_load(match.left_row_ids_json, []),
            *_json_load(match.right_row_ids_json, []),
        ]
        previous_attempts = []
        if record_ids:
            links = (
                session.query(ReconRecordLink)
                .filter(
                    ReconRecordLink.run_id == match.run_id,
                    ReconRecordLink.row_id.in_(record_ids),
                )
                .all()
            )
            seen: set[int] = set()
            for link in links:
                if link.match_id == match.id or link.match_id in seen:
                    continue
                seen.add(link.match_id)
                other = _get_live_detail(session, ReconMatch, link.match_id)
                if other is None:
                    continue
                previous_attempts.append(
                    {
                        "id": other.id,
                        "status": other.status,
                        "classification": other.classification,
                        "confidence": other.confidence,
                        "reason_code": other.reason_code,
                        "explanation": other.explanation,
                        "decided_by": other.decided_by or "",
                        "decided_at": _local_iso(other.decided_at),
                        "decision_reason": other.decision_reason or "",
                        "is_superseded": bool(other.is_superseded),
                    }
                )
        return {
            "match": _match_row_payload(match, exceptions),
            "run": _decode_run(run) if run else {},
            "exceptions": [_decode_exception(exception) for exception in exceptions],
            "audit": [_decode_audit(event) for event in audit_rows],
            "previous_attempts": previous_attempts,
            "rules": _sanitise_rule_snapshot(
                _json_load(run.rules_snapshot_json, {})
            ) if run else {},
        }
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Manual decisions
# ---------------------------------------------------------------------------


def _load_run_matches(session, run_id: int, include_superseded: bool = False):
    query = session.query(ReconMatch).filter(ReconMatch.run_id == run_id)
    if not include_superseded:
        query = query.filter(ReconMatch.is_superseded == 0)
    return query


def _resolve_linked_exceptions(
    session,
    run_id: int,
    match_ids: Sequence[int],
    *,
    actor: str,
    reason: str,
    status: str = "resolved",
    action: str = "match_decision",
) -> None:
    if not match_ids:
        return
    exceptions = (
        session.query(ReconException)
        .filter(ReconException.run_id == run_id, ReconException.match_id.in_(list(match_ids)))
        .all()
    )
    for exception in exceptions:
        previous = exception.status
        exception.previous_status = previous
        exception.status = status
        exception.resolution_reason = reason
        exception.updated_at = _now()
        exception.resolved_at = _now() if status in RESOLVED_EXCEPTION_STATUSES else None
        _audit(
            session,
            run_id,
            action,
            actor=actor,
            match_id=exception.match_id,
            exception_id=exception.id,
            previous_status=previous,
            new_status=status,
            reason=reason,
        )


def accept_match(match_id: int, reason: str, actor: str | None = None) -> dict:
    reason = _require_reason(reason, "accept a match")
    session = get_session()
    try:
        match = _get_live_detail(session, ReconMatch, int(match_id))
        if match is None:
            raise ValueError("That reconciliation row was not found.")
        if match.is_superseded:
            raise ValueError("This row was superseded by a later decision.")
        if not match.left_records_json or not match.right_records_json:
            raise ValueError("Both sides need a record before a match can be accepted.")
        if _json_load(match.left_records_json, []) == [] or _json_load(match.right_records_json, []) == []:
            raise ValueError("Both sides need a record before a match can be accepted.")
        if match.status in {"duplicate"}:
            raise ValueError("Duplicate rows must be resolved by choosing the genuine record, not by accepting the duplicate.")
        if match.classification == "reversal_candidate":
            raise ValueError(
                "A reversal candidate needs evidence and an exception decision; it cannot be accepted as a normal match."
            )
        previous = match.status
        match.status = "accepted"
        match.requires_review = 0
        match.decided_by = _actor(actor)
        match.decided_at = _now()
        match.decision_reason = reason
        match.updated_at = _now()
        _resolve_linked_exceptions(
            session,
            match.run_id,
            [match.id],
            actor=_actor(actor),
            reason=reason,
            action="match_accepted",
        )
        _audit(
            session,
            match.run_id,
            "match_accepted",
            actor=_actor(actor),
            match_id=match.id,
            previous_status=previous,
            new_status="accepted",
            reason=reason,
            record_refs=[
                *_json_load(match.left_row_ids_json, []),
                *_json_load(match.right_row_ids_json, []),
            ],
        )
        run = _get_live_run(session, match.run_id)
        if run is not None:
            _refresh_run_summary(session, run)
        session.commit()
        session.refresh(match)
        return _decode(match)
    finally:
        session.close()


def _release_match(
    session,
    match: ReconMatch,
    *,
    actor: str,
    reason: str,
    action: str,
    new_status: str = "rejected",
) -> None:
    run = _get_live_run(session, match.run_id)
    if run is None:
        raise ValueError("That reconciliation run was not found.")
    left = _json_load(match.left_records_json, [])
    right = _json_load(match.right_records_json, [])
    previous = match.status
    match.is_superseded = 1
    match.status = new_status
    match.requires_review = 1
    match.decided_by = _actor(actor)
    match.decided_at = _now()
    match.decision_reason = reason
    match.updated_at = _now()
    _resolve_linked_exceptions(
        session,
        match.run_id,
        [match.id],
        actor=_actor(actor),
        reason=reason,
        action=action,
        status="resolved",
    )
    released_ids = []
    for side, records in (("left", left), ("right", right)):
        for record in records:
            row_id = record.get("row_id")
            released_ids.append(row_id)
            released = ReconMatch(
                run_id=run.id,
                ordinal=int(match.ordinal or 0),
                classification="unmatched",
                status="unmatched",
                match_type="none",
                confidence=0,
                requires_review=1,
                reason_code=f"{RELEASED_MATCH_REASON}:{match.id}",
                explanation=f"Released after {action.replace('_', ' ')}: {reason}",
                matched_fields_json="[]",
                differences_json=_json_dump(
                    {"amount": record.get("amount"), "date_days": None}
                ),
                tolerances_json="[]",
                exception_categories_json=_json_dump(["unmatched_transaction"]),
                left_records_json=_json_dump([record] if side == "left" else []),
                right_records_json=_json_dump([record] if side == "right" else []),
                left_row_ids_json=_json_dump([row_id] if side == "left" and row_id else []),
                right_row_ids_json=_json_dump([row_id] if side == "right" and row_id else []),
                left_amount=float(record.get("amount") or 0) if side == "left" else None,
                right_amount=float(record.get("amount") or 0) if side == "right" else None,
                currency=record.get("currency") or None,
                created_at=_now(),
                updated_at=_now(),
            )
            session.add(released)
            session.flush()
            if row_id:
                session.add(
                    ReconRecordLink(
                        run_id=run.id,
                        match_id=released.id,
                        side=side,
                        row_id=row_id,
                        record_json=_json_dump(record),
                        created_at=_now(),
                    )
                )
            _create_exception(
                session,
                run,
                released,
                "unmatched_transaction",
                amount=record.get("amount"),
                currency=record.get("currency"),
                source_refs=_source_refs([record]),
                description=f"Released after {action.replace('_', ' ')}: {reason}",
            )
    _audit(
        session,
        match.run_id,
        action,
        actor=_actor(actor),
        match_id=match.id,
        previous_status=previous,
        new_status=new_status,
        reason=reason,
        record_refs=[item for item in released_ids if item is not None],
    )
    _refresh_run_summary(session, run)


def reject_match(match_id: int, reason: str, actor: str | None = None) -> dict:
    reason = _require_reason(reason, "reject a match")
    session = get_session()
    try:
        match = _get_live_detail(session, ReconMatch, int(match_id))
        if match is None:
            raise ValueError("That reconciliation row was not found.")
        if match.is_superseded:
            raise ValueError("This row was already superseded.")
        if match.status in {"unmatched", "duplicate"}:
            raise ValueError("Use the exception workflow to resolve this row.")
        _release_match(session, match, actor=_actor(actor), reason=reason, action="match_rejected")
        session.commit()
        return {"ok": True, "match_id": match.id, "status": "rejected"}
    finally:
        session.close()


def unmatch(match_id: int, reason: str, actor: str | None = None) -> dict:
    reason = _require_reason(reason, "unmatch records")
    session = get_session()
    try:
        match = _get_live_detail(session, ReconMatch, int(match_id))
        if match is None:
            raise ValueError("That reconciliation row was not found.")
        if match.is_superseded:
            raise ValueError("This row was already superseded.")
        _release_match(session, match, actor=_actor(actor), reason=reason, action="match_unmatched")
        session.commit()
        return {"ok": True, "match_id": match.id, "status": "unmatched"}
    finally:
        session.close()


def manual_match(payload: Mapping[str, Any], actor: str | None = None) -> dict:
    run_id = _as_int(payload.get("run_id"))
    if not run_id:
        raise ValueError("Choose a reconciliation run.")
    reason = _require_reason(payload.get("reason"), "match records manually")
    left_ids = _int_list(payload.get("left_ids") or payload.get("left_row_ids"))
    right_ids = _int_list(payload.get("right_ids") or payload.get("right_row_ids"))
    if not left_ids or not right_ids:
        raise ValueError("Choose at least one record on each side.")
    if len(set(left_ids) & set(right_ids)) > 0:
        raise ValueError("A record cannot appear on both sides.")
    allocations = payload.get("allocations") or []
    session = get_session()
    try:
        run = _get_live_run(session, run_id)
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        links = (
            session.query(ReconRecordLink)
            .join(ReconMatch, ReconRecordLink.match_id == ReconMatch.id)
            .filter(
                ReconRecordLink.run_id == run.id,
                ReconRecordLink.row_id.in_([*left_ids, *right_ids]),
                ReconMatch.is_superseded == 0,
            )
            .all()
        )
        by_row = {link.row_id: link for link in links}
        missing = [row_id for row_id in [*left_ids, *right_ids] if row_id not in by_row]
        if missing:
            raise ValueError(
                "Some selected records no longer exist in this run. Refresh the workbench."
            )
        old_match_ids: set[int] = set()
        for row_id in left_ids:
            link = by_row[row_id]
            if link.side != "left":
                raise ValueError("A selected record is on the wrong side of the comparison.")
            old = _get_live_detail(session, ReconMatch, link.match_id)
            if old is not None and old.status in MATCHED_STATUSES:
                raise ValueError(
                    "One of the selected records is already accepted or matched. Unmatch it first."
                )
            old_match_ids.add(link.match_id)
        for row_id in right_ids:
            link = by_row[row_id]
            if link.side != "right":
                raise ValueError("A selected record is on the wrong side of the comparison.")
            old = _get_live_detail(session, ReconMatch, link.match_id)
            if old is not None and old.status in MATCHED_STATUSES:
                raise ValueError(
                    "One of the selected records is already accepted or matched. Unmatch it first."
                )
            old_match_ids.add(link.match_id)
        selected_ids = set(left_ids) | set(right_ids)
        for old_id in old_match_ids:
            old = _get_live_detail(session, ReconMatch, old_id)
            if old is None:
                continue
            old_ids = {
                *_json_load(old.left_row_ids_json, []),
                *_json_load(old.right_row_ids_json, []),
            }
            if not old_ids.issubset(selected_ids):
                raise ValueError(
                    "This record belongs to a split/aggregation row. Select the complete row or unmatch it before building a new manual match."
                )
        left_records = [_json_load(by_row[row_id].record_json, {}) for row_id in left_ids]
        right_records = [_json_load(by_row[row_id].record_json, {}) for row_id in right_ids]
        left_total = sum(float(record.get("amount") or 0) for record in left_records)
        right_total = sum(float(record.get("amount") or 0) for record in right_records)
        if (len(left_ids) > 1 or len(right_ids) > 1) and not allocations:
            raise ValueError(
                "Provide an allocation for a split or aggregation match so no record is double-counted."
            )
        if allocations:
            _validate_allocations(
                allocations, left_ids, right_ids, left_total, right_total
            )
        config = sanitise_rules(
            _json_load(run.rules_snapshot_json, {}).get("config") or {}
        )
        comparison = compare_pair(left_records, right_records, config)
        differences = comparison.get("differences") or {}
        if allocations:
            allocated_total = sum(float(item.get("amount") or 0) for item in allocations)
            differences["amount"] = round(abs(left_total - right_total), 2)
            differences["allocated_total"] = round(allocated_total, 2)
        previous_status = "proposed" if old_match_ids else "unmatched"
        for old_id in old_match_ids:
            old = _get_live_detail(session, ReconMatch, old_id)
            if old is None:
                continue
            old.is_superseded = 1
            old.status = "superseded"
            old.updated_at = _now()
        _resolve_linked_exceptions(
            session,
            run.id,
            list(old_match_ids),
            actor=_actor(actor),
            reason=f"Superseded by manual match: {reason}",
            action="manual_match_superseded",
            status="resolved",
        )
        reason_sentence = (
            reason if reason.endswith((".", "!", "?")) else f"{reason}."
        )
        match = ReconMatch(
            run_id=run.id,
            ordinal=0,
            classification="manual",
            status="manual",
            match_type="manual_allocation" if allocations else "manual",
            confidence=100,
            requires_review=0,
            reason_code="manual_decision",
            explanation=(
                f"Manually matched by {_actor(actor)}. Reason: {reason_sentence} "
                "Source values were not modified."
            ),
            matched_fields_json=_json_dump(comparison.get("matched_fields") or []),
            differences_json=_json_dump(differences),
            tolerances_json=_json_dump(comparison.get("tolerances") or []),
            exception_categories_json="[]",
            allocations_json=_json_dump(allocations),
            candidates_json="[]",
            left_records_json=_json_dump(left_records),
            right_records_json=_json_dump(right_records),
            left_row_ids_json=_json_dump(left_ids),
            right_row_ids_json=_json_dump(right_ids),
            left_amount=left_total,
            right_amount=right_total,
            difference_amount=round(abs(left_total - right_total), 2),
            currency=(
                left_records[0].get("currency") or right_records[0].get("currency") or None
            ),
            decided_by=_actor(actor),
            decided_at=_now(),
            decision_reason=reason,
            created_at=_now(),
            updated_at=_now(),
        )
        session.add(match)
        session.flush()
        for side, records in (("left", left_records), ("right", right_records)):
            for record in records:
                row_id = record.get("row_id")
                session.add(
                    ReconRecordLink(
                        run_id=run.id,
                        match_id=match.id,
                        side=side,
                        row_id=row_id,
                        record_json=_json_dump(record),
                        created_at=_now(),
                    )
                )
        if abs(left_total - right_total) > float(config["amount_tolerance"]):
            _create_exception(
                session,
                run,
                match,
                "amount_mismatch",
                amount=abs(left_total - right_total),
                currency=match.currency,
                source_refs=_source_refs([*left_records, *right_records]),
                description=(
                    f"Manual match accepted with a difference of ₹{abs(left_total - right_total):,.2f}. "
                    f"Reason: {reason}"
                ),
                status="resolved",
                resolution_reason=reason,
            )
        if allocations:
            _create_exception(
                session,
                run,
                match,
                "allocation_required",
                amount=max(left_total, right_total),
                currency=match.currency,
                source_refs=_source_refs([*left_records, *right_records]),
                description=f"Manual allocation accepted. Reason: {reason}",
                status="resolved",
                resolution_reason=reason,
            )
        _audit(
            session,
            run.id,
            "manual_match",
            actor=_actor(actor),
            match_id=match.id,
            previous_status=previous_status,
            new_status="manual",
            reason=reason,
            record_refs=[*left_ids, *right_ids],
            evidence_refs=payload.get("evidence_refs") or [],
        )
        _refresh_run_summary(session, run)
        session.commit()
        session.refresh(match)
        return _decode(match)
    finally:
        session.close()


def _int_list(values: Any) -> list[int]:
    if not isinstance(values, (list, tuple, set)):
        return []
    cleaned = []
    for value in values:
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number and number not in cleaned:
            cleaned.append(number)
    return cleaned


def _validate_allocations(
    allocations: Sequence[Mapping],
    left_ids: Sequence[int],
    right_ids: Sequence[int],
    left_total: float,
    right_total: float,
) -> None:
    if not isinstance(allocations, Sequence) or isinstance(allocations, (str, bytes)):
        raise ValueError("The allocation must be a list.")
    seen_left: set[int] = set()
    seen_right: set[int] = set()
    seen_pairs: set[tuple[int, int]] = set()
    allocated = 0.0
    for index, item in enumerate(allocations):
        if not isinstance(item, Mapping):
            raise ValueError(f"Allocation {index + 1} is not valid.")
        left_id = _as_int(item.get("left_id"))
        right_id = _as_int(item.get("right_id"))
        amount = _as_float(item.get("amount"))
        if left_id not in left_ids or right_id not in right_ids:
            raise ValueError("Every allocation must reference selected records on both sides.")
        if amount is None or amount <= 0:
            raise ValueError("Every allocation needs a positive amount.")
        pair = (int(left_id), int(right_id))
        if pair in seen_pairs:
            raise ValueError("The same allocation pair appears more than once.")
        seen_pairs.add(pair)
        seen_left.add(left_id)
        seen_right.add(right_id)
        allocated += amount
    if seen_left != set(left_ids) or seen_right != set(right_ids):
        raise ValueError("Every selected record must appear in the allocation.")
    limit = min(left_total, right_total)
    tolerance = 1.0
    if allocated > limit + tolerance:
        raise ValueError(
            f"The allocated total ₹{allocated:,.2f} exceeds the smaller side ₹{limit:,.2f}."
        )


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------


def get_exceptions(filters: Mapping[str, Any] | None = None) -> dict:
    filters = filters or {}
    page = max(1, int(filters.get("page") or 1))
    page_size = min(500, max(10, int(filters.get("page_size") or 100)))
    session = get_session()
    try:
        query = session.query(ReconException, ReconRun).join(
            ReconRun, ReconException.run_id == ReconRun.id
        ).filter(_live_run())
        run_id = _as_int(filters.get("run_id"))
        if run_id:
            query = query.filter(ReconException.run_id == run_id)
        status = str(filters.get("status") or "").strip()
        if status == "outstanding":
            query = query.filter(
                ReconException.status.notin_(list(RESOLVED_EXCEPTION_STATUSES))
            )
        elif status:
            query = query.filter(ReconException.status == status)
        category = str(filters.get("category") or "").strip()
        if category:
            query = query.filter(ReconException.category == category)
        assigned_to = str(filters.get("assigned_to") or "").strip()
        if assigned_to:
            query = query.filter(ReconException.assigned_to == assigned_to)
        client_id = _as_int(filters.get("client_id"))
        if client_id:
            query = query.filter(ReconRun.client_id == client_id)
        period_id = _as_int(filters.get("period_id"))
        if period_id:
            query = query.filter(ReconRun.period_id == period_id)
        financial_year_value = str(filters.get("financial_year") or "").strip()
        if financial_year_value:
            query = query.filter(ReconRun.financial_year == financial_year_value)
        workflow_id = str(filters.get("workflow_id") or "").strip()
        if workflow_id:
            query = query.filter(ReconRun.workflow_id == workflow_id)
        search = str(filters.get("search") or "").strip()
        if search:
            needle = f"%{search}%"
            query = query.filter(
                or_(
                    ReconException.title.ilike(needle),
                    ReconException.description.ilike(needle),
                    ReconRun.client_name.ilike(needle),
                    ReconRun.run_uuid.ilike(needle),
                )
            )
        total = int(query.count())
        rows = (
            query.order_by(
                ReconException.status.asc(),
                ReconException.amount.desc(),
                ReconException.id.desc(),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return {
            "exceptions": [
                {
                    **_decode_exception(exception),
                    "run_uuid": run.run_uuid,
                    "client_id": run.client_id,
                    "client_name": run.client_name,
                    "period_id": run.period_id,
                    "period_label": run.period_label,
                    "financial_year": run.financial_year,
                    "workflow_id": run.workflow_id,
                    "workflow_label": run.workflow_label,
                }
                for exception, run in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
            "pages": max(1, (total + page_size - 1) // page_size),
            "filters": recon_filter_options(session),
        }
    finally:
        session.close()


def get_exception_detail(exception_id: int) -> dict:
    session = get_session()
    try:
        exception = _get_live_detail(session, ReconException, int(exception_id))
        if exception is None:
            raise ValueError("That exception was not found.")
        run = _get_live_run(session, exception.run_id)
        match = _get_live_detail(session, ReconMatch, exception.match_id) if exception.match_id else None
        events = (
            session.query(ReconAuditEvent)
            .filter(
                or_(
                    ReconAuditEvent.exception_id == exception.id,
                    ReconAuditEvent.match_id
                    == (exception.match_id if exception.match_id else -1),
                )
            )
            .order_by(ReconAuditEvent.created_at.desc(), ReconAuditEvent.id.desc())
            .all()
        )
        return {
            "exception": _decode_exception(exception),
            "run": _decode_run(run) if run else {},
            "match": _match_row_payload(match) if match else None,
            "audit": [_decode_audit(event) for event in events],
        }
    finally:
        session.close()


def update_exception(payload: Mapping[str, Any], actor: str | None = None) -> dict:
    exception_id = _as_int(payload.get("id") or payload.get("exception_id"))
    if not exception_id:
        raise ValueError("Choose an exception.")
    reason = str(payload.get("reason") or "").strip()
    new_status = str(payload.get("status") or "").strip()
    assigned_to = payload.get("assigned_to")
    evidence = payload.get("evidence")
    if new_status and new_status not in EXCEPTION_STATUSES:
        raise ValueError("That exception status is not available.")
    if new_status and not reason:
        raise ValueError("Record a reason before changing an exception status.")
    session = get_session()
    try:
        exception = _get_live_detail(session, ReconException, exception_id)
        if exception is None:
            raise ValueError("That exception was not found.")
        previous = exception.status
        changed = False
        if new_status and new_status != previous:
            exception.previous_status = previous
            exception.status = new_status
            exception.resolved_at = _now() if new_status in RESOLVED_EXCEPTION_STATUSES else None
            exception.resolution_reason = reason or exception.resolution_reason
            changed = True
        if assigned_to is not None:
            exception.assigned_to = str(assigned_to or "").strip() or None
            changed = True
        if evidence is not None:
            existing = _json_load(exception.evidence_json, [])
            if isinstance(evidence, Mapping):
                existing.append(dict(evidence))
            elif isinstance(evidence, Sequence) and not isinstance(evidence, (str, bytes)):
                existing.extend(evidence)
            exception.evidence_json = _json_dump(existing)
            changed = True
        if reason:
            exception.resolution_reason = reason
        exception.updated_at = _now()
        _audit(
            session,
            exception.run_id,
            "exception_updated",
            actor=_actor(actor),
            match_id=exception.match_id,
            exception_id=exception.id,
            previous_status=previous,
            new_status=exception.status,
            reason=reason or (
                f"Assigned to {exception.assigned_to}" if assigned_to is not None else "Evidence updated"
            ),
            evidence_refs=evidence if isinstance(evidence, list) else ([evidence] if evidence else []),
        )
        if exception.match_id and new_status in {"timing_difference", "approved_adjustment"}:
            match = _get_live_detail(session, ReconMatch, exception.match_id)
            if match is not None:
                match.status = new_status
                match.requires_review = 0
                match.decided_by = _actor(actor)
                match.decided_at = _now()
                match.decision_reason = reason
                match.updated_at = _now()
        if exception.match_id and new_status in {"reopened", "investigating", "open"}:
            match = _get_live_detail(session, ReconMatch, exception.match_id)
            if match is not None and match.status in {
                "accepted",
                "manual",
                "timing_difference",
                "approved_adjustment",
            }:
                match.status = "proposed"
                match.requires_review = 1
                match.updated_at = _now()
        run = _get_live_run(session, exception.run_id)
        if run is not None:
            _refresh_run_summary(session, run)
        session.commit()
        session.refresh(exception)
        return _decode_exception(exception)
    finally:
        session.close()


def add_exception_note(payload: Mapping[str, Any], actor: str | None = None) -> dict:
    exception_id = _as_int(payload.get("exception_id") or payload.get("id"))
    note = str(payload.get("note") or payload.get("reason") or "").strip()
    if not exception_id:
        raise ValueError("Choose an exception.")
    if len(note) < 2:
        raise ValueError("Write a note before saving it.")
    session = get_session()
    try:
        exception = _get_live_detail(session, ReconException, exception_id)
        if exception is None:
            raise ValueError("That exception was not found.")
        _audit(
            session,
            exception.run_id,
            "note_added",
            actor=_actor(actor),
            match_id=exception.match_id,
            exception_id=exception.id,
            previous_status=exception.status,
            new_status=exception.status,
            reason=note,
            evidence_refs=payload.get("evidence_refs") or [],
        )
        exception.updated_at = _now()
        session.commit()
        return {"ok": True, "exception_id": exception.id}
    finally:
        session.close()


def record_pack_marker(payload: Mapping[str, Any], actor: str | None = None) -> dict:
    """Record a presentation marker for a monthly-pack decision transition.

    Markers exist for rare transitions that ordinary exception statuses cannot
    distinguish (for example reject-after-accepted on a one-sided row, or
    clearing a noted/rejected one-sided row).  They write an audit event only:
    match status, run counts and completion status are not changed.
    """
    payload = payload if isinstance(payload, Mapping) else {}
    action = str(payload.get("action") or "").strip()
    if action not in _PACK_MARKER_DECISIONS:
        raise ValueError("That reconciliation marker action is not available.")
    match_id = _as_int(payload.get("match_id"))
    if not match_id:
        raise ValueError("Choose a reconciliation row.")
    reason = str(payload.get("reason") or "").strip()
    if not reason:
        reason = _PACK_MARKER_DEFAULT_REASONS[action]
    reason = reason[:1000]
    session = get_session()
    try:
        match = _get_live_detail(session, ReconMatch, match_id)
        if match is None:
            raise ValueError("That reconciliation row was not found.")
        run = _get_live_run(session, match.run_id)
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        saved_match_id = int(match.id)
        status_snapshot = match.status
        _audit(
            session,
            run.id,
            action,
            actor=_actor(actor),
            match_id=saved_match_id,
            previous_status=status_snapshot,
            new_status=status_snapshot,
            reason=reason,
        )
        match.updated_at = _now()
        session.commit()
        return {"ok": True, "match_id": saved_match_id, "action": action}
    finally:
        session.close()


def add_match_note(payload: Mapping[str, Any], actor: str | None = None) -> dict:
    match_id = _as_int(payload.get("match_id") or payload.get("id"))
    note = str(payload.get("note") or payload.get("reason") or "").strip()
    if not match_id:
        raise ValueError("Choose a reconciliation row.")
    if len(note) < 2:
        raise ValueError("Write a note before saving it.")
    session = get_session()
    try:
        match = _get_live_detail(session, ReconMatch, match_id)
        if match is None:
            raise ValueError("That reconciliation row was not found.")
        _audit(
            session,
            match.run_id,
            "note_added",
            actor=_actor(actor),
            match_id=match.id,
            previous_status=match.status,
            new_status=match.status,
            reason=note,
            evidence_refs=payload.get("evidence_refs") or [],
        )
        match.updated_at = _now()
        session.commit()
        return {"ok": True, "match_id": match.id}
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Run history
# ---------------------------------------------------------------------------


def rerun(run_id: int, actor: str | None = None, *, background: bool = True) -> dict:
    session = get_session()
    try:
        run = _get_live_run(session, int(run_id))
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        return start_reconciliation(
            run.period_id,
            run.workflow_id,
            ruleset_id=run.ruleset_id,
            actor=actor,
            background=background,
            parent_run_id=run.id,
        )
    finally:
        session.close()


def compare_runs(run_a: int, run_b: int) -> dict:
    session = get_session()
    try:
        first = _get_live_run(session, int(run_a))
        second = _get_live_run(session, int(run_b))
        if first is None or second is None:
            raise ValueError("Both reconciliation runs are needed for a comparison.")
        if first.period_id != second.period_id or first.workflow_id != second.workflow_id:
            raise ValueError("Compare runs from the same period and workflow.")
        first_map = _record_status_map(session, first.id)
        second_map = _record_status_map(session, second.id)
        changed = []
        for key in sorted(set(first_map) | set(second_map)):
            left = first_map.get(key)
            right = second_map.get(key)
            if left == right:
                continue
            if left is None:
                change = "added"
            elif right is None:
                change = "removed"
            else:
                change = "changed"
            changed.append(
                {
                    "key": key,
                    "change": change,
                    "before": left,
                    "after": right,
                }
            )
        return {
            "run_a": _decode_run(first),
            "run_b": _decode_run(second),
            "counts_delta": _delta(
                _json_load(first.counts_json, {}), _json_load(second.counts_json, {})
            ),
            "totals_delta": _delta(
                _json_load(first.totals_json, {}), _json_load(second.totals_json, {})
            ),
            "changes": changed[:1000],
            "change_count": len(changed),
            "added": sum(1 for item in changed if item["change"] == "added"),
            "removed": sum(1 for item in changed if item["change"] == "removed"),
            "changed": sum(1 for item in changed if item["change"] == "changed"),
        }
    finally:
        session.close()


def _record_status_map(session, run_id: int) -> dict[str, dict]:
    links = (
        session.query(ReconRecordLink, ReconMatch)
        .join(ReconMatch, ReconRecordLink.match_id == ReconMatch.id)
        .filter(
            ReconRecordLink.run_id == run_id,
            ReconMatch.is_superseded == 0,
        )
        .all()
    )
    result = {}
    for link, match in links:
        if link.row_id:
            key = f"{link.side}:row:{link.row_id}"
        else:
            payload = _json_load(link.record_json, {})
            reference = payload.get("reference") or payload.get("account") or "aggregate"
            key = f"{link.side}:ref:{reference}"
        result[key] = {
            "status": match.status,
            "classification": match.classification,
            "confidence": match.confidence,
        }
    return result


def _delta(before: Mapping, after: Mapping) -> dict:
    keys = sorted(set(before) | set(after))
    changes = {}
    for key in keys:
        left = before.get(key)
        right = after.get(key)
        if left == right:
            continue
        if isinstance(left, (int, float)) or isinstance(right, (int, float)):
            try:
                changes[key] = round(float(right or 0) - float(left or 0), 2)
                continue
            except (TypeError, ValueError):
                pass
        changes[key] = {"before": left, "after": right}
    return changes


def run_audit(run_id: int) -> dict:
    session = get_session()
    try:
        run = _get_live_run(session, int(run_id))
        if run is None:
            raise ValueError("That reconciliation run was not found.")
        events = (
            session.query(ReconAuditEvent)
            .filter(ReconAuditEvent.run_id == run.id)
            .order_by(ReconAuditEvent.created_at.desc(), ReconAuditEvent.id.desc())
            .all()
        )
        return {"run": _decode_run(run), "events": [_decode_audit(event) for event in events]}
    finally:
        session.close()


def review_workload() -> dict:
    session = get_session()
    try:
        rows = (
            session.query(ReconException.assigned_to, func.count(ReconException.id))
            .filter(ReconException.status.notin_(list(RESOLVED_EXCEPTION_STATUSES)))
            .group_by(ReconException.assigned_to)
            .order_by(func.count(ReconException.id).desc())
            .all()
        )
        return {
            "reviewers": [
                {"name": name or "Unassigned", "count": int(count)}
                for name, count in rows
            ]
        }
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Reconciliation Centre -> legacy monthly pack reconciliation block
# ---------------------------------------------------------------------------


def _legacy_status_for_match(match: ReconMatch) -> str:
    status = str(match.status or "").lower()
    code = public_reason_code(match.reason_code)
    classification = str(match.classification or "").lower()
    if status in {"matched", "manual", "timing_difference", "approved_adjustment"}:
        return "matched"
    if status == "accepted" and (
        code == "values_agree" or classification in {"exact", "strong"}
    ):
        # Accepting an already-clean matched row changes only its decision;
        # it must stay matched, not create a phantom "likely" exception.
        return "matched"
    if status == "duplicate":
        return "duplicate"
    if status == "reversal_candidate":
        return "credit_note"
    left = _json_load(match.left_records_json, [])
    right = _json_load(match.right_records_json, [])
    if code == "currency_mismatch":
        return "currency_mismatch"
    if status in UNMATCHED_STATUSES or status == "rejected":
        if left and right:
            return "amount_mismatch" if code in {"amount_mismatch", "total_differs"} else "likely"
        return "portal_only" if left else "books_only"
    if match.match_type in {"one_to_many", "many_to_one", "partial"}:
        return "split_merged"
    if code in {"amount_mismatch", "total_differs"} or match.classification == "partial":
        return "amount_mismatch"
    if code in {"tax_difference", "tax_differs"}:
        return "tax_mismatch"
    if code == "duplicate_reference":
        return "duplicate"
    if code == "possible_reversal":
        return "credit_note"
    if left and right:
        return "likely"
    return "portal_only" if left else "books_only"


def _record_tax_field(record: Mapping[str, Any], key: str) -> Any:
    return _as_float(record.get(key))


def _pack_event_decision(event: ReconAuditEvent, decision: str) -> dict:
    return {
        "decision": decision,
        "decision_reason": str(event.reason or ""),
        "decision_note": "",
        "decision_by": str(event.actor or ""),
        "decision_at": _local_iso(event.created_at) or "",
    }


def _released_parent_match_id(match: ReconMatch) -> int | None:
    code = str(match.reason_code or "")
    prefix = f"{RELEASED_MATCH_REASON}:"
    if not code.startswith(prefix):
        return None
    tail = code[len(prefix):].split(":", 1)[0]
    try:
        parent_id = int(tail)
    except (TypeError, ValueError):
        return None
    return parent_id if parent_id > 0 else None


def _legacy_row_decision(
    match: ReconMatch,
    exceptions: Sequence[ReconException],
    events: Sequence[ReconAuditEvent],
) -> dict | None:
    """Derive a truthful legacy decision for a match row.

    Matched/accepted matches use the match's own decision (and a note on a
    matched row is surfaced as noted).  One-sided rows record decisions on
    their linked exceptions and audit trail: resolved exceptions mean
    accepted; a reopen/clear returns the row to undecided; a rejection/note
    maps to rejected/noted.  Released rows from a rejected pair inherit the
    parent rejection, while released rows from an unmatch/clear stay
    undecided.  Rejected-after-accepted and a manual reopen share the same
    exception state (reopened); until the bridge records an explicit marker
    they are shown as undecided rather than guessing.
    """
    status = str(match.status or "").lower()
    ordered_events = sorted(
        list(events or []),
        key=lambda event: int(event.id or 0),
    )
    if ordered_events:
        latest_action = str(ordered_events[-1].action or "")
        if latest_action in _PACK_MARKER_DECISIONS:
            marker_decision = _PACK_MARKER_DECISIONS[latest_action]
            if marker_decision is None:
                return None
            return _pack_event_decision(ordered_events[-1], marker_decision)
    if bool(match.decided_by) and (status in MATCHED_STATUSES or status == "accepted"):
        return {
            "decision": "accepted",
            "decision_reason": match.decision_reason or "",
            "decision_note": "",
            "decision_by": match.decided_by or "",
            "decision_at": _local_iso(match.decided_at) or "",
        }
    if status in MATCHED_STATUSES:
        if ordered_events and str(ordered_events[-1].action or "") == "note_added":
            return _pack_event_decision(ordered_events[-1], "noted")
        return None
    linked = list(exceptions or [])
    if linked and all(
        str(item.status or "").lower() in RESOLVED_EXCEPTION_STATUSES
        for item in linked
    ):
        resolved_events = [
            event
            for event in ordered_events
            if event.action == "exception_updated"
            and str(event.new_status or "").lower() in RESOLVED_EXCEPTION_STATUSES
        ]
        chosen = resolved_events[-1] if resolved_events else (ordered_events[-1] if ordered_events else None)
        if chosen is not None:
            info = _pack_event_decision(chosen, "accepted")
        else:
            info = {"decision": "accepted", "decision_reason": "", "decision_note": "", "decision_by": "", "decision_at": ""}
        if not info["decision_reason"]:
            for item in linked:
                if item.resolution_reason:
                    info["decision_reason"] = str(item.resolution_reason)
                    break
        if not info["decision_at"]:
            latest = max(linked, key=lambda item: item.id or 0)
            info["decision_at"] = _local_iso(latest.resolved_at or latest.updated_at) or ""
        return info
    if not ordered_events:
        return None
    latest = ordered_events[-1]
    action = str(latest.action or "")
    if action == "note_added":
        return _pack_event_decision(latest, "noted")
    if action == "match_rejected":
        # Parent rejection (inherited by both rows released from that pair)
        # or a direct match rejection: the decision is rejected.
        return _pack_event_decision(latest, "rejected")
    if action == "match_unmatched":
        # Undo/clear or an unmatch releases rows back to undecided.
        return None
    if action in {"match_accepted", "manual_match"}:
        return _pack_event_decision(latest, "accepted")
    if action == "exception_updated":
        new_status = str(latest.new_status or "").lower()
        previous_status = str(latest.previous_status or "").lower()
        reason = str(latest.reason or "")
        if new_status in RESOLVED_EXCEPTION_STATUSES:
            return None
        if new_status == "reopened" and previous_status in RESOLVED_EXCEPTION_STATUSES:
            # Undo/clear or a manual reopen after an accepted exception.
            return None
        if new_status in {"open", "reopened", "investigating", "assigned"}:
            resolution_reasons = {
                str(item.resolution_reason or "")
                for item in linked
                if item.resolution_reason
            }
            if reason and reason in resolution_reasons:
                return _pack_event_decision(latest, "rejected")
        return None
    return None


def _legacy_pack_decisions(
    rows: Sequence[Mapping[str, Any]],
    match_status_by_key: Mapping[str, str] | None = None,
) -> dict:
    """Legacy decision summary, counting currency-mismatch rows too."""
    from apps.engine import decisions as legacy_decisions

    summary = legacy_decisions.summarize(rows)
    for row in rows:
        if row.get("status") != "currency_mismatch":
            continue
        if legacy_decisions.needs_decision(row):
            continue  # already counted by the legacy summariser
        value = _as_float(row.get("amount_2b"))
        if value is None:
            value = _as_float(row.get("amount_books"))
        value = abs(value or 0.0)
        counts = summary["counts"]
        money = summary["money"]
        counts["exceptions"] = int(counts.get("exceptions") or 0) + 1
        money["at_stake"] = round(float(money.get("at_stake") or 0.0) + value, 2)
        decision = str(row.get("decision") or "")
        bucket = decision if decision in legacy_decisions.DECISIONS else "undecided"
        counts[bucket] = int(counts.get(bucket) or 0) + 1
        money[bucket] = round(float(money.get(bucket) or 0.0) + value, 2)
        if row.get("is_new"):
            counts["new"] = int(counts.get("new") or 0) + 1
        code = str(row.get("decision_reason_code") or "")
        if code:
            summary["by_reason"][code] = summary["by_reason"].get(code, 0) + 1
    # Decisions can now be recorded on already-matched rows too (the monthly
    # pack action routes them to the Recon Centre run).  Count those decision
    # buckets without turning matched rows into exceptions or money at stake.
    statuses = match_status_by_key or {}
    for row in rows:
        if row.get("status") != "matched":
            continue
        decision = str(row.get("decision") or "")
        if decision not in legacy_decisions.DECISIONS:
            continue
        source_status = statuses.get(str(row.get("row_key") or ""), "")
        # A clean matched row accepted in the pack becomes match status
        # "accepted" and is counted.  A manual/timing/approved match already
        # had its own decision semantics; don't inflate accepted counts with
        # the automatic matched-row decision display.
        if decision == "accepted" and source_status and source_status != "accepted":
            continue
        counts = summary["counts"]
        counts[decision] = int(counts.get(decision) or 0) + 1
    return summary


def latest_pack_recon(period_id: int) -> dict | None:
    """Present the latest completed Recon Centre run as a monthly pack block.

    The legacy monthly pack (pack_summary.json -> ``recon``) was written from
    the older ``run_reconciliation`` store, so its rows and decisions stayed
    disconnected from Recon Centre decisions.  This adapter returns the same
    shape read by the pack UI and the Exceptions_Only / Summary exporters,
    derived from the latest completed run and its current decisions.  Returns
    ``None`` when the period has no completed Recon Centre run, in which case
    callers should keep the existing legacy pack block.
    """
    from apps.engine import decisions as legacy_decisions
    from apps.engine.recon import COUNT_KEYS as LEGACY_COUNT_KEYS, _totals as legacy_totals

    session = get_session()
    try:
        run = (
            session.query(ReconRun)
            .filter(
                ReconRun.period_id == int(period_id),
                ReconRun.status == "completed",
                _live_run(),
            )
            .order_by(ReconRun.created_at.desc(), ReconRun.id.desc())
            .first()
        )
        if run is None:
            return None
        matches = (
            session.query(ReconMatch)
            .filter(ReconMatch.run_id == run.id, ReconMatch.is_superseded == 0)
            .order_by(ReconMatch.ordinal.asc(), ReconMatch.id.asc())
            .all()
        )
        run_exceptions = (
            session.query(ReconException)
            .filter(ReconException.run_id == run.id)
            .order_by(ReconException.id.asc())
            .all()
        )
        exceptions_by_match: dict[int, list[ReconException]] = {}
        exception_to_match: dict[int, int] = {}
        for exception in run_exceptions:
            if exception.match_id is not None:
                exceptions_by_match.setdefault(int(exception.match_id), []).append(exception)
                exception_to_match[int(exception.id)] = int(exception.match_id)
        run_events = (
            session.query(ReconAuditEvent)
            .filter(ReconAuditEvent.run_id == run.id)
            .order_by(ReconAuditEvent.id.asc())
            .all()
        )
        events_by_match: dict[int, list[ReconAuditEvent]] = {}
        for event in run_events:
            match_id = event.match_id or exception_to_match.get(int(event.exception_id or 0))
            if match_id is None:
                continue
            events_by_match.setdefault(int(match_id), []).append(event)
        rows: list[dict] = []
        counts = {key: 0 for key in LEGACY_COUNT_KEYS}
        counts.setdefault("currency_mismatch", 0)
        record_currencies: set[str] = set()
        for match in matches:
            left = _json_load(match.left_records_json, [])
            right = _json_load(match.right_records_json, [])
            left_first = left[0] if left else {}
            right_first = right[0] if right else {}
            for record in [*left, *right]:
                if record.get("amount") is not None:
                    record_currencies.add(normalize_currency(record.get("currency")))
            status = _legacy_status_for_match(match)
            counts[status] = counts.get(status, 0) + 1
            left_amount = _as_float(match.left_amount) if left else None
            right_amount = _as_float(match.right_amount) if right else None
            difference = None
            if left_amount is not None and right_amount is not None:
                difference = round(left_amount - right_amount, 2)
            elif match.difference_amount is not None:
                difference = _as_float(match.difference_amount)
            decision_events = list(events_by_match.get(int(match.id), []))
            parent_id = _released_parent_match_id(match)
            if parent_id is not None:
                decision_events.extend(events_by_match.get(parent_id, []))
                decision_events.sort(key=lambda event: int(event.id or 0))
            decision_info = _legacy_row_decision(
                match,
                exceptions_by_match.get(int(match.id), []),
                decision_events,
            ) or {}
            decision = str(decision_info.get("decision") or "")
            reason_text = str(decision_info.get("decision_reason") or "")
            row = {
                "status": status,
                "reason": match.explanation or "",
                "decision": decision,
                "decision_label": legacy_decisions.decision_label(decision),
                "decision_reason_code": "",
                "decision_reason": reason_text,
                "decision_note": str(decision_info.get("decision_note") or ""),
                "decision_by": str(decision_info.get("decision_by") or ""),
                "decision_at": str(decision_info.get("decision_at") or ""),
                "needs_decision": (
                    legacy_decisions.needs_decision({"status": status})
                    or status == "currency_mismatch"
                ),
                "is_new": False,
                "gstin": str(left_first.get("gstin") or right_first.get("gstin") or ""),
                "party": str(left_first.get("party") or right_first.get("party") or ""),
                "invoice_2b": str(left_first.get("reference") or ""),
                "invoice_books": str(right_first.get("reference") or ""),
                "date_2b": str(left_first.get("date") or ""),
                "date_books": str(right_first.get("date") or ""),
                "amount_2b": round(left_amount, 2) if left_amount is not None else None,
                "amount_books": round(right_amount, 2) if right_amount is not None else None,
                "amount_diff": difference,
                "tax_taxable_2b": _record_tax_field(left_first, "taxable"),
                "tax_taxable_books": _record_tax_field(right_first, "taxable"),
                "tax_cgst_2b": _record_tax_field(left_first, "cgst"),
                "tax_cgst_books": _record_tax_field(right_first, "cgst"),
                "tax_sgst_2b": _record_tax_field(left_first, "sgst"),
                "tax_sgst_books": _record_tax_field(right_first, "sgst"),
                "tax_igst_2b": _record_tax_field(left_first, "igst"),
                "tax_igst_books": _record_tax_field(right_first, "igst"),
                "bank_hint": "",
                "source_2b": str(left_first.get("source") or left_first.get("file_name") or ""),
                "source_books": str(right_first.get("source") or right_first.get("file_name") or ""),
                "source_2b_all": [
                    str(item.get("source") or item.get("file_name") or "")
                    for item in left
                    if item.get("source") or item.get("file_name")
                ],
                "source_books_all": [
                    str(item.get("source") or item.get("file_name") or "")
                    for item in right
                    if item.get("source") or item.get("file_name")
                ],
            }
            rows.append(row)
        for row, key in zip(rows, legacy_decisions.row_keys(rows)):
            row["row_key"] = key
        match_status_by_key = {
            str(row.get("row_key") or ""): str(match.status or "").lower()
            for row, match in zip(rows, matches)
        }
        config = sanitise_rules(
            _json_load(run.rules_snapshot_json, {}).get("config") or {}
        )
        run_totals = _json_load(run.totals_json, {})
        mixed_currencies = bool(run_totals.get("mixed_currencies")) or len(
            record_currencies
        ) > 1
        by_currency = run_totals.get("by_currency") or {}
        if mixed_currencies:
            legacy_totals_value = {
                "portal_total": None,
                "books_total": None,
                "gap": None,
                "credit_at_risk": None,
                "unsupported_credit": None,
                "same_bill_total": None,
                "credit_note_total": None,
                "mixed_currencies": True,
                "by_currency": by_currency,
            }
        else:
            legacy_totals_value = legacy_totals(rows)
        payload = {
            "counts": counts,
            "totals": legacy_totals_value,
            "tolerances": {
                "days": int(config.get("date_tolerance_days") or 0),
                "amount": float(config.get("amount_tolerance") or 0),
            },
            "rows": rows,
            "decisions": _legacy_pack_decisions(rows, match_status_by_key),
            "mixed_currencies": mixed_currencies,
            "run_id": run.id,
            "run_uuid": run.run_uuid,
            "workflow_id": run.workflow_id,
            "workflow_label": run.workflow_label,
        }
        if mixed_currencies:
            payload["by_currency"] = by_currency
        return payload
    finally:
        session.close()
