import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  BridgeCallError,
  BridgeUnavailableError,
  connectBridge,
  whenBridgeReady,
  type BridgeConnection,
  type BridgeMode,
  type MockHandlers,
  type ReconControlCentreMetrics,
  type ReconControlCentrePayload,
  type ReconExportPayload,
  type ReconRun,
  type ReconRunFilters,
  type ReconRunsPayload,
} from "../../bridge";
import { DataTable, type Column } from "../../components/DataTable";
import { StatCard, StatRow } from "../../components/StatCard";
import { StateBlock } from "../../components/StateBlock";
import { IconAlert } from "../../components/icons";
import { formatCount, formatDateTime, formatPercent } from "../../format";
import { FilterSelect, type SelectOption } from "./FilterSelect";
import {
  RUN_ACTIONS_HEADER,
  RUN_ACTIONS_WIDTH,
  RUN_STATUS,
  RUN_TABLE_MIN_WIDTH,
  shortRunId,
  toDataTableColumns,
} from "./columns";
import { buildMockHandlers, type DemoState } from "./mock";

/* ---------------------------------------------------------------------------
   Browser demo switches. In the desktop app the real bridge is present and
   none of this is reached; the query parameters exist so the built `file://`
   demo can show the loading, empty and failure states on demand.
   ------------------------------------------------------------------------- */

const PARAMS =
  typeof window === "undefined"
    ? new URLSearchParams()
    : new URLSearchParams(window.location.search);

/**
 * Mock data is enabled *only* by a demo page that sets this flag before the
 * bundle runs. The real pane never sets it, which is what guarantees synthetic
 * figures can never appear in the desktop app if the shell is slow to attach.
 */
const DEMO = typeof window !== "undefined" && window.__CA_REACT_DEMO__ === true;

const DEMO_STATES: readonly DemoState[] = ["ready", "empty", "slow", "error", "envelope"];

function demoState(): DemoState {
  const value = PARAMS.get("state");
  return (DEMO_STATES as readonly string[]).includes(value ?? "")
    ? (value as DemoState)
    : "ready";
}

/** `?bridge=none` proves the screen with no shell and no mock at all. */
const MOCK: MockHandlers | false =
  DEMO && PARAMS.get("bridge") !== "none" ? buildMockHandlers({ state: demoState() }) : false;

/** In the app, wait the full boot allowance; in the demo there is nothing to wait for. */
const BRIDGE_TIMEOUT_MS = DEMO ? 300 : 10_000;

type ThemeChoice = "auto" | "light" | "dark";

function forcedTheme(): ThemeChoice {
  const value = PARAMS.get("theme");
  return value === "light" || value === "dark" ? value : "auto";
}

/* ---------------------------------------------------------------------------
   Filter state
   ------------------------------------------------------------------------- */

const FILTER_KEYS = [
  "client_id",
  "financial_year",
  "period_id",
  "workflow_id",
  "source_file_id",
  "run_status",
  "exception_status",
] as const;

type FilterKey = (typeof FILTER_KEYS)[number];

const EMPTY_FILTERS: Record<FilterKey, string> = {
  client_id: "",
  financial_year: "",
  period_id: "",
  workflow_id: "",
  source_file_id: "",
  run_status: "",
  exception_status: "",
};

const FILTER_LABELS: Record<FilterKey, string> = {
  client_id: "Client",
  financial_year: "Financial year",
  period_id: "Period",
  workflow_id: "Type",
  source_file_id: "Source document",
  run_status: "Run status",
  exception_status: "Exception status",
};

function hasAnyFilter(filters: ReconRunFilters): boolean {
  return FILTER_KEYS.some((key) => {
    const value = filters[key];
    return value !== "" && value !== undefined && value !== null;
  });
}

function labelize(value: string): string {
  if (!value) return "—";
  return value.replace(/_/g, " ").replace(/^./, (letter) => letter.toUpperCase());
}

function statusLabel(value: string): string {
  return RUN_STATUS[value]?.full ?? labelize(value);
}

/** A readable message for either failure path the adapter can produce. */
function describeFailure(rejection: unknown): string {
  if (rejection instanceof BridgeCallError) {
    if (rejection.code === "service-error") {
      return `The desktop service reported a failure. ${rejection.message}`;
    }
    return rejection.message;
  }
  if (rejection instanceof BridgeUnavailableError) return rejection.message;
  if (rejection instanceof Error) return rejection.message;
  return String(rejection);
}

