/**
 * Number formatting for Indian accounting figures.
 *
 * `Intl` is built into Chromium, so this needs no download and no dependency.
 * All formatting is centralised here so a figure is never rendered two
 * different ways on the same screen.
 */

const money = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const moneyWhole = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

const count = new Intl.NumberFormat("en-IN");

const compact = new Intl.NumberFormat("en-IN", {
  notation: "compact",
  maximumFractionDigits: 1,
});

/** ₹12,34,567.89 — the form a CA reads on a schedule. */
export function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return money.format(value);
}

/** ₹12,34,568 — for a headline figure where paise are noise. */
export function formatMoneyWhole(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return moneyWhole.format(value);
}

/** 7,412 */
export function formatCount(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return count.format(value);
}

/** 7.4k — only for tight meta lines, never for a figure that must reconcile. */
export function formatCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return compact.format(value);
}

/** A signed difference: +1,204.00 / −1,204.00, with a true minus sign. */
export function formatDifference(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (value === 0) return "0.00";
  const sign = value > 0 ? "+" : "\u2212";
  return sign + count.format(Math.abs(value));
}

/**
 * 93.3% — always one decimal, because a match rate and its complement must read
 * as the same figure and never as "93%" beside "93.4%".
 */
export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return `${value.toFixed(digits)}%`;
}

/**
 * 09:41 — the clock time alone, for a stacked date/time cell.
 */
export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
}

/**
 * 12 Aug 2026, 14:32 — the run time. The service stores naive local ISO strings,
 * so this is formatted as local rather than converted from UTC.
 */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  const day = new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
  const time = new Intl.DateTimeFormat("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(date);
  return `${day}, ${time}`;
}

/** 12 Aug 2026, en-IN, no locale surprises across WebView2 builds. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}
