/**
 * Authored inline SVG. DESIGN.md forbids a glyph icon font and filled icons:
 * every mark here is a 24px viewBox, currentColor, 1.5px stroke, round caps.
 * Nothing is fetched.
 */
import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement> & { size?: number };

function base({ size = 16, ...rest }: IconProps) {
  return {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.5,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    "aria-hidden": true,
    focusable: false,
    ...rest,
  };
}

/** Empty folder — nothing has been added yet. */
export function IconFolder(props: IconProps) {
  return (
    <svg {...base(props)}>
      <path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2.5h7A1.5 1.5 0 0 1 19 10v7a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 3 17z" />
    </svg>
  );
}

/** Alert — a failure the user has to read. */
export function IconAlert(props: IconProps) {
  return (
    <svg {...base(props)}>
      <path d="M12 4.5 21 19.5H3z" />
      <path d="M12 10v4" />
      <path d="M12 16.75v.01" />
    </svg>
  );
}

/** Table — an empty result set. */
export function IconTable(props: IconProps) {
  return (
    <svg {...base(props)}>
      <rect x="3.5" y="5" width="17" height="14" rx="1.5" />
      <path d="M3.5 10h17M9.5 10v9M15 10v9" />
    </svg>
  );
}

/** Link — the desktop service is not attached. */
export function IconUnplugged(props: IconProps) {
  return (
    <svg {...base(props)}>
      <path d="M9 4v5M15 4v5" />
      <path d="M6.5 9h11v2.5a5.5 5.5 0 0 1-11 0z" />
      <path d="M12 17v3" />
    </svg>
  );
}
