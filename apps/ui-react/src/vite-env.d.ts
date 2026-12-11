/// <reference types="vite/client" />

/**
 * Set by a demo page (see `public/recon.html`) before the bundle loads.
 *
 * It is the only thing that enables the mock bridge. The real pane never sets
 * it, so a slow desktop shell can never leave synthetic figures on screen: the
 * screen waits for the real service and says it is unavailable instead.
 */
declare global {
  interface Window {
    __CA_REACT_DEMO__?: boolean;
  }
}

export {};
