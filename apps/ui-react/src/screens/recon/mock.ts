/**
 * Synthetic reconciliation data for browser development and for the built
 * `file://` demo.
 *
 * Nothing here comes from a client document: every name, GSTIN, amount and run
 * id is invented. The screen says so on its face whenever this path is active,
 * because a CA must never mistake a demo figure for a book figure.
 *
 * The handlers deliberately re-implement the *filtering* the service does, so a
 * filter change visibly changes the runs and the KPIs in a browser. They do not
 * pretend to re-implement the matching engine; the run rows are fixed.
 */

import type {
  MockHandlers,
  ReconControlCentrePayload,
  ReconFilterOptions,
  ReconRun,
  ReconRunFilters,
  ReconRunsPayload,
} from "../../bridge";

/** Exception statuses the engine treats as still needing a person. */
const OPEN_EXCEPTION_STATUSES = ["open", "investigating", "assigned", "reopened"];

const RESOLVED_EXCEPTION_STATUSES = [
  "resolved",
  "approved",
  "timing_difference",
  "approved_adjustment",
  "closed",
];

const FILTER_OPTIONS: ReconFilterOptions = {
  clients: [
    { id: 1, name: "Kara Textiles Pvt Ltd", gstin: "29AAECK1234F1Z8" },
    { id: 2, name: "Nandi Precision Works", gstin: "29AABCN7788P1Z2" },
    { id: 3, name: "Sahyadri Foods LLP", gstin: "29AAFCS4455Q1ZL" },
  ],
  periods: [
    {
      id: 101,
      label: "Sep 2026",
      client_id: 1,
      client_name: "Kara Textiles Pvt Ltd",
      financial_year: "2026-27",
      file_count: 3,
    },
    {
      id: 102,
      label: "Aug 2026",
      client_id: 1,
      client_name: "Kara Textiles Pvt Ltd",
      financial_year: "2026-27",
      file_count: 4,
    },
    {
      id: 103,
      label: "Aug 2026",
      client_id: 2,
      client_name: "Nandi Precision Works",
      financial_year: "2026-27",
      file_count: 2,
    },
    {
      id: 104,
      label: "Jul 2026",
      client_id: 3,
      client_name: "Sahyadri Foods LLP",
      financial_year: "2026-27",
      file_count: 2,
    },
    {
      id: 105,
      label: "Feb 2026",
      client_id: 1,
      client_name: "Kara Textiles Pvt Ltd",
      financial_year: "2025-26",
      file_count: 5,
    },
  ],
  financial_years: ["2026-27", "2025-26"],
  workflows: [
    { id: "gst_2b_purchase_register", label: "GSTR-2B vs Purchase Register", group: "GST" },
    { id: "gst_2b_invoices", label: "GSTR-2B vs Purchase Invoices", group: "GST" },
    {
      id: "invoices_purchase_register",
      label: "Purchase Invoices vs Purchase Register",
      group: "Purchase",
    },
    { id: "gstr_1_sales_register", label: "GSTR-1 vs Sales Register", group: "GST" },
    { id: "bank_accounting", label: "Bank Statement vs Accounting Ledger", group: "Banking" },
    {
      id: "vendor_statement_purchase_ledger",
      label: "Vendor Statement vs Purchase Ledger",
      group: "Vendor",
    },
    { id: "gl_subledger", label: "General Ledger vs Sub-ledger", group: "GL" },
  ],
  source_files: [
    { id: 501, name: "GSTR-2B_Sep-2026.xlsx", period_id: 101 },
    { id: 502, name: "Purchase-Register_Sep-2026.xlsx", period_id: 101 },
    { id: 503, name: "GSTR-2B_Aug-2026.xlsx", period_id: 102 },
    { id: 504, name: "Purchase-Register_Aug-2026.xlsx", period_id: 102 },
    { id: 505, name: "GSTR-2B_Aug-2026_Nandi.xlsx", period_id: 103 },
    { id: 506, name: "Sales-Register_Jul-2026.xlsx", period_id: 104 },
    { id: 507, name: "GSTR-2B_Feb-2026.xlsx", period_id: 105 },
  ],
  run_statuses: ["queued", "running", "completed", "failed", "cancelled"],
  exception_statuses: [...OPEN_EXCEPTION_STATUSES, ...RESOLVED_EXCEPTION_STATUSES],
};

interface MockRun extends ReconRun {
  /** Not part of the bridge payload; used only to filter like the service. */
  mock_exception_statuses: string[];
  mock_source_file_id: number;
}

/** A run uuid has to look like one: the screen shows its first eight hex chars. */
function uuidFor(id: number): string {
  const head = ((id * 2654435761) % 0xfffffffe).toString(16).padStart(8, "0");
  return `${head}-${head.slice(0, 4)}-4${head.slice(4, 7)}-a${head.slice(1, 4)}-${head}${head.slice(0, 4)}`;
}