function basename(path: string): string {
  const parts = path.split(/[\\/]/);
  return parts[parts.length - 1] || path;
}

/* ---------------------------------------------------------------------------
   The runs table
   ---------------------------------------------------------------------------
   The single place this screen names a grid. `DataTable` is used here and
   nowhere else; the columns arrive already adapted from `columns.tsx`, and no
   cell in this component knows which primitive is drawing it. Replacing the
   grid (with TanStack Table, when the evaluation lands) means rewriting this
   one function against the same props.
   ------------------------------------------------------------------------- */

interface RunsTableProps {
  rows: readonly ReconRun[];
  columns: readonly Column<ReconRun>[];
  loading: boolean;
  empty: ReactNode;
  footer: ReactNode;
  actions: (run: ReconRun) => ReactNode;
}

function RunsTable({ rows, columns, loading, empty, footer, actions }: RunsTableProps) {
  return (
    <DataTable<ReconRun>
      caption="Reconciliation runs in the current scope"
      columns={columns}
      rows={rows}
      rowKey={(run) => String(run.id)}
      actions={actions}
      actionsHeader={RUN_ACTIONS_HEADER}
      actionsWidth={RUN_ACTIONS_WIDTH}
      minWidth={RUN_TABLE_MIN_WIDTH}
      maxHeight={310}
      loading={loading}
      loadingRows={7}
      empty={empty}
      footer={footer}
    />
  );
}

/* ---------------------------------------------------------------------------
   KPI cards
   ------------------------------------------------------------------------- */

interface Kpi {
  label: string;
  value: string;
  meta: string;
  tone: "neutral" | "ok" | "warn" | "bad";
  title: string;
}

function kpis(metrics: ReconControlCentreMetrics): Kpi[] {
  const rate = Number(metrics.match_rate || 0);
  return [
    {
      label: "Reconciliation runs",
      value: formatCount(metrics.total_runs),
      meta: "persisted runs in this scope",
      tone: "neutral",
      title: `${formatCount(metrics.total_runs)} runs match the current filters`,
    },
    {
      label: "Records processed",
      value: formatCount(metrics.records_processed),
      meta: "latest run per period and type",
      tone: "neutral",
      title: `${formatCount(metrics.records_processed)} rows read from both sources`,
    },
    {
      label: "Matched",
      value: formatCount(metrics.matched_records),
      meta: "exact, strong and reviewed",
      tone: metrics.matched_records > 0 ? "ok" : "neutral",
      title: `${formatCount(metrics.matched_records)} records tied out`,
    },
    {
      label: "Unmatched",
      value: formatCount(metrics.unmatched_records),
      meta: "still visible, never discarded",
      tone: metrics.unmatched_records > 0 ? "bad" : "neutral",
      title: `${formatCount(metrics.unmatched_records)} records with no counterpart`,
    },
    {
      label: "Requires investigation",
      value: formatCount(metrics.requires_investigation),
      meta: "open exception positions",
      tone: metrics.requires_investigation > 0 ? "warn" : "neutral",
      title: `${formatCount(metrics.requires_investigation)} exceptions still need a person`,
    },
    {
      label: "Duplicate records",
      value: formatCount(metrics.duplicate_records),
      meta: metrics.duplicate_records > 0 ? "identical copies in the source" : "none found",
      tone: metrics.duplicate_records > 0 ? "bad" : "neutral",
      title: `${formatCount(metrics.duplicate_records)} duplicate records`,
    },
    {
      label: "Amount discrepancies",
      value: formatCount(metrics.amount_discrepancies),
      meta: "amount and part-payment exceptions",
      tone: metrics.amount_discrepancies > 0 ? "warn" : "neutral",
      title: `${formatCount(metrics.amount_discrepancies)} amount exceptions`,
    },
    {
      label: "Match rate",
      value: formatPercent(rate, 1),
      meta: "matched ÷ processed",
      tone: rate >= 80 ? "ok" : rate > 0 ? "warn" : "neutral",
      title: `${formatPercent(rate, 2)} of processed records matched`,
    },
  ];
}

