import type { ComponentType } from "react";
import { Demo } from "../demo/Demo";
import { ReconControlCentre } from "./recon/ReconControlCentre";

/**
 * The screen registry.
 *
 * Converting a legacy pane is: write the screen here, add one entry, and put
 * `data-ca-react-screen="<name>"` on the element it mounts into. Nothing in
 * `apps/ui/index.html` changes except that one attribute and one `<script>`
 * tag, which keeps the conversion reversible screen by screen.
 */
export type ScreenName = "demo" | "recon";

export const SCREENS: Record<ScreenName, ComponentType> = {
  demo: Demo,
  recon: ReconControlCentre,
};

export function isScreenName(value: string): value is ScreenName {
  return Object.prototype.hasOwnProperty.call(SCREENS, value);
}
