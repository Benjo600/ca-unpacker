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

/** Known DesktopApi methods, typed where the shape is stable today. */
export interface KnownDesktopMethods {
  get_state: () => Promise<Record<string, unknown>>;
  get_recon_control_centre: (
    filters?: Record<string, unknown>,
  ) => Promise<Record<string, unknown>>;
  get_recon_exceptions: (
    filters?: Record<string, unknown>,
  ) => Promise<Record<string, unknown>>;
  list_recon_runs: (
    filters?: Record<string, unknown>,
  ) => Promise<Record<string, unknown>>;
  export_recon_run: (runId: number) => Promise<Record<string, unknown>>;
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
      const message = describe(rejection);
      throw new BridgeCallError(method, message, "mock-error", undefined, rejection);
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
