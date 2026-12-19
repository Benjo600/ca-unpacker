from __future__ import annotations

import json

from apps.engine.db import Client, DataPack, Job, Period, ReconRun, StoredFile, get_session
from apps.engine.evidence_review import read_review
from apps.engine.kinds import KIND_LABELS
from apps.engine.recon_datasets import reconciliation_workspace
from apps.engine.recon_workflows import latest_reconciliation_summary
from apps.engine.timestamps import iso_local

_ATTENTION_OUTCOMES = {"needs_review", "failed", "unclassified"}
_RECENT_LIMIT = 8
# Recent activity is scanned deeper than it is shown: a run that processed
# nothing is noise (a re-dropped folder, a refused batch), and skipping those
# must not leave the panel short when real runs exist further back.
_RECENT_SCAN = _RECENT_LIMIT * 4


def _outcome_counts(files: list[StoredFile]) -> dict[str, int]:
    counts = {
        "processed": 0,
        "needs_review": 0,
        "failed": 0,
        "unclassified": 0,
    }
    for row in files:
        outcome = row.parse_outcome or "unclassified"
        if outcome not in counts:
            outcome = "unclassified"
        counts[outcome] += 1
    return counts


def _effective_kind(row: StoredFile) -> str:
    return row.override_kind or row.detected_kind or "unknown"


def _iso(value) -> str | None:
    """Present a stored UTC moment in local time with its offset."""
    return iso_local(value) if value else None


def _json_load(text: str | None, fallback):
    try:
        value = json.loads(text or "")
    except (TypeError, ValueError, json.JSONDecodeError):
        return fallback
    return value


def _latest_persisted_run() -> dict:
    session = get_session()
    try:
        run = (
            session.query(ReconRun)
            .filter(ReconRun.status.in_(("completed", "completed_with_exceptions")))
            .order_by(ReconRun.completed_at.desc(), ReconRun.id.desc())
            .first()
        )
        if run is None:
            return {"available": False}
        counts = _json_load(run.counts_json, {})
        totals = _json_load(run.totals_json, {})
        return {
            "available": True,
            "run_id": run.id,
            "period_id": run.period_id,
            "period_label": run.period_label,
            "client_name": run.client_name,
            "workflow_id": run.workflow_id,
            "workflow_label": run.workflow_label,
            "left_label": "",
            "right_label": "",
            "counts": counts,
            "totals": totals,
            "metrics": {
                "matched": int(totals.get("matched_records") or 0),
                "unmatched": int(totals.get("unmatched_records") or 0),
                "review": int(totals.get("proposed_records") or 0)
                + int(totals.get("duplicate_records") or 0)
                + int(totals.get("reversal_records") or 0),
                "duplicate": int(totals.get("duplicate_records") or 0),
                "match_rate": float(totals.get("match_rate") or 0),
                "records_processed": int(totals.get("records_processed") or 0),
            },
            "generated_at": _iso(run.completed_at),
        }
    finally:
        session.close()