function run(partial: Omit<MockRun, "run_uuid" | "actor" | "ruleset_version">): MockRun {
  return {
    run_uuid: uuidFor(partial.id),
    actor: "local user",
    progress: 100,
    ruleset_version: 3,
    ...partial,
  };
}

const MOCK_RUNS: readonly MockRun[] = [
  run({
    id: 4127,
    client_id: 1,
    client_name: "Kara Textiles Pvt Ltd",
    period_id: 101,
    period_label: "Sep 2026",
    financial_year: "2026-27",
    workflow_id: "gst_2b_purchase_register",
    workflow_label: "GSTR-2B vs Purchase Register",
    status: "completed",
    completion_status: "completed_with_exceptions",
    created_at: "2026-12-09T09:41:12",
    completed_at: "2026-12-09T09:41:36",
    totals: {
      records_processed: 7412,
      matched_records: 6918,
      unmatched_records: 388,
      duplicate_records: 12,
      amount_discrepancies: 21,
      open_exceptions: 37,
      total_exceptions: 64,
      match_rate: 93.33,
    },
    exception_counts: { open: 22, investigating: 9, assigned: 6, resolved: 20, approved: 7 },
    mock_exception_statuses: ["open", "investigating", "assigned", "resolved", "approved"],
    mock_source_file_id: 501,
  }),
  run({
    id: 4126,
    client_id: 1,
    client_name: "Kara Textiles Pvt Ltd",
    period_id: 101,
    period_label: "Sep 2026",
    financial_year: "2026-27",
    workflow_id: "gstr_1_sales_register",
    workflow_label: "GSTR-1 vs Sales Register",
    status: "completed",
    completion_status: "completed",
    created_at: "2026-12-09T09:38:02",
    completed_at: "2026-12-09T09:38:19",
    totals: {
      records_processed: 3210,
      matched_records: 3210,
      unmatched_records: 0,
      duplicate_records: 0,
      amount_discrepancies: 0,
      open_exceptions: 0,
      total_exceptions: 0,
      match_rate: 100,
    },
    exception_counts: {},
    mock_exception_statuses: [],
    mock_source_file_id: 502,
  }),
  run({
    id: 4125,
    client_id: 1,
    client_name: "Kara Textiles Pvt Ltd",
    period_id: 102,
    period_label: "Aug 2026",
    financial_year: "2026-27",
    workflow_id: "gst_2b_purchase_register",
    workflow_label: "GSTR-2B vs Purchase Register",
    status: "completed",
    completion_status: "completed_with_exceptions",
    created_at: "2026-12-08T17:12:44",
    completed_at: "2026-12-08T17:13:10",
    totals: {
      records_processed: 7140,
      matched_records: 6491,
      unmatched_records: 512,
      duplicate_records: 0,
      amount_discrepancies: 18,
      open_exceptions: 44,
      total_exceptions: 58,
      match_rate: 90.91,
    },
    exception_counts: { open: 30, investigating: 14, resolved: 14 },
    mock_exception_statuses: ["open", "investigating", "resolved"],
    mock_source_file_id: 503,
  }),
  run({
    id: 4124,
    client_id: 2,
    client_name: "Nandi Precision Works",
    period_id: 103,
    period_label: "Aug 2026",
    financial_year: "2026-27",
    workflow_id: "gst_2b_invoices",
    workflow_label: "GSTR-2B vs Purchase Invoices",
    status: "completed",
    completion_status: "completed_with_exceptions",
    created_at: "2026-12-08T16:02:11",
    completed_at: "2026-12-08T16:02:48",
    totals: {
      records_processed: 2864,
      matched_records: 2501,
      unmatched_records: 301,
      duplicate_records: 4,
      amount_discrepancies: 9,
      open_exceptions: 23,
      total_exceptions: 31,
      match_rate: 87.32,
    },
    exception_counts: { open: 15, assigned: 8, approved: 8 },
    mock_exception_statuses: ["open", "assigned", "approved"],
    mock_source_file_id: 505,
  }),
  run({
    id: 4123,
    client_id: 3,
    client_name: "Sahyadri Foods LLP",
    period_id: 104,
    period_label: "Jul 2026",
    financial_year: "2026-27",
    workflow_id: "vendor_statement_purchase_ledger",
    workflow_label: "Vendor Statement vs Purchase Ledger",
    status: "completed",
    completion_status: "completed",
    created_at: "2026-12-08T11:25:36",
    completed_at: "2026-12-08T11:25:58",
    totals: {
      records_processed: 1204,
      matched_records: 1204,
      unmatched_records: 0,
      duplicate_records: 0,
      amount_discrepancies: 0,
      open_exceptions: 0,
      total_exceptions: 0,
      match_rate: 100,
    },
    exception_counts: {},
    mock_exception_statuses: [],
    mock_source_file_id: 506,
  }),
  run({
    id: 4122,
    client_id: 1,
    client_name: "Kara Textiles Pvt Ltd",
    period_id: 101,
    period_label: "Sep 2026",
    financial_year: "2026-27",
    workflow_id: "bank_accounting",
    workflow_label: "Bank Statement vs Accounting Ledger",
    status: "running",
    completion_status: "in_progress",
    created_at: "2026-12-09T10:02:19",
    progress: 62,
    totals: { records_processed: 0, matched_records: 0, unmatched_records: 0 },
    exception_counts: {},
    mock_exception_statuses: [],
    mock_source_file_id: 502,
  }),
  run({
    id: 4121,
    client_id: 2,
    client_name: "Nandi Precision Works",
    period_id: 103,
    period_label: "Aug 2026",
    financial_year: "2026-27",
    workflow_id: "gl_subledger",
    workflow_label: "General Ledger vs Sub-ledger",
    status: "failed",
    completion_status: "failed",
    created_at: "2026-12-08T15:47:03",
    completed_at: "2026-12-08T15:47:09",
    error_message: "The sub-ledger export has no account code column.",
    totals: {},
    exception_counts: {},
    mock_exception_statuses: [],
    mock_source_file_id: 505,
  }),
  run({
    id: 4120,
    client_id: 1,
    client_name: "Kara Textiles Pvt Ltd",
    period_id: 105,
    period_label: "Feb 2026",
    financial_year: "2025-26",
    workflow_id: "gst_2b_purchase_register",
    workflow_label: "GSTR-2B vs Purchase Register",
    status: "completed",
    completion_status: "completed_with_exceptions",
    created_at: "2026-12-07T18:31:50",
    completed_at: "2026-12-07T18:32:21",
    totals: {
      records_processed: 6980,
      matched_records: 6102,
      unmatched_records: 878,
      duplicate_records: 6,
      amount_discrepancies: 14,
      open_exceptions: 51,
      total_exceptions: 72,
      match_rate: 87.42,
    },
    exception_counts: { open: 33, investigating: 18, resolved: 21 },
    mock_exception_statuses: ["open", "investigating", "resolved"],
    mock_source_file_id: 507,
  }),
  run({
    id: 4119,
    client_id: 3,
    client_name: "Sahyadri Foods LLP",
    period_id: 104,
    period_label: "Jul 2026",
    financial_year: "2026-27",
    workflow_id: "invoices_purchase_register",
    workflow_label: "Purchase Invoices vs Purchase Register",
    status: "cancelled",
    completion_status: "cancelled",
    created_at: "2026-12-07T14:08:27",
    totals: {},
    exception_counts: {},
    mock_exception_statuses: [],
    mock_source_file_id: 506,
  }),
  run({
    id: 4118,
    client_id: 1,
    client_name: "Kara Textiles Pvt Ltd",
    period_id: 102,
    period_label: "Aug 2026",
    financial_year: "2026-27",
    workflow_id: "invoices_purchase_register",
    workflow_label: "Purchase Invoices vs Purchase Register",
    status: "completed",
    completion_status: "completed",
    created_at: "2026-12-07T09:14:12",
    completed_at: "2026-12-07T09:14:40",
    totals: {
      records_processed: 5320,
      matched_records: 5298,
      unmatched_records: 22,
      duplicate_records: 0,
      amount_discrepancies: 2,
      open_exceptions: 0,
      total_exceptions: 6,
      match_rate: 99.59,
    },
    exception_counts: { resolved: 6 },
    mock_exception_statuses: ["resolved"],
    mock_source_file_id: 504,
  }),
];

