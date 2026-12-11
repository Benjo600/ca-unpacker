/**
 * Bridge adapter for the pywebview desktop shell.
 *
 * The Python side (`apps/desktop/app.py`) exposes an object on
 * `window.pywebview.api`. Every method there is called as
 * `window.pywebview.api[name](...args)` and returns a Promise.
 *
 * Facts this file is built around, checked against the installed pywebview
 * (`webview/js/api.js` and `webview/js/finish.js`):
 *
 * 1. `window.pywebview.api` does not exist during initial HTML parse. It is
 *    injected after the page finishes loading, and then the shell dispatches a
 *    `pywebviewready` event on `window`. Our script can run either side of that
 *    dispatch, so we listen for the event *and* poll.
 * 2. Arguments are JSON-stringified before they cross the bridge, so only
 *    JSON-serialisable values may be passed. Functions and DOM nodes are not.
 * 3. When a Python method raises, pywebview rejects the promise with an
 *    `Error` whose `name` is the Python exception class and whose `message` is
 *    `str(exc)`. We re-wrap that into `BridgeCallError` so callers get one
 *    error type with the Python class preserved.
 * 4. Most `DesktopApi` methods swallow their own exceptions and return
 *    `{ ok: false, error: "..." }` instead. `call()` treats that envelope as a
 *    thrown error too, so screens have exactly one failure path. Use `raw()`
 *    when a method's return shape is not the envelope.
 */

/** The api object as pywebview builds it: nested objects, functions at leaves. */
export interface PywebviewApi {
  [name: string]: (...args: unknown[]) => Promise<unknown>;
}

export interface PywebviewHost {
  api: PywebviewApi;
}

declare global {
  interface Window {
    pywebview?: PywebviewHost;
  }
}

export type BridgeMode = "ready" | "mock" | "absent";

/** Shape of the `{ ok, error }` envelope the DesktopApi returns by convention. */
interface Envelope {
  ok?: unknown;
  error?: unknown;
}

export class BridgeUnavailableError extends Error {
  readonly code = "bridge-unavailable" as const;

  constructor(message = "The desktop service is not connected.") {
    super(message);
    this.name = "BridgeUnavailableError";
  }
}

export type BridgeErrorCode =
  | "python-error"
  | "service-error"
  | "transport-error"
  | "mock-error";

export class BridgeCallError extends Error {
  readonly code: BridgeErrorCode;
  readonly method: string;
  /** The Python exception class name, when the failure came from Python. */
  readonly pythonName?: string;

  constructor(
    method: string,
    message: string,
    code: BridgeErrorCode,
    pythonName?: string,
    cause?: unknown,
  ) {
    super(message);
    this.name = "BridgeCallError";
    this.method = method;
    this.code = code;
    if (pythonName !== undefined) this.pythonName = pythonName;
    if (cause !== undefined) this.cause = cause;
  }
}

/* ---------------------------------------------------------------------------
   Reconciliation payloads
   ---------------------------------------------------------------------------
   Read from `apps/engine/recon_service.py` (`control_centre`, `list_runs`,
   `_decode_run`, `_refresh_run_summary`, `recon_filter_options`) and from
   `DesktopApi` in `apps/desktop/app.py`, which merges `{"ok": True}` into each
   result. Optional fields are optional because older persisted runs predate
   them: `totals` is free-form JSON written by whichever engine version ran, so
   a figure that is absent must render as "—" rather than as zero.

   These live here, beside the method that produces them, so a renamed field is
   a compile error in the screen instead of a blank cell in front of a CA.
   ------------------------------------------------------------------------- */

/** The filter dictionary both `control_centre` and `list_runs` accept. */
export interface ReconRunFilters {
  client_id?: string | number;
  financial_year?: string;
  period_id?: string | number;
  workflow_id?: string;
  source_file_id?: string | number;
  run_status?: string;
  exception_status?: string;
  /** `list_recon_runs` only. Ignored by `control_centre`. */
  page?: number;
  page_size?: number;
  /** `list_recon_runs` only: matches client, period, workflow or run id. */
  search?: string;
}

/** `totals` on a run: written by `_refresh_run_summary`, plus older buckets. */
export interface ReconRunTotals {
  left_rows?: number;
  right_rows?: number;
  records_processed?: number;
  matched_records?: number;
  unmatched_records?: number;
  proposed_records?: number;
  duplicate_records?: number;
  amount_discrepancies?: number;
  open_exceptions?: number;
  total_exceptions?: number;
  match_rate?: number;
  matched_amount?: number | null;
  unresolved_amount?: number | null;
  left_amount?: number;
  right_amount?: number;
  debit_total?: number;
  credit_total?: number;
  undirected_total?: number;
  mixed_currencies?: boolean;
}

