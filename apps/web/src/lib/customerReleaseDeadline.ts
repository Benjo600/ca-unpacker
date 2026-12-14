const RELEASE_CHECK_TIMEOUT_MS = 15_000;

/** Bounds the whole check, including session lookup before fetch starts. */
export async function withReleaseCheckDeadline<T>(
  signal: AbortSignal,
  check: (requestSignal: AbortSignal) => Promise<T>,
  timeoutMs = RELEASE_CHECK_TIMEOUT_MS,
): Promise<T> {
  signal.throwIfAborted();
  const request = new AbortController();
  let timer: ReturnType<typeof setTimeout> | undefined;
  let cancel: (() => void) | undefined;

  const interrupted = new Promise<never>((_, reject) => {
    cancel = () => {
      request.abort(signal.reason);
      reject(signal.reason);
    };
    signal.addEventListener("abort", cancel, { once: true });

    timer = setTimeout(() => {
      const error = new Error("The Windows release check timed out.");
      request.abort(error);
      reject(error);
    }, timeoutMs);
  });
  try {
    return await Promise.race([interrupted, check(request.signal)]);
  } finally {
    clearTimeout(timer);
    if (cancel) signal.removeEventListener("abort", cancel);
  }
}
