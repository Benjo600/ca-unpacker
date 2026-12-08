import { useCallback, useEffect, useRef, useState } from "react";
import {
  BridgeCallError,
  BridgeUnavailableError,
  connectBridge,
  type BridgeConnection,
  type BridgeMode,
  type MockHandlers,
  type PywebviewApi,
} from "../bridge";
import { DataTable, type Column } from "../components/DataTable";
import { StatCard, StatRow } from "../components/StatCard";
import { StateBlock } from "../components/StateBlock";
import { formatCount, formatDifference, formatMoney } from "../format";
import { RECON_ROWS, STAT_SEEDS, type ReconRow, type ReconStatus } from "./mock-data";

/* ---------------------------------------------------------------------------
   What a browser gets when there is no desktop shell: the same envelope shapes
   the real DesktopApi returns, so the screen's code path is identical.
   ------------------------------------------------------------------------- */

const MOCK_HANDLERS: MockHandlers = {
  get_state: () => ({ ok: true, clients: 3, periods: 12 }),
  get_recon_exceptions: (filters?: unknown) => ({
    ok: true,
    rows: RECON_ROWS,
    total: RECON_ROWS.length,
    filters: filters ?? {},
  }),
};

/** A rejection shaped exactly like pywebview's (`name` = Python exception). */
function pythonError(name: string, message: string): Error {
  const error = new Error(message);
  error.name = name;
  return error;
}

/**
 * A stand-in for the shell, used only by the "simulate" buttons. It throws a
 * real Python-shaped rejection and returns a real `{ok:false}` envelope, so the
 * adapter's two failure paths can be seen by a human, not just asserted in code.
 */
type ShellBehaviour = "healthy" | "python-error" | "envelope-error";

function simulatedShell(behaviour: ShellBehaviour): PywebviewApi {
  const healthyExceptions = async () => ({
    ok: true,
    rows: RECON_ROWS,
    total: RECON_ROWS.length,
  });

  return {
    get_state: async () => ({ ok: true, clients: 3, periods: 12 }),
    get_recon_exceptions:
      behaviour === "python-error"
        ? async () => {
            throw pythonError(
              "ValueError",
              "Purchase register has no GSTIN column for Aug 2026; 3 supplier rows could not be tied out.",
            );
          }
        : healthyExceptions,
    list_recon_runs:
      behaviour === "envelope-error"
        ? async () => ({ ok: false, error: "Could not load reconciliation runs." })
        : async () => ({ ok: true, runs: [] }),
  };
}

type Phase = "loading" | "ready" | "error";
type ThemeChoice = "auto" | "light" | "dark";

interface Failure {
  title: string;
  body: string;
}

const STATUS_LABEL: Record<ReconStatus, string> = {
  matched: "Matched",
  variance: "Variance",
  missing: "Not in 2B",
  held: "Held",
};

const STATUS_TONE: Record<ReconStatus, "ok" | "warn" | "bad"> = {
  matched: "ok",
  variance: "warn",
  missing: "bad",
  held: "warn",
};

/** `?theme=light|dark` forces a theme for screenshots; anything else follows. */
function initialTheme(): ThemeChoice {
  const value = new URLSearchParams(window.location.search).get("theme");
  return value === "light" || value === "dark" ? value : "auto";
}

function describe(rejection: unknown): string {
  if (rejection instanceof BridgeCallError) {
    // `toCallError` already prefixes the Python class name, so the message
    // reads "ValueError: <python text>" rather than repeating the origin.
    if (rejection.code === "service-error") {
      return `The desktop service reported a failure. ${rejection.message}`;
    }
    return rejection.message;
  }
  if (rejection instanceof BridgeUnavailableError) return rejection.message;
  if (rejection instanceof Error) return rejection.message;
  return String(rejection);
}

const ACTIONS_WIDTH = "12%";

function stamp(): string {
  const now = new Date();
  return now.toTimeString().slice(0, 8);
}

interface Diag {
  protocol: string;
  moduleScripts: number;
  globalApi: string;
  resources: number;
  remoteResources: number;
}