/** One persisted run, as `_decode_run` returns it. */
export interface ReconRun {
  id: number;
  run_uuid: string;
  client_id?: number;
  client_name: string;
  period_id?: number;
  period_label: string;
  financial_year: string;
  workflow_id: string;
  workflow_label: string;
  status: string;
  completion_status: string;
  progress?: number;
  actor?: string;
  counts?: Record<string, number>;
  totals?: ReconRunTotals;
  error_message?: string;
  parent_run_id?: number | null;
  ruleset_version?: number;
  started_at?: string | null;
  completed_at?: string | null;
  created_at?: string | null;
  /** Added by `control_centre` to `recent_runs`: exception status -> count. */
  exception_counts?: Record<string, number>;
}

export interface ReconFilterClient {
  id: number;
  name: string;
  gstin?: string;
}

export interface ReconFilterPeriod {
  id: number;
  label: string;
  client_id: number;
  client_name: string;
  financial_year: string;
  /** Documents in the period, so an empty month can be labelled as such. */
  file_count?: number;
}

export interface ReconFilterWorkflow {
  id: string;
  label: string;
  group?: string;
}

export interface ReconFilterSourceFile {
  id: number;
  name: string;
  period_id?: number | null;
}

/** The select options the service offers, from `recon_filter_options`. */
export interface ReconFilterOptions {
  clients: ReconFilterClient[];
  periods: ReconFilterPeriod[];
  financial_years: string[];
  workflows: ReconFilterWorkflow[];
  source_files: ReconFilterSourceFile[];
  run_statuses: string[];
  exception_statuses: string[];
  exception_categories?: Array<{ id: string; label: string }>;
}

/** The figures across every run the filters matched, from `control_centre`. */
export interface ReconControlCentreMetrics {
  total_runs: number;
  records_processed: number;
  matched_records: number;
  unmatched_records: number;
  requires_investigation: number;
  duplicate_records: number;
  amount_discrepancies: number;
  /** Percentage 0-100, already rounded to 2dp by the service. */
  match_rate: number;
  mixed_currencies?: boolean;
  total_currency?: string | null;
  debit_total?: number | null;
  credit_total?: number | null;
  undirected_total?: number | null;
  records_amount_total?: number | null;
  unresolved_exception_value?: number | null;
  open_exceptions?: number;
  completion_counts?: Record<string, number>;
}

export interface ReconControlCentrePayload {
  generated_at?: string;
  metrics: ReconControlCentreMetrics;
  recent_runs?: ReconRun[];
  outstanding_exceptions?: Array<Record<string, unknown>>;
  exception_categories?: Array<{ category: string; label: string; count: number }>;
  filters: ReconFilterOptions;
}

/** `list_recon_runs` result, paged. */
export interface ReconRunsPayload {
  runs?: ReconRun[];
  total?: number;
  page?: number;
  page_size?: number;
  pages?: number;
}

/** `export_recon_run` writes a workbook and returns where it went. */
export interface ReconExportPayload {
  export?: {
    xlsx?: string;
    csv?: string;
    [key: string]: unknown;
  };
}

/** Known DesktopApi methods, typed where the shape is stable today. */
export interface KnownDesktopMethods {
  get_state: () => Promise<Record<string, unknown>>;
  get_recon_control_centre: (
    filters?: ReconRunFilters,
  ) => Promise<ReconControlCentrePayload>;
  get_recon_exceptions: (
    filters?: Record<string, unknown>,
  ) => Promise<Record<string, unknown>>;
  list_recon_runs: (filters?: ReconRunFilters) => Promise<ReconRunsPayload>;
  export_recon_run: (runId: number) => Promise<ReconExportPayload>;
}

export type DesktopMethodName = keyof KnownDesktopMethods;

export interface BridgeConnection {
  readonly mode: BridgeMode;
  /** False for `absent`; screens use this to render a connection state. */
  available(): boolean;
  /** Names the shell currently exposes. Empty when absent or mocked. */
  methods(): string[];
  /**
   * Calls a bridge method and resolves with its value.
   * Rejects with BridgeCallError (Python raised, or `{ok:false}` envelope) or
   * BridgeUnavailableError (no shell attached).
   */
  call<T = unknown>(method: string, ...args: unknown[]): Promise<T>;
  /** Same as `call`, but never interprets an `{ok:false}` envelope. */
  raw<T = unknown>(method: string, ...args: unknown[]): Promise<T>;
}