/**
 * The KPI box while the first read is in flight. It reuses the stat card's own
 * classes so the eight cards that replace it land in exactly the same boxes —
 * the screen does not jump when data arrives.
 */
function StatSkeleton({ label }: { label: string }) {
  return (
    <article className="cu-stat cu-recon__stat-skeleton" aria-hidden="true">
      <p className="cu-stat__label">
        <span className="cu-stat__mark" />
        {label}
      </p>
      <p className="cu-stat__figure">
        <span className="cu-skeleton__bar cu-skeleton__bar--figure" />
      </p>
      <div className="cu-stat__foot">
        <span className="cu-skeleton__bar cu-skeleton__bar--row" />
      </div>
    </article>
  );
}

const SKELETON_LABELS = [
  "Reconciliation runs",
  "Records processed",
  "Matched",
  "Unmatched",
  "Requires investigation",
  "Duplicate records",
  "Amount discrepancies",
  "Match rate",
];

/* ---------------------------------------------------------------------------
   The screen
   ------------------------------------------------------------------------- */

type Phase = "loading" | "ready" | "error";

interface Failure {
  title: string;
  body: string;
}

interface Notice {
  tone: "ok" | "bad" | "neutral";
  text: string;
}

export interface ReconControlCentreProps {
  /**
   * Called when a run action needs the workbench. Default implementation emits
   * `ca:recon-run` on `window`; the shell (or the future workbench pane) claims
   * it by calling `preventDefault()`. Unclaimed requests are reported on screen
   * rather than silently doing nothing.
   */
  onRunAction?: (action: "open" | "audit", run: ReconRun) => boolean;
}

