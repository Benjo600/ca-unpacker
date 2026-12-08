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
