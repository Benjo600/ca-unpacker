/**
 * Every column the runs table has, in one place.
 *
 * The definition is deliberately grid-agnostic: `value` is the raw datum a grid
 * would sort or filter on, and `render` is the cell's presentation. Nothing here
 * knows about `<table>`, `DataTable`, or TanStack. `toDataTableColumns()` is the
 * only adapter, so replacing the grid means re-implementing that function — not
 * touching this file or the screen.
 *
 * Widths are percentages and sum to exactly 100 with the action column, because
 * the table is `table-layout: fixed`: a pixel action column pushes the total
 * past 100% and Chromium then shrinks every column, which is how header labels
 * start clipping.
 */

import type { ReactNode } from "react";
import type { ReconRun } from "../../bridge";
import type { Column } from "../../components/DataTable";
import { formatCount, formatDate, formatTime } from "../../format";

export interface ReconRunColumn {
  key: string;
  header: string;
  /** Full meaning, on the header cell's title, for abbreviations. */
  hint?: string;
  width: string;
  align?: "left" | "right";
  fig?: boolean;
  id?: boolean;
  /** Extra class on the cell, for the one column that wraps. */
  cellClass?: string;
  /** Sortable/filterable datum. No JSX: a grid can read this without rendering. */
  value: (run: ReconRun) => string | number | null;
  /** Presentation only. */
  render: (run: ReconRun) => ReactNode;
}

export const RUN_ACTIONS_WIDTH = "11%";
export const RUN_TABLE_MIN_WIDTH = 1360;

/** Run status -> the product's own state words and colour vocabulary. */
export const RUN_STATUS: Record<
  string,
  { label: string; full: string; tone: "ok" | "warn" | "bad" | "muted" }
> = {
  completed: { label: "Completed", full: "Completed", tone: "ok" },
  completed_with_exceptions: {
    label: "With exceptions",
    full: "Completed with exceptions",
    tone: "warn",
  },
  in_progress: { label: "In progress", full: "In progress", tone: "warn" },
  running: { label: "In progress", full: "Running now", tone: "warn" },
  queued: { label: "Queued", full: "Queued", tone: "warn" },
  failed: { label: "Failed", full: "Failed", tone: "bad" },
  cancelled: { label: "Cancelled", full: "Cancelled", tone: "muted" },
};

export function runStatus(run: ReconRun): { label: string; full: string; tone: "ok" | "warn" | "bad" | "muted" } {
  const key = run.completion_status || run.status;
  const known = RUN_STATUS[key];
  if (known) return known;
  const fallback = key.replace(/_/g, " ");
  return { label: fallback, full: fallback, tone: "muted" };
}

export function shortRunId(run: ReconRun): string {
  return String(run.run_uuid || "").slice(0, 8) || `#${run.id}`;
}

/** One open-exception figure per run, or null when the run never got that far. */
export function openExceptionCount(run: ReconRun): number | null {
  const value = run.totals?.open_exceptions;
  return typeof value === "number" ? value : null;
}

export const RECON_RUN_COLUMNS: readonly ReconRunColumn[] = [
  {
    key: "run",
    header: "Run",
    width: "8%",
    value: (run) => run.id,
    render: (run) => (
      <span className="cu-recon__run">
        <span className="cu-id" title={run.run_uuid}>
          {shortRunId(run)}
        </span>
        <span className="cu-recon__sub">#{run.id}</span>
      </span>
    ),
  },
  {
    key: "client",
    header: "Client / period",
    hint: "The client and accounting period this run belongs to",
    width: "15%",
    value: (run) => run.client_name,
    render: (run) => (
      <span className="cu-recon__stack">
        <span className="cu-recon__strong" title={run.client_name}>
          {run.client_name || "Unnamed client"}
        </span>
        <span className="cu-recon__sub" title={`${run.period_label} · FY ${run.financial_year}`}>
          {run.period_label || "—"} · FY {run.financial_year || "—"}
        </span>
      </span>
    ),
  },
  {
    key: "type",
    header: "Type",
    hint: "Which two sources this run compared",
    width: "16%",
    cellClass: "cu-recon__type",
    value: (run) => run.workflow_label,
    render: (run) => <span title={run.workflow_label}>{run.workflow_label || "—"}</span>,
  },
  {
    key: "when",
    header: "When",
    hint: "When the run was started",
    width: "9%",
    value: (run) => run.created_at ?? "",
    render: (run) => (
      <span className="cu-recon__stack">
        <span className="cu-recon__when">{formatDate(run.created_at)}</span>
        <span className="cu-recon__sub">{formatTime(run.created_at)}</span>
      </span>
    ),
  },
  {
    key: "records",
    header: "Records",
    hint: "Rows read from both sources",
    width: "8%",
    align: "right",
    fig: true,
    value: (run) => run.totals?.records_processed ?? null,
    render: (run) => formatCount(run.totals?.records_processed),
  },
  {
    key: "matched",
    header: "Matched",
    hint: "Records tied out to the other source",
    width: "8%",
    align: "right",
    fig: true,
    value: (run) => run.totals?.matched_records ?? null,
    render: (run) => (
      <span className={Number(run.totals?.matched_records ?? 0) > 0 ? "cu-tone-ok" : "cu-tone-mute"}>
        {formatCount(run.totals?.matched_records)}
      </span>
    ),
  },
  {
    key: "unmatched",
    header: "Unmatched",
    hint: "Records with no counterpart; still visible, never discarded",
    width: "8%",
    align: "right",
    fig: true,
    value: (run) => run.totals?.unmatched_records ?? null,
    render: (run) => (
      <span className={Number(run.totals?.unmatched_records ?? 0) > 0 ? "cu-tone-bad" : "cu-tone-mute"}>
        {formatCount(run.totals?.unmatched_records)}
      </span>
    ),
  },
  {
    key: "exceptions",
    header: "Open exc.",
    hint: "Exceptions from this run that still need a person",
    width: "8%",
    align: "right",
    fig: true,
    value: openExceptionCount,
    render: (run) => {
      const count = openExceptionCount(run);
      if (count === null) return <span className="cu-tone-mute">—</span>;
      return (
        <span className={count > 0 ? "cu-tone-warn" : "cu-tone-mute"}>
          {formatCount(count)}
        </span>
      );
    },
  },
  {
    key: "status",
    header: "Status",
    width: "9%",
    value: (run) => run.completion_status || run.status,
    render: (run) => {
      const status = runStatus(run);
      return (
        <span className="cu-pill" data-tone={status.tone === "muted" ? undefined : status.tone} title={status.full}>
          <span className="cu-dot" aria-hidden="true" />
          {status.label}
        </span>
      );
    },
  },
];

/**
 * The only place the table primitive is named for this screen.
 *
 * Swapping `DataTable` for a TanStack Table wrapper means writing a new version
 * of this function (and of `RunsTable` in the screen) and nothing else.
 */
export function toDataTableColumns(): readonly Column<ReconRun>[] {
  return RECON_RUN_COLUMNS.map((column) => ({
    key: column.key,
    header: column.header,
    hint: column.hint,
    width: column.width,
    align: column.align,
    fig: column.fig,
    id: column.id,
    cell: (run: ReconRun) => (
      <span className={column.cellClass ? `${column.cellClass} cu-recon__cell` : "cu-recon__cell"}>
        {column.render(run)}
      </span>
    ),
  }));
}

/** Header text for the action column and its width, shared by both grids. */
export const RUN_ACTIONS_HEADER = "Actions";