export interface WaitOptions {
  /** Total time to wait for the shell. Default 10s (app boot allowance). */
  timeoutMs?: number;
  /** Poll interval while waiting. Default 60ms. */
  pollMs?: number;
  /** Abort early; useful when a screen unmounts mid-wait. */
  signal?: AbortSignal;
}

export interface ConnectOptions extends WaitOptions {
  /**
   * Used only when no shell appears in time. In a plain browser this is how a
   * screen is developed without the desktop app.
   */
  mock?: MockHandlers | false;
}

export interface MockHandlers {
  [method: string]: (...args: unknown[]) => unknown;
}

const DEFAULT_TIMEOUT_MS = 10_000;
const DEFAULT_POLL_MS = 60;

function liveApi(): PywebviewApi | null {
  const host = typeof window === "undefined" ? undefined : window.pywebview;
  const api = host?.api;
  return api && typeof api === "object" ? api : null;
}

/** Snapshot of what the shell exposes right now. Safe in a plain browser. */
export function bridgePresent(): boolean {
  return liveApi() !== null;
}

/**
 * Resolves with the api object once it exists, or `null` after `timeoutMs`.
 * Never rejects for a missing bridge; an aborted signal does reject.
 *
 * A negative result is deliberately not cached: a screen that gave up can ask
 * again later and will see a bridge that arrived in the meantime.
 */
export async function waitForApi(options: WaitOptions = {}): Promise<PywebviewApi | null> {
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;
  const pollMs = options.pollMs ?? DEFAULT_POLL_MS;
  const signal = options.signal;

  const immediate = liveApi();
  if (immediate) return immediate;

  const deadline = Date.now() + timeoutMs;

  return new Promise<PywebviewApi | null>((resolve, reject) => {
    let settled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const finish = (api: PywebviewApi | null) => {
      if (settled) return;
      settled = true;
      if (timer !== undefined) clearTimeout(timer);
      window.removeEventListener("pywebviewready", onReady);
      signal?.removeEventListener("abort", onAbort);
      resolve(api);
    };

    const onReady = () => {
      const api = liveApi();
      if (api) finish(api);
    };

    const onAbort = () => {
      if (settled) return;
      settled = true;
      if (timer !== undefined) clearTimeout(timer);
      window.removeEventListener("pywebviewready", onReady);
      reject(signal?.reason ?? new Error("aborted"));
    };

    const tick = () => {
      if (settled) return;
      const api = liveApi();
      if (api) {
        finish(api);
        return;
      }
      if (Date.now() >= deadline) {
        finish(null);
        return;
      }
      timer = setTimeout(tick, pollMs);
    };

    window.addEventListener("pywebviewready", onReady);
    signal?.addEventListener("abort", onAbort, { once: true });
    tick();
  });
}

/** Runs `callback` once the shell is available. Returns an unsubscribe fn. */
export function whenBridgeReady(callback: (api: PywebviewApi) => void): () => void {
  let cancelled = false;
  let unsubscribe: (() => void) | null = null;

  const onReady = () => {
    const api = liveApi();
    if (!api || cancelled) return;
    cancelled = true;
    unsubscribe?.();
    callback(api);
  };

  if (bridgePresent()) {
    onReady();
    return () => {
      cancelled = true;
    };
  }

  window.addEventListener("pywebviewready", onReady);
  unsubscribe = () => window.removeEventListener("pywebviewready", onReady);
  return () => {
    cancelled = true;
    unsubscribe?.();
  };
}

function isEnvelopeFailure(value: unknown): value is Envelope & { ok: false; error: unknown } {
  if (!value || typeof value !== "object") return false;
  const candidate = value as Envelope;
  return candidate.ok === false;
}

function describe(value: unknown): string {
  if (typeof value === "string" && value.trim()) return value;
  if (value instanceof Error) return value.message;
  if (value && typeof value === "object") {
    try {
      return JSON.stringify(value);
    } catch {
      return String(value);
    }
  }
  return String(value ?? "unknown error");
}

