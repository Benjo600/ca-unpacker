/**
 * The switch and the lazy loader for the React Reconciliation screen.
 *
 * The legacy control centre is the default. A user who has not opted in sees
 * exactly what they saw before: this file loads, decides "legacy", and never
 * fetches the 276 kB React bundle.
 *
 * Opting in, in precedence order:
 *   1. `?recon=react` (or `?recon=legacy`) on the page URL. Useful in a plain
 *      browser; the desktop shell cannot use it (pywebview percent-encodes a
 *      query string in a local file path), so it is not the shipped switch.
 *   2. `localStorage["ca.react.recon"] = "on" | "off"` — a per-machine opt-in
 *      that survives a restart. In a try/catch: a `file://` origin can have
 *      storage disabled and that must never stop the app booting.
 *   3. `ui_react_recon` in `get_state()` — set by `apps/desktop/app.py` from
 *      CA_UNPACKER_REACT_RECON. This is how the real app is switched on, and it
 *      is only consulted when the page URL and storage say nothing.
 *
 * The bundle itself is only requested the first time the Reconciliation pane is
 * opened (`open()`), so cold start is untouched and the app's boot benchmark
 * does not pay for React unless the screen is actually visited.
 */
(function (root, factory) {
  "use strict";
  var api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  if (root) root.CAReactRecon = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";

  var SCREEN = "recon";
  var TARGET_ID = "pane-recon";
  var SCRIPT_SRC = "vendor/ui-react.js";
  var STORAGE_KEY = "ca.react.recon";
  var SHELL_TIMEOUT_MS = 2000;

  var REACT_VALUES = ["react", "new", "on", "1", "true", "yes"];
  var LEGACY_VALUES = ["legacy", "old", "off", "0", "false", "no"];

  function pick(value) {
    var text = String(value === null || value === undefined ? "" : value)
      .trim()
      .toLowerCase();
    if (REACT_VALUES.indexOf(text) !== -1) return "react";
    if (LEGACY_VALUES.indexOf(text) !== -1) return "legacy";
    return null;
  }

  function fromQuery(search) {
    try {
      return pick(new URLSearchParams(search || "").get("recon"));
    } catch (error) {
      return null;
    }
  }

  function fromStorage() {
    try {
      if (typeof window === "undefined" || !window.localStorage) return null;
      return pick(window.localStorage.getItem(STORAGE_KEY));
    } catch (error) {
      return null;
    }
  }

  /**
   * The decision that needs no shell: URL first, then storage. `null` means
   * "ask the desktop service", not "legacy".
   */
  function pageChoice() {
    if (typeof window === "undefined") return null;
    return fromQuery(window.location ? window.location.search : "") || fromStorage();
  }

  /* ---- resolved enablement, cached for the session ---------------------- */

  var resolved = null;
  var resolving = null;

  function shellFlag() {
    var api =
      typeof window !== "undefined" && window.pywebview ? window.pywebview.api : null;
    if (!api || typeof api.get_state !== "function") return Promise.resolve(null);

    return new Promise(function (resolve) {
      var settled = false;
      var timer = setTimeout(function () {
        finish(null);
      }, SHELL_TIMEOUT_MS);
      function finish(value) {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        resolve(value);
      }
      var call;
      try {
        call = api.get_state();
      } catch (error) {
        finish(null);
        return;
      }
      // A hung or slow get_state must not hold the legacy screen hostage. The
      // caller only waits once per session; a timeout means "legacy".
      Promise.resolve(call).then(
        function (state) {
          finish(state && state.ui_react_recon === true ? true : null);
        },
        function () {
          finish(null);
        },
      );
    });
  }

  /** Resolves true when the React screen should be used. Cached. */
  function enabled() {
    if (resolved !== null) return Promise.resolve(resolved);
    if (resolving) return resolving;

    var page = pageChoice();
    if (page) {
      resolved = page === "react";
      return Promise.resolve(resolved);
    }

    resolving = shellFlag().then(function (flag) {
      resolved = flag === true;
      resolving = null;
      return resolved;
    });
    return resolving;
  }

  /**
   * Synchronous view for diagnostics and for `app.js`'s pane guard. Before the
   * shell has been asked it returns the page/storage decision only, so callers
   * must not use it to decide whether to try React — use `open()` for that.
   */
  function active() {
    if (resolved !== null) return resolved;
    return pageChoice() === "react";
  }

  /** Pure decision function, kept for tests and for the README table. */
  function resolveChoice(search, storageValue) {
    return fromQuery(search) || pick(storageValue) || "legacy";
  }

  /* ---- bundle load ------------------------------------------------------ */

  var loading = null;

  function ensureBundle() {
    if (typeof window !== "undefined" && window.CAUiReact) {
      return Promise.resolve(window.CAUiReact);
    }
    if (loading) return loading;

    var inFlight = new Promise(function (resolve, reject) {
      if (typeof document === "undefined") {
        reject(new Error("There is no document to load the React bundle into."));
        return;
      }
      var script = document.createElement("script");
      script.src = SCRIPT_SRC;
      script.async = true;
      script.setAttribute("data-ca-react-bundle", SCREEN);
      script.onload = function () {
        var bundle = window.CAUiReact;
        if (bundle && typeof bundle.mountScreen === "function") resolve(bundle);
        else reject(new Error("The React bundle loaded but exposed no CAUiReact.mountScreen."));
      };
      script.onerror = function () {
        reject(new Error("The React bundle could not be loaded: " + SCRIPT_SRC));
      };
      document.head.appendChild(script);
    });

    loading = inFlight;
    // Either outcome clears the latch. A success is re-discovered from
    // window.CAUiReact, and a failure is retried on the next open rather than
    // leaving the screen broken for the rest of the session.
    inFlight.then(
      function () {
        if (loading === inFlight) loading = null;
      },
      function () {
        if (loading === inFlight) loading = null;
      },
    );
    return inFlight;
  }

  /* ---- mount ----------------------------------------------------------- */

  var mounted = false;

  /**
   * Mounts the React screen into the Reconciliation pane.
   *
   * The new root is built in a detached holder and only swapped into the pane
   * after the bundle has loaded and accepted the mount, so a failure leaves the
   * legacy header, tabs and body exactly where they were. Resolves `false`
   * rather than throwing, which lets the caller fall back to the legacy path.
   */
  function mountScreenNow() {
    if (typeof document === "undefined") return Promise.resolve(false);

    var pane = document.getElementById(TARGET_ID);
    if (!pane) return Promise.resolve(false);

    if (mounted && pane.getAttribute("data-ca-react-pane") === SCREEN) {
      return Promise.resolve(true);
    }

    return ensureBundle()
      .then(function (bundle) {
        var holder = document.createElement("div");
        holder.className = "ca-react-holder";

        // Throws here on an unknown screen or a missing mount API: at this
        // point the legacy pane has not been touched.
        bundle.mountScreen({ target: holder, screen: SCREEN });

        pane.replaceChildren(holder);
        pane.setAttribute("data-ca-react-pane", SCREEN);
        mounted = true;
        return true;
      })
      .catch(function (error) {
        if (typeof console !== "undefined" && console.error) {
          console.error(
            "[ca-react] The Reconciliation screen did not mount; the legacy screen stays in use.",
            error,
          );
        }
        return false;
      });
  }

  /**
   * Called by `app.js` when Reconciliation is opened. Resolves true only when
   * React is now on screen; false means "run the legacy path".
   */
  function open() {
    return enabled().then(function (on) {
      return on ? mountScreenNow() : false;
    });
  }

  /** True once React actually owns the pane (not merely "opted in"). */
  function ownsPane() {
    return mounted;
  }

  return {
    SCREEN: SCREEN,
    SCRIPT_SRC: SCRIPT_SRC,
    STORAGE_KEY: STORAGE_KEY,
    choice: function () {
      return pageChoice() || (resolved ? "react" : "legacy");
    },
    active: active,
    open: open,
    ownsPane: ownsPane,
    ensureBundle: ensureBundle,
    resolveChoice: resolveChoice,
    /** Test seam: forget the session decision so a test can start clean. */
    _resetForTests: function () {
      resolved = null;
      resolving = null;
      loading = null;
      mounted = false;
    },
  };
});
