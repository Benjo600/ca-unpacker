/**
 * Entry point. Builds to `dist/ui-react.js` as one IIFE.
 *
 * When the built file is loaded with a classic `<script src="ui-react.js">` it:
 *   1. injects its own scoped stylesheet into <head>;
 *   2. mounts every `[data-ca-react-screen]` element in the document.
 *
 * Everything it exports is also the `window.CAUiReact` global produced by the
 * IIFE wrapper, so the legacy app can mount a screen imperatively if it needs
 * to react to something the DOM cannot express.
 */

import { autoMountScreens, injectStyles, mountScreen } from "./mount";

export { autoMountScreens, injectStyles, mountScreen };
export type { MountScreenOptions, MountedScreen } from "./mount";
export {
  BridgeCallError,
  BridgeUnavailableError,
  bridgePresent,
  connectBridge,
  createMockBridge,
  waitForApi,
  whenBridgeReady,
} from "./bridge";
export type {
  BridgeConnection,
  BridgeMode,
  ConnectOptions,
  MockHandlers,
  PywebviewApi,
  WaitOptions,
} from "./bridge";
export { SCREENS, isScreenName } from "./screens";
export type { ScreenName } from "./screens";
export { DataTable } from "./components/DataTable";
export type { Column, DataTableProps } from "./components/DataTable";
export { StatCard, StatRow } from "./components/StatCard";
export type { StatCardProps, StatTone } from "./components/StatCard";
export { StateBlock } from "./components/StateBlock";
export type { StateBlockProps, StateVariant } from "./components/StateBlock";

/** Build stamp, shown in diagnostics so a running window can be identified. */
export const VERSION = "0.1.0";

function boot(): void {
  autoMountScreens();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", boot, { once: true });
} else {
  boot();
}