function countOpenExceptions(exceptionCounts: Record<string, number> | undefined): number {
  let total = 0;
  for (const [status, count] of Object.entries(exceptionCounts ?? {})) {
    if (!RESOLVED_EXCEPTION_STATUSES.includes(status)) total += Number(count) || 0;
  }
  return total;
}

function text(value: string | number | undefined): string {
  return value === undefined || value === null ? "" : String(value);
}

function filterRuns(filters: ReconRunFilters): MockRun[] {
  return MOCK_RUNS.filter((item) => {
    if (text(filters.client_id) && text(filters.client_id) !== text(item.client_id)) return false;
    if (text(filters.period_id) && text(filters.period_id) !== text(item.period_id)) return false;
    if (filters.financial_year && filters.financial_year !== item.financial_year) return false;
    if (filters.workflow_id && filters.workflow_id !== item.workflow_id) return false;
    if (text(filters.source_file_id) && text(filters.source_file_id) !== text(item.mock_source_file_id))
      return false;
    if (filters.run_status && filters.run_status !== item.status) return false;
    if (filters.exception_status && !item.mock_exception_statuses.includes(filters.exception_status))
      return false;
    return true;
  });
}

/** Mirrors `control_centre`: latest completed run per period and workflow. */
function metricsFor(runs: readonly MockRun[]) {
  const latest = new Map<string, MockRun>();
  for (const item of runs) {
    if (item.status !== "completed") continue;
    const key = `${item.period_id}|${item.workflow_id}`;
    if (!latest.has(key)) latest.set(key, item);
  }

  const totals = {
    total_runs: runs.length,
    records_processed: 0,
    matched_records: 0,
    unmatched_records: 0,
    requires_investigation: 0,
    duplicate_records: 0,
    amount_discrepancies: 0,
    match_rate: 0,
    mixed_currencies: false,
    total_currency: "INR",
    open_exceptions: 0,
    unresolved_exception_value: 0,
    completion_counts: {} as Record<string, number>,
  };

  for (const item of runs) {
    const key = item.completion_status || item.status;
    totals.completion_counts[key] = (totals.completion_counts[key] ?? 0) + 1;
  }

  for (const item of latest.values()) {
    const runTotals = item.totals ?? {};
    totals.records_processed += Number(runTotals.records_processed ?? 0);
    totals.matched_records += Number(runTotals.matched_records ?? 0);
    totals.unmatched_records += Number(runTotals.unmatched_records ?? 0);
    totals.duplicate_records += Number(runTotals.duplicate_records ?? 0);
    totals.amount_discrepancies += Number(runTotals.amount_discrepancies ?? 0);
    totals.requires_investigation += countOpenExceptions(item.exception_counts);
  }

  totals.open_exceptions = totals.requires_investigation;
  totals.match_rate = totals.records_processed
    ? Math.round((totals.matched_records / totals.records_processed) * 10000) / 100
    : 0;

  return totals;
}