def get_dashboard() -> dict:
    session = get_session()
    try:
        clients = session.query(Client).order_by(Client.name.asc()).all()
        periods = session.query(Period).order_by(Period.id.asc()).all()
        files = session.query(StoredFile).order_by(StoredFile.id.asc()).all()
        recent_jobs = (
            session.query(Job, Period, Client)
            .join(Period, Job.period_id == Period.id)
            .join(Client, Job.client_id == Client.id)
            .order_by(Job.created_at.desc(), Job.id.desc())
            .limit(_RECENT_SCAN)
            .all()
        )
        job_files: dict[int, dict[str, int]] = {}
        for row in files:
            bucket = job_files.setdefault(
                row.job_id,
                {
                    "processed": 0,
                    "needs_review": 0,
                    "failed": 0,
                    "unclassified": 0,
                },
            )
            outcome = row.parse_outcome or "unclassified"
            if outcome not in bucket:
                outcome = "unclassified"
            bucket[outcome] += 1

        period_map = {
            period.id: {
                "label": period.label,
                "client_id": period.client_id,
            }
            for period in periods
        }
        clients_by_id = {client.id: client for client in clients}
        client_map = {client.id: client.name for client in clients}
        outcome_counts = _outcome_counts(files)
        kind_counts: dict[str, dict] = {}
        for row in files:
            kind = _effective_kind(row)
            bucket = kind_counts.setdefault(
                kind,
                {
                    "kind": kind,
                    "label": KIND_LABELS.get(kind, kind),
                    "count": 0,
                    "processed": 0,
                    "needs_review": 0,
                    "failed": 0,
                    "unclassified": 0,
                },
            )
            outcome = row.parse_outcome or "unclassified"
            if outcome not in {"processed", "needs_review", "failed", "unclassified"}:
                outcome = "unclassified"
            bucket["count"] += 1
            bucket[outcome] += 1

        attention = []
        for row in sorted(
            (item for item in files if (item.parse_outcome or "") in _ATTENTION_OUTCOMES),
            key=lambda item: item.processed_at or item.created_at,
            reverse=True,
        )[:_RECENT_LIMIT]:
            period = period_map.get(row.period_id) or {}
            attention.append(
                {
                    "file_id": row.id,
                    "period_id": row.period_id,
                    "period_label": period.get("label") or "",
                    "client_name": client_map.get(period.get("client_id")) or "",
                    "file_name": row.original_name,
                    "kind": _effective_kind(row),
                    "kind_label": KIND_LABELS.get(_effective_kind(row), _effective_kind(row)),
                    "outcome": row.parse_outcome or "unclassified",
                    "reason": row.parse_reason_message
                    or row.classify_reason
                    or "Needs review.",
                }
            )

        activity = []
        for job, period, client in recent_jobs:
            counts = job_files.get(
                job.id,
                {
                    "processed": 0,
                    "needs_review": 0,
                    "failed": 0,
                    "unclassified": 0,
                },
            )
            # A run that left no document behind did no work: "Completed with
            # warnings · 0 files · 0 / 0 Processed" fills the panel with rows
            # that cannot be acted on. A *failed* run that did store files is
            # kept, because its files are exactly what the CA has to look at.
            if not sum(counts.values()):
                continue
            activity.append(
                {
                    "job_id": job.id,
                    "period_id": period.id,
                    "period_label": period.label,
                    "client_name": client.name,
                    "status": job.status,
                    "files": sum(counts.values()),
                    "processed": counts["processed"],
                    "needs_review": counts["needs_review"],
                    "failed": counts["failed"],
                    "unclassified": counts["unclassified"],
                    "created_at": _iso(job.created_at),
                    "finished_at": _iso(job.finished_at),
                    "error_message": job.error_message or "",
                }
            )
            if len(activity) >= _RECENT_LIMIT:
                break

        files_by_period = {}
        for row in files:
            files_by_period.setdefault(row.period_id, []).append(row)
        latest_packs = {}
        for pack in session.query(DataPack.period_id, DataPack.review_evidence_json).order_by(DataPack.id.desc()):
            latest_packs.setdefault(pack.period_id, pack.review_evidence_json)
        queue = []
        for period in periods:
            sources = files_by_period.get(period.id) or []
            if not sources:
                continue
            review = read_review(
                latest_packs.get(period.id), sources, client=clients_by_id.get(period.client_id), period=period
            )
            counts = (review or {}).get("finding_counts") or {}
            queue.append({
                "period_id": period.id, "client_name": client_map.get(period.client_id) or "",
                "period_label": period.label, "checked": review is not None,
                "review": int(counts.get("review") or 0),
                "needs_evidence": int(counts.get("needs_evidence") or 0),
                "expected_missing": (review or {}).get("expected_missing") or [],
            })
        queue.sort(key=lambda item: (-len(item["expected_missing"]), -item["review"],
                                     -item["needs_evidence"], item["checked"],
                                     item["client_name"], -item["period_id"]))

        total_rows = sum(
            int(getattr(row, "parse_row_count", 0) or 0) for row in files
        )
    finally:
        session.close()

    workspace = reconciliation_workspace()
    latest_reconciliation = _latest_persisted_run()
    if not latest_reconciliation.get("available"):
        latest_reconciliation = latest_reconciliation_summary(workspace)
    ready_periods = sum(
        1 for period in workspace.get("periods") or [] if period.get("has_comparison")
    )

    document_types = sorted(
        kind_counts.values(),
        key=lambda item: (-item["count"], item["label"]),
    )
    attention_total = (
        outcome_counts["needs_review"]
        + outcome_counts["failed"]
        + outcome_counts["unclassified"]
    )
    return {
        "generated_at": iso_local(),
        "totals": {
            "clients": len(clients),
            "periods": len(periods),
            "documents": len(files),
            "rows_extracted": total_rows,
            "processed": outcome_counts["processed"],
            "needs_review": outcome_counts["needs_review"],
            "failed": outcome_counts["failed"],
            "unclassified": outcome_counts["unclassified"],
            "attention": attention_total,
            "recon_ready_periods": ready_periods,
        },
        "status_counts": outcome_counts,
        "document_types": document_types,
        "recent_activity": activity,
        "attention": attention,
        "evidence_queue": queue[:100],
        "evidence_period_count": len(queue),
        "latest_reconciliation": latest_reconciliation,
        "periods": [
            {
                "id": period["id"],
                "label": period["label"],
                "client_id": period["client_id"],
                "client_name": period["client_name"],
                "has_comparison": period.get("has_comparison", False),
            }
            for period in workspace.get("periods") or []
        ],
    }
