import type { ComponentType } from "react";
import { createRoot, type Root } from "react-dom/client";
import tokens from "./styles/tokens.css?raw";
import primitives from "./styles/primitives.css?raw";
import screens from "./styles/screens.css?raw";
import { SCREENS, isScreenName, type ScreenName } from "./screens";

/**
 * The mount layer.
 *
 * Styles are imported with `?inline` on purpose. A normal CSS import makes Vite
 * emit a second file, and a second file is a second request; over `file://`
 * that is one more thing that can fail, and the css-asset path is also where a
 * `url()` reference would sneak a remote font back in. Importing the stylesheet
 * as a string and injecting one `<style>` element keeps the shipped artefact to
 * exactly one script file and makes the CSS auditable in the bundle.
 */

export const STYLE_ID = "ca-unpacker-react-styles";

/** Injects the scoped stylesheet once per document. Idempotent. */
export function injectStyles(doc: Document = document): void {
  if (doc.getElementById(STYLE_ID)) return;
  const style = doc.createElement("style");
  style.id = STYLE_ID;
  style.setAttribute("data-ca-react", "styles");
  style.textContent = `${tokens}\n${primitives}\n${screens}`;
  doc.head.append(style);
}

export interface MountScreenOptions {
  /** An element, or an id (`"pane-recon"`) to look up. */
  target: HTMLElement | string;
  screen: ScreenName;
}

export interface MountedScreen {
  element: HTMLElement;
  screen: ScreenName;
  root: Root;
  unmount: () => void;
}

const mounted = new WeakMap<HTMLElement, MountedScreen>();

function resolveTarget(target: HTMLElement | string): HTMLElement {
  if (typeof target !== "string") return target;
  const id = target.startsWith("#") ? target.slice(1) : target;
  const element = document.getElementById(id);
  if (!element) {
    throw new Error(
      `[ca-react] No element with id "${id}". The screen was not mounted.`,
    );
  }
  return element;
}

/**
 * Mounts one screen into one element.
 *
 * Mounting twice into the same element replaces the first React root instead
 * of stacking a second tree, so the legacy app can call this repeatedly (for
 * example on every re-render of its own) without leaking roots.
 */
export function mountScreen({ target, screen }: MountScreenOptions): MountedScreen {
  const element = resolveTarget(target);
  const Component: ComponentType = SCREENS[screen];
  if (!Component) {
    throw new Error(`[ca-react] Unknown screen "${screen}".`);
  }

  mounted.get(element)?.unmount();
  injectStyles();

  const root = createRoot(element);
  root.render(<Component />);
  element.setAttribute("data-ca-react-mounted", screen);

  const record: MountedScreen = {
    element,
    screen,
    root,
    unmount: () => {
      element.removeAttribute("data-ca-react-mounted");
      mounted.delete(element);
      root.unmount();
    },
  };
  mounted.set(element, record);
  return record;
}

/**
 * Mounts every element carrying `data-ca-react-screen="<name>"`.
 *
 * This is how the shell will use the layer: the legacy page marks one pane and
 * the bundle mounts itself. Unknown names are warned about and skipped rather
 * than thrown, because a typo in an HTML attribute must not stop the rest of
 * the page from booting.
 */
export function autoMountScreens(root: ParentNode = document): MountedScreen[] {
  const elements = root.querySelectorAll<HTMLElement>("[data-ca-react-screen]");
  const results: MountedScreen[] = [];

  elements.forEach((element) => {
    if (element.hasAttribute("data-ca-react-mounted")) return;
    const name = element.getAttribute("data-ca-react-screen") ?? "";
    if (!isScreenName(name)) {
      console.warn(`[ca-react] Unknown screen "${name}"; skipped.`);
      return;
    }
    try {
      results.push(mountScreen({ target: element, screen: name }));
    } catch (error) {
      console.error("[ca-react] Screen failed to mount.", error);
    }
  });

  return results;
}