export function ReconControlCentre({ onRunAction }: ReconControlCentreProps) {
  const [theme] = useState<ThemeChoice>(forcedTheme);
  const [connection, setConnection] = useState<BridgeConnection | null>(null);
  const [mode, setMode] = useState<BridgeMode | null>(null);
  const [filters, setFilters] = useState<ReconRunFilters>(EMPTY_FILTERS);
  const [page, setPage] = useState(1);
  const [phase, setPhase] = useState<Phase>("loading");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [centre, setCentre] = useState<ReconControlCentrePayload | null>(null);
  const [runs, setRuns] = useState<ReconRunsPayload | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [exportingId, setExportingId] = useState<number | null>(null);
  const [attempt, setAttempt] = useState(0);

  const sequence = useRef(0);
  const bootstrapped = useRef(false);

  /* ---- connect ---------------------------------------------------------- */

  useEffect(() => {
    let alive = true;
    void connectBridge({ timeoutMs: BRIDGE_TIMEOUT_MS, mock: MOCK }).then((connected) => {
      if (!alive) return;
      setConnection(connected);
      setMode(connected.mode);
    });
    return () => {
      alive = false;
    };
  }, []);

  /**
   * A shell can attach after the boot allowance (a slow machine, an antivirus
   * scan). Without this the screen would sit on "needs the desktop app" until
   * the page was reloaded; `whenBridgeReady` fires when the api finally appears.
   */
  useEffect(() => {
    if (mode !== "absent") return;
    return whenBridgeReady(() => {
      void connectBridge({ timeoutMs: BRIDGE_TIMEOUT_MS, mock: MOCK }).then((connected) => {
        setConnection(connected);
        setMode(connected.mode);
      });
    });
  }, [mode]);

  /* ---- load ------------------------------------------------------------- */

  useEffect(() => {
    if (!connection || connection.mode === "absent") return;

    const seq = ++sequence.current;
    setBusy(true);

    void (async () => {
      try {
        const [nextCentre, nextRuns] = await Promise.all([
          connection.call<ReconControlCentrePayload>("get_recon_control_centre", filters),
          connection.call<ReconRunsPayload>("list_recon_runs", { ...filters, page, page_size: 50 }),
        ]);
        if (seq !== sequence.current) return;

        // First read only: narrow the screen to the newest run's client and
        // period, so the header names whose books are on screen instead of
        // showing every client's figures under a generic title. This is the
        // defect the legacy screen has.
        const latest = (nextCentre.recent_runs ?? []).find((run) => run.period_id);
        if (!bootstrapped.current && !hasAnyFilter(filters) && latest) {
          bootstrapped.current = true;
          setFilters((current) => ({
            ...current,
            client_id: latest.client_id ? String(latest.client_id) : "",
            period_id: String(latest.period_id),
          }));
          return; // the effect runs again with the narrowed scope
        }
        bootstrapped.current = true;

        setCentre(nextCentre);
        setRuns(nextRuns);
        setFailure(null);
        setPhase("ready");
      } catch (rejection) {
        if (seq !== sequence.current) return;
        setCentre(null);
        setRuns(null);
        setFailure({
          title: "Could not load the reconciliation position",
          body: describeFailure(rejection),
        });
        setPhase("error");
      } finally {
        if (seq === sequence.current) setBusy(false);
      }
    })();
  }, [connection, filters, page, attempt]);

  /* ---- derived ---------------------------------------------------------- */

  const options = centre?.filters;
  const metrics = centre?.metrics;
  const loading = phase === "loading";
  const absent = mode === "absent";

  const clientOptions = useMemo<SelectOption[]>(
    () => [
      { value: "", label: "All clients" },
      ...(options?.clients ?? []).map((client) => ({
        value: String(client.id),
        label: client.name,
      })),
    ],
    [options],
  );

  const periodOptions = useMemo<SelectOption[]>(() => {
    const periods = (options?.periods ?? []).filter(
      (period) =>
        !filters.client_id || String(period.client_id) === String(filters.client_id),
    );
    return [
      { value: "", label: "All periods" },
      ...periods.map((period) => ({
        value: String(period.id),
        label:
          `${period.label} · ${period.client_name}` +
          (period.file_count === 0 ? " · no documents" : ""),
      })),
    ];
  }, [options, filters.client_id]);

  const fyOptions = useMemo<SelectOption[]>(
    () => [
      { value: "", label: "All financial years" },
      ...(options?.financial_years ?? []).map((year) => ({
        value: year,
        label: `FY ${year}`,
      })),
    ],
    [options],
  );

  const typeOptions = useMemo<SelectOption[]>(
    () => [
      { value: "", label: "All reconciliation types" },
      ...(options?.workflows ?? []).map((workflow) => ({
        value: workflow.id,
        label: workflow.label,
      })),
    ],
    [options],
  );

  const sourceOptions = useMemo<SelectOption[]>(() => {
    const files = (options?.source_files ?? []).filter(
      (file) =>
        !filters.period_id || !file.period_id || String(file.period_id) === String(filters.period_id),
    );
    return [
      { value: "", label: "All source documents" },
      ...files.map((file) => ({ value: String(file.id), label: file.name })),
    ];
  }, [options, filters.period_id]);

  const runStatusOptions = useMemo<SelectOption[]>(
    () => [
      { value: "", label: "All run statuses" },
      ...(options?.run_statuses ?? []).map((value) => ({
        value,
        label: statusLabel(value),
      })),
    ],
    [options],
  );

  const exceptionStatusOptions = useMemo<SelectOption[]>(
    () => [
      { value: "", label: "Any exception status" },
      ...(options?.exception_statuses ?? []).map((value) => ({
        value,
        label: labelize(value),
      })),
    ],
    [options],
  );

  const applied = useMemo(() => {
    const lookup = (list: readonly SelectOption[], value: string): string =>
      list.find((option) => option.value === value)?.label ?? value;
    const entries: Array<{ key: keyof typeof EMPTY_FILTERS; valueLabel: string }> = [];
    const lists: Record<string, readonly SelectOption[]> = {
      client_id: clientOptions,
      financial_year: fyOptions,
      period_id: periodOptions,
      workflow_id: typeOptions,
      source_file_id: sourceOptions,
      run_status: runStatusOptions,
      exception_status: exceptionStatusOptions,
    };
    for (const key of Object.keys(EMPTY_FILTERS) as Array<keyof typeof EMPTY_FILTERS>) {
      const value = filters[key];
      if (value === "" || value === undefined || value === null) continue;
      const asText = String(value);
      entries.push({
        key,
        valueLabel: lookup(lists[key] ?? [], asText),
      });
    }
    return entries;
  }, [
    filters,
    clientOptions,
    fyOptions,
    periodOptions,
    typeOptions,
    sourceOptions,
    runStatusOptions,
    exceptionStatusOptions,
  ]);

  const selectedPeriod = useMemo(
    () =>
      (options?.periods ?? []).find(
        (period) => String(period.id) === String(filters.period_id ?? ""),
      ),
    [options, filters.period_id],
  );

  const selectedClient = useMemo(
    () =>
      (options?.clients ?? []).find(
        (client) => String(client.id) === String(filters.client_id ?? ""),
      ),
    [options, filters.client_id],
  );

  const clientName =
    selectedClient?.name ??
    (selectedPeriod ? selectedPeriod.client_name : "All clients");
  const allClients = !filters.client_id && !selectedPeriod;
  const periodName = selectedPeriod?.label ?? "All periods";
  const typeName =
    (options?.workflows ?? []).find((workflow) => workflow.id === filters.workflow_id)?.label ??
    "All reconciliation types";
  const financialYear =
    filters.financial_year || selectedPeriod?.financial_year || "All years";

  const totalRuns = runs?.total ?? 0;
  const pages = runs?.pages ?? 1;
  const currentPage = runs?.page ?? page;

  /* ---- actions ---------------------------------------------------------- */

  const updateFilter = useCallback(
    (key: keyof typeof EMPTY_FILTERS, value: string) => {
      setFilters((current) => {
        const next = { ...current, [key]: value };
        // A period belongs to one client; changing the client must not leave a
        // period from the previous client applied.
        if (key === "client_id" && String(current.client_id) !== value) next.period_id = "";
        return next;
      });
      setPage(1);
      setNotice(null);
    },
    [],
  );

  const clearFilters = useCallback(() => {
    setFilters({ ...EMPTY_FILTERS });
    setPage(1);
    setNotice(null);
  }, []);

  const retry = useCallback(() => {
    setFailure(null);
    // A refresh with figures already on screen keeps them and only shows the
    // "Updating…" marker; there is no reason to blank a CA's position.
    if (!centre) setPhase("loading");
    setAttempt((value) => value + 1);
  }, [centre]);

  const exposeRun = useCallback(
    (action: "open" | "audit", run: ReconRun): boolean => {
      if (onRunAction) return onRunAction(action, run);
      // A CustomEvent is the integration seam: the shell can listen and open
      // its own workbench without this screen importing legacy code.
      const event = new CustomEvent("ca:recon-run", {
        detail: { action, runId: run.id, runUuid: run.run_uuid },
        cancelable: true,
      });
      return !window.dispatchEvent(event);
    },
    [onRunAction],
  );

  const handleRunAction = useCallback(
    (action: "open" | "audit", run: ReconRun) => {
      const id = shortRunId(run);
      if (!exposeRun(action, run)) {
        setNotice({
          tone: "neutral",
          text:
            action === "audit"
              ? `The audit trail for run ${id} lives in the run workbench, which is a separate screen and is not converted yet. Nothing changed here.`
              : `Run ${id} is ready to open. The run workbench is a separate screen and is not converted yet, so nothing changed here.`,
        });
        return;
      }
      setNotice({
        tone: "ok",
        text:
          action === "audit"
            ? `Audit trail for run ${id} requested from the workbench.`
            : `Run ${id} sent to the workbench.`,
      });
    },
    [exposeRun],
  );

  const handleExport = useCallback(
    async (run: ReconRun) => {
      if (!connection) return;
      setExportingId(run.id);
      setNotice(null);
      try {
        const result = await connection.call<ReconExportPayload>("export_recon_run", run.id);
        const path = result?.export?.xlsx ?? "";
        setNotice({
          tone: "ok",
          text: path
            ? `Export written: ${basename(path)}`
            : `Export written for run ${shortRunId(run)}.`,
        });
      } catch (rejection) {
        setNotice({
          tone: "bad",
          text: `The export did not run. ${describeFailure(rejection)}`,
        });
      } finally {
        setExportingId(null);
      }
    },
    [connection],
  );

  /* ---- render ----------------------------------------------------------- */

  const rootTheme = theme === "auto" ? undefined : theme;
  const modePill =
    mode === "ready"
      ? { tone: "ok" as const, text: "Desktop service connected" }
      : mode === "mock"
        ? { tone: "warn" as const, text: "Mock data — desktop service not attached" }
        : mode === "absent"
          ? { tone: "warn" as const, text: "No desktop service" }
          : { tone: "neutral" as const, text: "Connecting to the desktop service…" };

  const runsColumns = useMemo(() => toDataTableColumns(), []);

  const emptyBlock = (
    <StateBlock
      variant="empty"
      title={
        applied.length > 0
          ? "No runs match these filters"
          : "No reconciliation has been run yet"
      }
      body={
        applied.length > 0
          ? "Nothing in this scope has a persisted run. Clear the filters to see the rest of the practice."
          : "Process the source documents for a period, then run a reconciliation. Every run is saved with a snapshot of the rules and the values it read."
      }
      actions={
        applied.length > 0 ? (
          <button type="button" className="cu-btn" onClick={clearFilters}>
            Clear filters
          </button>
        ) : undefined
      }
    />
  );

  return (
    <div
      className="cu-root cu-recon"
      data-cu-theme={rootTheme}
      data-bridge-mode={mode ?? "connecting"}
      data-state={phase}
    >
      <div className="cu-screen">
        <header className="cu-screen__head">
          <div className="cu-screen__titles">
            <p className="cu-kicker">Practice / Reconciliation</p>
            <h1 className="cu-title">Reconciliation control centre</h1>
            <p className="cu-lede">
              Which runs exist, what they matched and what still needs a person. Every
              figure below is limited to the client, period and type named in the scope
              strip.
            </p>
          </div>
          <div className="cu-recon__head-actions">
            <span className="cu-pill" data-tone={modePill.tone}>
              <span
                className="cu-dot"
                data-live={!absent && (mode === null || loading) ? "true" : undefined}
                aria-hidden="true"
              />
              {modePill.text}
            </span>
            {!absent && (
              <button
                type="button"
                className="cu-btn"
                onClick={retry}
                disabled={loading || busy}
                aria-label="Refresh the reconciliation figures"
              >
                Refresh
              </button>
            )}
          </div>
        </header>

        {mode === "mock" && (
          <div className="cu-recon__mock" role="note">
            <span className="cu-pill" data-tone="warn">
              Mock data
            </span>
            <p>
              This page is running in a browser, so the desktop service is not attached.
              Every client, amount and run shown here is synthetic sample data — not a
              client&rsquo;s books.
            </p>
          </div>
        )}

        {absent ? (
          <StateBlock
            variant="unavailable"
            title="This screen needs the desktop app"
            body="The reconciliation service is not attached to this page, so no figures can be read. Open the desktop app to use the control centre."
          />
        ) : phase === "error" && failure ? (
          <StateBlock
            variant="error"
            title={failure.title}
            body={failure.body}
            actions={
              <>
                <button type="button" className="cu-btn cu-btn--primary" onClick={retry}>
                  Try again
                </button>
                {applied.length > 0 && (
                  <button type="button" className="cu-btn" onClick={clearFilters}>
                    Clear filters
                  </button>
                )}
              </>
            }
          />
        ) : (
          <>
            {/* ---- scope strip ------------------------------------------- */}
            <section className="cu-scope" aria-labelledby="recon-scope-title">
              <div className="cu-scope__head">
                <h2 className="cu-scope__title" id="recon-scope-title">
                  Scope
                </h2>
                <span
                  className="cu-pill"
                  data-tone={applied.length > 0 ? "accent" : "warn"}
                >
                  {applied.length > 0
                    ? `${applied.length} filter${applied.length === 1 ? "" : "s"} applied`
                    : "All clients, all years"}
                </span>
                {busy && !loading && (
                  <span className="cu-scope__busy" role="status">
                    Updating…
                  </span>
                )}
              </div>
              <dl className="cu-scope__grid">
                <div
                  className="cu-scope__item"
                  data-emphasis={(allClients && totalRuns > 0) || undefined}
                >
                  <dt>Client</dt>
                  <dd title={clientName}>{loading ? "Reading scope…" : clientName}</dd>
                </div>
                <div className="cu-scope__item">
                  <dt>Period</dt>
                  <dd title={periodName}>{loading ? "—" : periodName}</dd>
                </div>
                <div className="cu-scope__item">
                  <dt>Reconciliation type</dt>
                  <dd title={typeName}>{loading ? "—" : typeName}</dd>
                </div>
                <div className="cu-scope__item">
                  <dt>Financial year</dt>
                  <dd title={financialYear}>
                    {loading
                      ? "—"
                      : financialYear === "All years"
                        ? "All years"
                        : `FY ${financialYear}`}
                  </dd>
                </div>
              </dl>
              {allClients && totalRuns > 0 && (
                <p className="cu-scope__warn">
                  <IconAlert size={14} />
                  These figures combine every client. Choose one client to see a single
                  set of books.
                </p>
              )}
            </section>

            {/* ---- filter bar -------------------------------------------- */}
            <section className="cu-filterbar" aria-labelledby="recon-filters-title">
              <div className="cu-filterbar__head">
                <div className="cu-filterbar__title">
                  <h2 id="recon-filters-title">Filters</h2>
                  <p className="cu-filterbar__state">
                    {applied.length === 0
                      ? "No filters applied — every client, period and type is included."
                      : "Narrowed view. Remove a chip below to widen it."}
                  </p>
                </div>
                <button
                  type="button"
                  className="cu-btn"
                  onClick={clearFilters}
                  disabled={applied.length === 0}
                >
                  Clear all filters
                </button>
              </div>

              <div className="cu-filterbar__grid">
                <FilterSelect
                  id="recon-filter-client"
                  label="Client"
                  value={String(filters.client_id ?? "")}
                  options={clientOptions}
                  onChange={(value) => updateFilter("client_id", value)}
                />
                <FilterSelect
                  id="recon-filter-fy"
                  label="Financial year"
                  value={String(filters.financial_year ?? "")}
                  options={fyOptions}
                  onChange={(value) => updateFilter("financial_year", value)}
                />
                <FilterSelect
                  id="recon-filter-period"
                  label="Period"
                  value={String(filters.period_id ?? "")}
                  options={periodOptions}
                  onChange={(value) => updateFilter("period_id", value)}
                />
                <FilterSelect
                  id="recon-filter-type"
                  label="Reconciliation type"
                  value={String(filters.workflow_id ?? "")}
                  options={typeOptions}
                  onChange={(value) => updateFilter("workflow_id", value)}
                />
                <FilterSelect
                  id="recon-filter-source"
                  label="Source document"
                  value={String(filters.source_file_id ?? "")}
                  options={sourceOptions}
                  onChange={(value) => updateFilter("source_file_id", value)}
                />
                <FilterSelect
                  id="recon-filter-run-status"
                  label="Run status"
                  value={String(filters.run_status ?? "")}
                  options={runStatusOptions}
                  onChange={(value) => updateFilter("run_status", value)}
                />
                <FilterSelect
                  id="recon-filter-exception-status"
                  label="Exception status"
                  value={String(filters.exception_status ?? "")}
                  options={exceptionStatusOptions}
                  onChange={(value) => updateFilter("exception_status", value)}
                />
              </div>

              {applied.length > 0 && (
                <div className="cu-filterbar__applied">
                  <span className="cu-filterbar__applied-label">Applied</span>
                  <ul className="cu-chips">
                    {applied.map((entry) => (
                      <li key={entry.key}>
                        <button
                          type="button"
                          className="cu-chip"
                          onClick={() => updateFilter(entry.key, "")}
                          aria-label={`Remove filter: ${FILTER_LABELS[entry.key]} is ${entry.valueLabel}`}
                        >
                          <span className="cu-chip__key">{FILTER_LABELS[entry.key]}</span>
                          <span className="cu-chip__value">{entry.valueLabel}</span>
                          <span className="cu-chip__x" aria-hidden="true">
                            ×
                          </span>
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </section>

            {/* ---- KPI cards --------------------------------------------- */}
            <section aria-labelledby="recon-position-title" aria-busy={loading || undefined}>
              <div className="cu-section__head">
                <h2 className="cu-section__title" id="recon-position-title">
                  Position
                </h2>
                <p className="cu-section__note">
                  {loading
                    ? "Reading the latest run from this PC…"
                    : metrics
                      ? `Latest completed run per period and type · updated ${formatDateTime(centre?.generated_at)}`
                      : "No figures yet"}
                </p>
              </div>
              <div className="cu-recon__kpis">
                <StatRow label="Reconciliation position for the current scope">
                  {loading || !metrics
                    ? SKELETON_LABELS.map((label) => <StatSkeleton key={label} label={label} />)
                    : kpis(metrics).map((card) => (
                        <StatCard
                          key={card.label}
                          label={card.label}
                          value={card.value}
                          meta={card.meta}
                          tone={card.tone}
                          title={card.title}
                        />
                      ))}
                </StatRow>
                {loading && <span className="cu-visually-hidden">Loading the reconciliation position</span>}
              </div>
            </section>

            {/* ---- runs table -------------------------------------------- */}
            <section aria-labelledby="recon-runs-title" aria-busy={loading || undefined}>
              <div className="cu-section__head">
                <h2 className="cu-section__title" id="recon-runs-title">
                  Reconciliation runs
                </h2>
                <p className="cu-section__note">
                  {loading
                    ? "Reading run history…"
                    : totalRuns === 0
                      ? "No runs in this scope"
                      : `${formatCount(totalRuns)} run${totalRuns === 1 ? "" : "s"} in scope · newest first`}
                </p>
              </div>

              <RunsTable
                rows={runs?.runs ?? []}
                columns={runsColumns}
                loading={loading}
                empty={emptyBlock}
                actions={(run) => (
                  <>
                    <button
                      type="button"
                      className="cu-btn cu-btn--ghost cu-recon__act"
                      onClick={() => handleRunAction("open", run)}
                      aria-label={`Open run ${shortRunId(run)}`}
                      title={`Open run ${shortRunId(run)}`}
                    >
                      Open
                    </button>
                    <button
                      type="button"
                      className="cu-btn cu-btn--ghost cu-recon__act"
                      onClick={() => handleRunAction("audit", run)}
                      aria-label={`Audit trail for run ${shortRunId(run)}`}
                      title={`Audit trail for run ${shortRunId(run)}`}
                    >
                      Audit
                    </button>
                    <button
                      type="button"
                      className="cu-btn cu-btn--ghost cu-recon__act"
                      onClick={() => void handleExport(run)}
                      disabled={exportingId === run.id}
                      aria-busy={exportingId === run.id || undefined}
                      aria-label={`Export run ${shortRunId(run)} to Excel`}
                      title={`Export run ${shortRunId(run)} to Excel`}
                    >
                      Export
                    </button>
                  </>
                )}
                footer={
                  loading ? (
                    <span>Reading run history from this PC…</span>
                  ) : (
                    <>
                      <span>
                        Showing <strong>{formatCount((runs?.runs ?? []).length)}</strong> of{" "}
                        <strong>{formatCount(totalRuns)}</strong> runs
                        {runs?.runs?.[0] ? (
                          <>
                            {" "}
                            · newest {formatDateTime(runs.runs[0].created_at)}
                          </>
                        ) : null}
                      </span>
                      <span className="cu-recon__pager">
                        <button
                          type="button"
                          className="cu-btn cu-btn--ghost cu-recon__act"
                          onClick={() => setPage((value) => Math.max(1, value - 1))}
                          disabled={currentPage <= 1}
                        >
                          Previous
                        </button>
                        <span className="cu-recon__page">
                          Page {currentPage} of {pages}
                        </span>
                        <button
                          type="button"
                          className="cu-btn cu-btn--ghost cu-recon__act"
                          onClick={() => setPage((value) => Math.min(pages, value + 1))}
                          disabled={currentPage >= pages}
                        >
                          Next
                        </button>
                      </span>
                    </>
                  )
                }
              />

              {notice && (
                <p className="cu-recon__notice" data-tone={notice.tone} role="status" aria-live="polite">
                  {notice.text}
                </p>
              )}
            </section>
          </>
        )}

        <footer className="cu-recon__foot">
          <span>
            Read-only. Reconciliation never edits a source record — every decision is
            recorded separately.
          </span>
          <span>
            {centre?.metrics
              ? `${formatCount(centre.metrics.total_runs)} runs · ${formatCount(
                  centre.metrics.open_exceptions ?? centre.metrics.requires_investigation,
                )} open exceptions${
                  mode === "mock" ? " · synthetic demo data" : ""
                }`
              : null}
          </span>
        </footer>
      </div>
    </div>
  );
}
