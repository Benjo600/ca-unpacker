import { useEffect, useState } from "react";

/**
 * Hold a fast-changing value still for a moment. Typing in a search box should
 * not fire one request per keystroke; 300 ms is short enough to feel immediate
 * and long enough to collapse a typed word into one query.
 */
export function useDebouncedValue<T>(value: T, delay = 300): T {
  const [debounced, setDebounced] = useState(value);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebounced(value), delay);
    return () => window.clearTimeout(timer);
  }, [value, delay]);

  return debounced;
}
