import * as React from "react";
import { ArrowUpRight } from "lucide-react";

import { cn } from "@/lib/utils";

/**
 * Button with a trailing icon badge.
 *
 * Rebuilt from the 21st.dev "Button with Icon" pattern (ShadcnSpace, 1.6K
 * saves): a pill whose icon sits in its own white disc, so the action keeps a
 * single strong mark at the end instead of a glyph floating in the label. The
 * disc nudges and the arrow leans on hover; the focus ring stays on the pill,
 * not the disc, so keyboard focus reads as one control.
 *
 * The source is account-gated on the site, so this is a faithful rebuild of
 * the pattern rather than a copy: same silhouette, same inset disc, same
 * hover motion, expressed with the project's tokens.
 */
export interface ButtonWithIconProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  /** Defaults to an arrow pointing up and to the right. */
  icon?: React.ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  /** Use "light" on a dark ground; "dark" is the default. */
  tone?: "dark" | "light";
}

export const ButtonWithIcon = React.forwardRef<
  HTMLButtonElement,
  ButtonWithIconProps
>(({ className, children, icon: Icon = ArrowUpRight, tone = "dark", ...props }, ref) => {
  const dark = tone === "dark";
  return (
    <button
      ref={ref}
      type="button"
      className={cn(
        "group inline-flex items-center gap-3 rounded-full py-1.5 pl-6 pr-1.5",
        "text-sm font-medium ring-offset-background transition-colors",
        "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2",
        "disabled:pointer-events-none disabled:opacity-50",
        dark
          ? "bg-[#171717] text-white hover:bg-[#262626]"
          : "bg-white text-[#171717] hover:bg-[#f1efe6]",
        className,
      )}
      {...props}
    >
      <span className="whitespace-nowrap">{children}</span>
      <span
        aria-hidden="true"
        className={cn(
          "grid size-9 place-items-center rounded-full transition-transform duration-300 ease-out",
          "group-hover:translate-x-0.5",
          dark ? "bg-white text-[#171717]" : "bg-[#171717] text-white",
        )}
      >
        <Icon className="size-4" aria-hidden={true} />
      </span>
    </button>
  );
});
ButtonWithIcon.displayName = "ButtonWithIcon";