function centrePayload(filters: ReconRunFilters): ReconControlCentrePayload {
  const matched = filterRuns(filters);
  return {
    generated_at: new Date().toISOString(),
    metrics: metricsFor(matched),
    recent_runs: matched.slice(0, 12).map(stripMock),
    outstanding_exceptions: [],
    exception_categories: [],
    filters: FILTER_OPTIONS,
  };
}

function runsPayload(filters: ReconRunFilters): ReconRunsPayload {
  const matched = filterRuns(filters);
  return {
    runs: matched.map(stripMock),
    total: matched.length,
    page: 1,
    page_size: 50,
    pages: 1,
  };
}

/** Drops the mock-only fields so the payload matches the real bridge exactly. */
function stripMock(item: MockRun): ReconRun {
  const { mock_exception_statuses: _statuses, mock_source_file_id: _file, ...rest } = item;
  return rest;
}

export type DemoState = "ready" | "empty" | "slow" | "error" | "envelope";

export interface MockOptions {
  state?: DemoState;
}

function pythonError(name: string, message: string): Error {
  const error = new Error(message);
  error.name = name;
  return error;
}

const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * The handlers a browser gets when no desktop shell is attached. They return
 * the same envelope shapes the real `DesktopApi` returns, including its two
 * failure modes, so the screen's code path is identical in both.
 */
export function buildMockHandlers(options: MockOptions = {}): MockHandlers {
  const state = options.state ?? "ready";

  const guard = async () => {
    if (state === "slow") await delay(1400);
    if (state === "error") {
      throw pythonError(
        "RuntimeError",
        "the reconciliation database is locked by another process.",
      );
    }
  };

  return {
    get_recon_control_centre: async (filters?: unknown) => {
      await guard();
      if (state === "envelope") {
        return { ok: false, error: "Could not load the reconciliation control centre." };
      }
      if (state === "empty") {
        return {
          ok: true,
          generated_at: new Date().toISOString(),
          metrics: metricsFor([]),
          recent_runs: [],
          outstanding_exceptions: [],
          exception_categories: [],
          filters: FILTER_OPTIONS,
        };
      }
      return { ok: true, ...centrePayload((filters ?? {}) as ReconRunFilters) };
    },
    list_recon_runs: async (filters?: unknown) => {
      await guard();
      if (state === "envelope") {
        return { ok: false, error: "Could not load reconciliation history." };
      }
      if (state === "empty") {
        return { ok: true, runs: [], total: 0, page: 1, page_size: 50, pages: 1 };
      }
      return { ok: true, ...runsPayload((filters ?? {}) as ReconRunFilters) };
    },
    export_recon_run: async (runId: unknown) => {
      await guard();
      return {
        ok: true,
        export: {
          xlsx: `C:\\Users\\Public\\Documents\\CA Unpacker\\exports\\Reconciliation-run-${String(runId)}.xlsx`,
        },
      };
    },
  };
}