function collectDiagnostics(): Diag {
  const resources = performance.getEntriesByType("resource") as PerformanceResourceTiming[];
  return {
    protocol: window.location.protocol,
    moduleScripts: Array.from(document.querySelectorAll("script")).filter(
      (script) => script.type === "module",
    ).length,
    globalApi: typeof (window as unknown as Record<string, unknown>).CAUiReact,
    resources: resources.length,
    remoteResources: resources.filter((entry) => /^https?:/i.test(entry.name)).length,
  };
}

export interface DemoProps {
  /** Called when a control changes the theme, so the host can follow. */
  onThemeChange?: (theme: ThemeChoice) => void;
}

/**
 * The demo screen.
 *
 * It exists to let a human judge three primitives — stat card, data table,
 * empty/loading state — and to let the bridge adapter's three behaviours be
 * seen with the real bundle: the shell arriving late, no shell at all, and
 * Python raising.
 */
export function Demo({ onThemeChange }: DemoProps) {
  const [theme, setTheme] = useState<ThemeChoice>(initialTheme);
  const [phase, setPhase] = useState<Phase>("loading");
  const [rows, setRows] = useState<readonly ReconRow[]>([]);
  const [selection, setSelection] = useState<string | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const [mode, setMode] = useState<BridgeMode>("absent");
  const [log, setLog] = useState<string[]>([]);
  const [simulated, setSimulated] = useState(false);
  const [diag, setDiag] = useState<Diag | null>(null);

  const connection = useRef<BridgeConnection | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const append = useCallback((line: string) => {
    setLog((previous) => [...previous.slice(-60), `${stamp()}  ${line}`]);
  }, []);

  const loadRows = useCallback(
    async (conn: BridgeConnection) => {
      setPhase("loading");
      setFailure(null);
      try {
        const result = await conn.call<{ rows?: ReconRow[]; total?: number }>(
          "get_recon_exceptions",
          { status: "open" },
        );
        const received = Array.isArray(result.rows) ? result.rows : [];
        setRows(received);
        setPhase("ready");
        append(`get_recon_exceptions -> ok, ${received.length} rows`);
      } catch (rejection) {
        const message = describe(rejection);
        setRows([]);
        setFailure({ title: "Could not load exceptions", body: message });
        setPhase("error");
        append(`get_recon_exceptions -> rejected: ${message}`);
      }
    },
    [append],
  );

  const connect = useCallback(
    async (why: string) => {
      setPhase("loading");
      append(`${why}: waiting for window.pywebview.api (700ms cap)`);
      const conn = await connectBridge({ timeoutMs: 700, mock: MOCK_HANDLERS });
      connection.current = conn;
      setMode(conn.mode);
      append(
        `bridge: mode=${conn.mode}` +
          (conn.mode === "ready" ? `, methods=${conn.methods().length}` : ""),
      );
      await loadRows(conn);
    },
    [append, loadRows],
  );

  useEffect(() => {
    void connect("mount");
    const handle = setTimeout(() => setDiag(collectDiagnostics()), 250);
    return () => {
      clearTimeout(handle);
      if (timer.current) clearTimeout(timer.current);
    };
  }, [connect]);

  const installSimulatedShell = (behaviour: ShellBehaviour) => {
    window.pywebview = { api: simulatedShell(behaviour) };
    setSimulated(true);
    append(`injected a fake window.pywebview.api (${behaviour})`);
    // Exactly what pywebview dispatches once the api script has run.
    window.dispatchEvent(new Event("pywebviewready"));
    append("dispatched pywebviewready");
  };

  const handleLateBridge = async () => {
    installSimulatedShell("healthy");
    await connect("late bridge");
  };

  const handlePythonError = async () => {
    installSimulatedShell("python-error");
    await connect("python raises");
  };

  const handleEnvelopeError = async () => {
    installSimulatedShell("envelope-error");
    await connect("envelope error");
    const conn = connection.current;
    if (!conn) return;
    try {
      await conn.call("list_recon_runs", {});
      append("list_recon_runs -> unexpectedly succeeded");
    } catch (rejection) {
      const message = describe(rejection);
      setFailure({ title: "Could not load run history", body: message });
      setPhase("error");
      append(`list_recon_runs -> rejected: ${message}`);
    }
  };

  const handleSlowLoad = () => {
    setPhase("loading");
    append("simulating a 1.2s read");
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      if (connection.current) void loadRows(connection.current);
    }, 1200);
  };

  const handleReset = async () => {
    if (simulated) {
      delete window.pywebview;
      setSimulated(false);
      append("removed the simulated bridge");
    }
    await connect("reset");
  };

  const chooseTheme = (next: ThemeChoice) => {
    setTheme(next);
    onThemeChange?.(next);
  };

  const columns: readonly Column<ReconRow>[] = [
    {
      key: "supplier",
      header: "Supplier",
      width: "18%",
      cell: (row) => row.supplier,
    },
    {
      key: "invoice",
      header: "Invoice",
      width: "11%",
      id: true,
      cell: (row) => row.invoice,
    },
    {
      key: "gstin",
      header: "GSTIN",
      width: "13%",
      id: true,
      cell: (row) => row.gstin,
    },
    {
      key: "period",
      header: "Tax period",
      width: "8%",
      cell: (row) => row.period,
    },
    {
      key: "value2b",
      header: "2B value",
      width: "10%",
      align: "right",
      fig: true,
      cell: (row) => formatMoney(row.value2b),
    },
    {
      key: "books",
      header: "Books value",
      width: "10%",
      align: "right",
      fig: true,
      cell: (row) => formatMoney(row.books),
    },
    {
      key: "difference",
      header: "Difference",
      width: "9%",
      align: "right",
      fig: true,
      cell: (row) => {
        const difference = row.value2b - row.books;
        return (
          <span
            className={difference === 0 ? "cu-tone-mute" : difference > 0 ? "cu-tone-warn" : "cu-tone-bad"}
          >
            {formatDifference(difference)}
          </span>
        );
      },
    },
    {
      key: "status",
      header: "Status",
      width: "9%",
      cell: (row) => (
        <span className="cu-pill" data-tone={STATUS_TONE[row.status]}>
          <span className="cu-dot" aria-hidden="true" />
          {STATUS_LABEL[row.status]}
        </span>
      ),
    },
  ];

  const modeTone = mode === "ready" ? "ok" : mode === "mock" ? "accent" : "warn";
  const modeText =
    mode === "ready"
      ? "Desktop bridge connected"
      : mode === "mock"
        ? "Browser mock data"
        : "No bridge";

  return (
    <div className="cu-root" data-cu-theme={theme === "auto" ? undefined : theme}>
      <div className="cu-screen">
        <header className="cu-screen__head">
          <div className="cu-screen__titles">
            <p className="cu-kicker">Practice / reconciliation control</p>
            <h1 className="cu-title">Reconciliation foundation</h1>
            <p className="cu-lede">
              The React layer that the Reconciliation screen will be built on. Three
              primitives, the desktop bridge adapter, and the design tokens — running
              from the built bundle. Figures below are synthetic.
            </p>
          </div>
          <span className="cu-pill" data-tone={modeTone}>
            <span className="cu-dot" data-live={phase === "loading" ? "true" : undefined} aria-hidden="true" />
            {modeText}
          </span>
        </header>

        <div className="cu-demo__bar">
          <span className="cu-pill" data-tone="warn">
            Synthetic sample data
          </span>
          <span className="cu-demo__bar-sep" aria-hidden="true" />
          <button type="button" className="cu-btn cu-btn--ghost" onClick={handleLateBridge}>
            Bridge arrives late
          </button>
          <button type="button" className="cu-btn cu-btn--ghost" onClick={handlePythonError}>
            Python raises
          </button>
          <button type="button" className="cu-btn cu-btn--ghost" onClick={handleEnvelopeError}>
            Returns {"{ok:false}"}
          </button>
          <button type="button" className="cu-btn cu-btn--ghost" onClick={handleSlowLoad}>
            Slow read
          </button>
          <button type="button" className="cu-btn cu-btn--ghost" onClick={handleReset}>
            Reset
          </button>
          <span className="cu-demo__bar-sep" aria-hidden="true" />
          <span className="cu-section__note">Theme</span>
          {(["auto", "light", "dark"] as const).map((choice) => (
            <button
              key={choice}
              type="button"
              className="cu-btn cu-btn--ghost"
              aria-pressed={theme === choice}
              onClick={() => chooseTheme(choice)}
            >
              {choice === "auto" ? "Follow shell" : choice === "light" ? "Light" : "Dark"}
            </button>
          ))}
        </div>

        <section className="cu-section" aria-labelledby="demo-stats">
          <div className="cu-section__head">
            <h2 className="cu-section__title" id="demo-stats">
              Stat cards
            </h2>
            <p className="cu-section__note">
              Mono figures, tabular numerals, one hairline rule. No trend sparkline.
            </p>
          </div>
          <StatRow label="Reconciliation summary">
            {STAT_SEEDS.map((seed) => (
              <StatCard
                key={seed.label}
                label={seed.label}
                value={seed.value}
                meta={seed.meta}
                delta={seed.delta}
                tone={seed.tone}
                unit={seed.unit}
              />
            ))}
          </StatRow>
        </section>

        <section className="cu-section" aria-labelledby="demo-table">
          <div className="cu-section__head">
            <h2 className="cu-section__title" id="demo-table">
              Exceptions
            </h2>
            <p className="cu-section__note">
              Scroll the table: the header stays pinned, the action column never wraps.
            </p>
          </div>
          {phase === "error" && failure ? (
            <StateBlock
              variant="error"
              title={failure.title}
              body={failure.body}
              actions={
                <button
                  type="button"
                  className="cu-btn cu-btn--primary"
                  onClick={() => connection.current && void loadRows(connection.current)}
                >
                  Try again
                </button>
              }
            />
          ) : (
            <DataTable
              caption="GSTR-2B exceptions for Aug 2026 against the purchase register"
              columns={columns}
              rows={rows}
              rowKey={(row) => row.id}
              loading={phase === "loading"}
              loadingRows={5}
              maxHeight={300}
              minWidth={1240}
              actionsWidth={ACTIONS_WIDTH}
              selectedKey={selection}
              actions={(row) => (
                <>
                  <button
                    type="button"
                    className="cu-btn"
                    onClick={() => setSelection(row.id)}
                  >
                    Review
                  </button>
                  <button
                    type="button"
                    className="cu-btn cu-btn--ghost"
                    onClick={() => setSelection(row.id)}
                  >
                    Hold
                  </button>
                </>
              )}
              footer={
                <span>
                  Showing <strong>{formatCount(rows.length)}</strong> of{" "}
                  <strong>{formatCount(rows.length)}</strong> open exceptions · synthetic
                </span>
              }
            />
          )}
        </section>

        <section className="cu-section" aria-labelledby="demo-states">
          <div className="cu-section__head">
            <h2 className="cu-section__title" id="demo-states">
              Empty and loading states
            </h2>
            <p className="cu-section__note">
              Same box in every state, so the screen does not jump when data lands.
            </p>
          </div>
          <div className="cu-demo__grid2">
            <StateBlock variant="loading" title="Loading exceptions" busyLabel="Loading exceptions" />
            <StateBlock
              variant="empty"
              title="No exceptions in this period"
              body="Every 2B line has a matching purchase-register entry inside the 14-day tolerance. Nothing needs a decision."
              actions={
                <button type="button" className="cu-btn">
                  Change period
                </button>
              }
            />
            <StateBlock variant="unavailable" />
          </div>
        </section>

        <section className="cu-section" aria-labelledby="demo-bridge">
          <div className="cu-section__head">
            <h2 className="cu-section__title" id="demo-bridge">
              Bridge adapter
            </h2>
            <p className="cu-section__note">
              {simulated ? "Simulated shell installed." : "No shell installed."} Ordering is
              oldest first.
            </p>
          </div>
          <div className="cu-demo__grid2">
            <div className="cu-demo__log" role="log" aria-live="polite" aria-label="Bridge activity">
              {log.length === 0 ? "(no activity yet)" : log.join("\n")}
            </div>
            <div className="cu-demo__log" aria-label="Runtime diagnostics">
              {diag
                ? [
                    `protocol: ${diag.protocol}`,
                    `script type=module: ${diag.moduleScripts}`,
                    `window.CAUiReact: ${diag.globalApi}`,
                    `resources: ${diag.resources}`,
                    `remote resources: ${diag.remoteResources}`,
                    `bridge mode: ${mode}`,
                    `simulated shell: ${simulated ? "yes" : "no"}`,
                  ].join("\n")
                : "collecting…"}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
