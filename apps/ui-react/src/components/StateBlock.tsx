import type { ReactNode } from "react";
import { IconAlert, IconFolder, IconTable, IconUnplugged } from "./icons";

export type StateVariant = "empty" | "loading" | "error" | "unavailable";

export interface StateBlockProps {
  variant?: StateVariant;
  title?: string;
  body?: string;
  /** Overrides the variant's default glyph. */
  icon?: ReactNode;
  actions?: ReactNode;
  /** Screen-reader text for the loading variant. */
  busyLabel?: string;
}

const DEFAULTS: Record<StateVariant, { title: string; body: string; icon: ReactNode }> = {
  empty: {
    title: "Nothing here yet",
    body: "Once this screen has data, the rows appear here.",
    icon: <IconFolder />,
  },
  loading: {
    title: "Loading",
    body: "Reading the latest run from this PC.",
    icon: <IconTable />,
  },
  error: {
    title: "Could not load this section",
    body: "The desktop service returned an error. Nothing was changed.",
    icon: <IconAlert />,
  },
  unavailable: {
    title: "Desktop service not connected",
    body: "This page is running in a browser, so the local service is not attached. Open the desktop app to read real figures.",
    icon: <IconUnplugged />,
  },
};

/**
 * Empty / loading / error state.
 *
 * The three states are one component on purpose: they occupy the same box, so
 * a screen does not jump when it moves from loading to empty to loaded. The
 * skeleton is opacity-only, and the reduced-motion rule stops it entirely.
 */
export function StateBlock({
  variant = "empty",
  title,
  body,
  icon,
  actions,
  busyLabel,
}: StateBlockProps) {
  const defaults = DEFAULTS[variant];
  const heading = title ?? defaults.title;
  const description = body ?? defaults.body;
  const loading = variant === "loading";

  return (
    <div
      className="cu-state"
      data-variant={variant}
      role={loading ? "status" : undefined}
      aria-busy={loading || undefined}
      aria-live={loading ? "polite" : undefined}
    >
      {loading ? (
        <span className="cu-visually-hidden">{busyLabel ?? heading}</span>
      ) : (
        <span className="cu-state__icon" aria-hidden="true">
          {icon ?? defaults.icon}
        </span>
      )}
      <p className="cu-state__title">{heading}</p>
      <p className="cu-state__body">{description}</p>
      {loading && (
        <div className="cu-skeleton" aria-hidden="true">
          <span className="cu-skeleton__bar" />
          <span className="cu-skeleton__bar" />
          <span className="cu-skeleton__bar" />
        </div>
      )}
      {actions && <div className="cu-state__actions">{actions}</div>}
    </div>
  );
}
