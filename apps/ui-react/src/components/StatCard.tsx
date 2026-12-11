import type { ReactNode } from "react";

export type StatTone = "neutral" | "ok" | "warn" | "bad" | "accent";

export interface StatCardProps {
  /** Small label above the figure. Kept short: it is 11px. */
  label: string;
  /** Already-formatted figure. The caller formats; the card never guesses. */
  value: string;
  /** Optional supporting line, e.g. "of 7,412 rows". */
  meta?: string;
  /** Optional right-hand figure, e.g. a delta or a percentage. */
  delta?: string;
  tone?: StatTone;
  /** `currency` suppresses mono tracking so ₹ and commas read cleanly. */
  unit?: "currency" | "count";
  /** Full value for the tooltip when the figure wraps on a narrow column. */
  title?: string;
  /** Rendered under the foot rule; kept for a link or a pill, not decoration. */
  footer?: ReactNode;
}

/**
 * The stat card.
 *
 * Deliberately not a SaaS KPI tile: no gradient, no trend sparkline, no icon
 * badge, no shadow. A hairline box, an 11px label, one mono figure, and a rule
 * that separates the figure from its provenance. Colour appears only as an 8px
 * state mark and the delta text, and only when the number genuinely has a tone.
 */
export function StatCard({
  label,
  value,
  meta,
  delta,
  tone = "neutral",
  unit = "count",
  title,
  footer,
}: StatCardProps) {
  return (
    <article className="cu-stat" data-tone={tone}>
      <p className="cu-stat__label">
        <span className="cu-stat__mark" data-tone={tone} aria-hidden="true" />
        {label}
      </p>
      <p className="cu-stat__figure" data-unit={unit} title={title ?? value}>
        {value}
      </p>
      {(meta || delta || footer) && (
        <div className="cu-stat__foot">
          <span className="cu-stat__meta" title={meta}>
            {meta}
          </span>
          {delta && (
            <span className="cu-stat__delta" data-tone={tone}>
              {delta}
            </span>
          )}
          {footer}
        </div>
      )}
    </article>
  );
}

export interface StatRowProps {
  children: ReactNode;
  label?: string;
}

/** Lays stat cards out in an auto-fitting row. Collapses to one column. */
export function StatRow({ children, label }: StatRowProps) {
  return (
    <div className="cu-stats" role="group" aria-label={label}>
      {children}
    </div>
  );
}
