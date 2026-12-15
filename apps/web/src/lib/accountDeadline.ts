const ACCOUNT_LOAD_TIMEOUT_MS = 15_000;

export async function withAccountDeadline<T>(
  lifetime: AbortSignal,
  load: (signal: AbortSignal) => Promise<T>,
  timeoutMs = ACCOUNT_LOAD_TIMEOUT_MS,
): Promise<T> {
  lifetime.throwIfAborted();
  const request = new AbortController();
  let rejectStop!: (reason: unknown) => void;
  const stopped = new Promise<never>((_, reject) => { rejectStop = reject; });
  const stop = (reason: unknown) => {
    rejectStop(reason);
    request.abort(reason);
  };
  const onAbort = () => stop(lifetime.reason);
  lifetime.addEventListener("abort", onAbort, { once: true });
  const timer = setTimeout(() => stop(new Error("Your account took too long to load. Try again.")), timeoutMs);
  try {
    return await Promise.race([load(request.signal), stopped]);
  } finally {
    clearTimeout(timer);
    lifetime.removeEventListener("abort", onAbort);
  }
}