/** Turns whatever pywebview rejected with into one predictable error type. */
function toCallError(method: string, rejection: unknown): BridgeCallError {
  const error = rejection instanceof Error ? rejection : undefined;
  // pywebview sets error.name to the Python exception class, e.g. `ValueError`.
  const pythonName =
    error && error.name && error.name !== "Error" && error.name !== "BridgeCallError"
      ? error.name
      : undefined;
  const message = error ? error.message : describe(rejection);
  return new BridgeCallError(
    method,
    pythonName ? `${pythonName}: ${message}` : message || `${method} failed`,
    "python-error",
    pythonName,
    rejection,
  );
}

function shellConnection(api: PywebviewApi): BridgeConnection {
  const invoke = async (method: string, args: unknown[], unwrap: boolean): Promise<unknown> => {
    const fn = api[method];
    if (typeof fn !== "function") {
      throw new BridgeUnavailableError(
        `This desktop build does not expose \`${method}\` yet.`,
      );
    }
    let result: unknown;
    try {
      // `.call(api, ...)` keeps `this` on the api object, which pywebview's
      // generated functions expect.
      result = await fn.apply(api, args);
    } catch (rejection) {
      throw toCallError(method, rejection);
    }
    if (!unwrap && isEnvelopeFailure(result)) {
      throw new BridgeCallError(
        method,
        describe(result.error) || `${method} reported a failure.`,
        "service-error",
      );
    }
    return result;
  };

  return {
    mode: "ready",
    available: () => true,
    methods: () => Object.keys(api).filter((key) => typeof api[key] === "function"),
    call: <T>(method: string, ...args: unknown[]) => invoke(method, args, false) as Promise<T>,
    raw: <T>(method: string, ...args: unknown[]) => invoke(method, args, true) as Promise<T>,
  };
}

/**
 * A promise-based stand-in for the shell, for browser development and tests.
 * Handlers may return a value or throw; throws become BridgeCallError, which is
 * the same thing a real Python exception produces.
 */
export function createMockBridge(handlers: MockHandlers): BridgeConnection {
  const invoke = async (method: string, args: unknown[], unwrap: boolean): Promise<unknown> => {
    const fn = handlers[method];
    if (typeof fn !== "function") {
      throw new BridgeUnavailableError(
        `The mock bridge has no handler for \`${method}\`.`,
      );
    }
    let result: unknown;
    try {
      result = await fn(...args);
    } catch (rejection) {
      if (rejection instanceof BridgeCallError) throw rejection;
      // Preserve a Python-shaped rejection (`name` = exception class) exactly
      // as the real shell delivers it, so a screen cannot tell the two apart.
      const shaped = toCallError(method, rejection);
      throw new BridgeCallError(
        method,
        shaped.message,
        "mock-error",
        shaped.pythonName,
        rejection,
      );
    }
    if (!unwrap && isEnvelopeFailure(result)) {
      throw new BridgeCallError(
        method,
        describe(result.error) || `${method} reported a failure.`,
        "service-error",
      );
    }
    return result;
  };

  return {
    mode: "mock",
    available: () => true,
    methods: () => Object.keys(handlers),
    call: <T>(method: string, ...args: unknown[]) => invoke(method, args, false) as Promise<T>,
    raw: <T>(method: string, ...args: unknown[]) => invoke(method, args, true) as Promise<T>,
  };
}

/**
 * Connects to the shell, waiting for it if it is late.
 *
 * - bridge already there  -> `{ mode: "ready" }`
 * - bridge arrives late   -> same, after the wait
 * - bridge never arrives  -> `{ mode: "mock" }` if a mock was supplied,
 *                            otherwise `{ mode: "absent" }` (never throws)
 *
 * An `absent` connection answers every call by rejecting with
 * BridgeUnavailableError, so a screen that forgets to check still fails loudly
 * rather than hanging.
 */
export async function connectBridge(options: ConnectOptions = {}): Promise<BridgeConnection> {
  const api = await waitForApi(options);
  if (api) return shellConnection(api);
  if (options.mock) return createMockBridge(options.mock);
  return absentConnection();
}

function absentConnection(): BridgeConnection {
  const fail = async (method: string): Promise<never> => {
    throw new BridgeUnavailableError(
      `\`${method}\` needs the desktop app. This page is running without it.`,
    );
  };
  return {
    mode: "absent",
    available: () => false,
    methods: () => [],
    call: <T>(method: string) => fail(method) as Promise<T>,
    raw: <T>(method: string) => fail(method) as Promise<T>,
  };
}
