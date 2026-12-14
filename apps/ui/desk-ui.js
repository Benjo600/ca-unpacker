/* CA Unpacker — small, dependency-free UI behaviours shared by app.js.
   Everything here is pure or takes the element it acts on, so node can pin the
   behaviour without a browser (see tests/desk-ui.test.js). */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.CADeskUI = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  /* ------------------------------------------------------------------ */
  /* Rail navigation                                                     */
  /* ------------------------------------------------------------------ */

  // The four practice pages in the left rail. The three sub-screens
  // (periods, document workspace, dashboard) belong to one of these.
  const RAIL_PAGES = ["documents", "dashboard", "recon", "reports"];

  const PANE_RAIL_PAGE = {
    clients: "documents",
    periods: "documents",
    dump: "documents",
    dashboard: "dashboard",
    recon: "recon",
    reports: "reports",
  };

  function railPageForPane(pane) {
    const key = String(pane || "").trim();
    return PANE_RAIL_PAGE[key] || "documents";
  }

  // Exactly one rail item is ever current. Returning the whole map (instead of
  // a single id) lets the caller clear a stale marker left by any other item,
  // which is how two items used to look active at once.
  function railNavState(page) {
    const active = railPageForPane(page);
    const state = {};
    for (const name of RAIL_PAGES) state[name] = name === active;
    return state;
  }

  /* ------------------------------------------------------------------ */
  /* Client profile card                                                 */
  /* ------------------------------------------------------------------ */

  const NO_PROFILE = "No profile set. Pick a profession to turn on treatment checks.";

  // A GSTIN alone is not a profile: the badge promises treatment checks, and
  // those need a profession or an entity type. Accepts either a client (with a
  // `.profile`) or a bare profile object, so a save response that only carries
  // the profile still renders correctly.
  function profileCard(client) {
    const source = client || {};
    const profile =
      source.profile && typeof source.profile === "object" ? source.profile : source;
    const chosen = Boolean(
      String(profile.profession_key || "").trim() ||
        String(profile.entity_type || "").trim()
    );
    return {
      chosen: chosen,
      summary: chosen
        ? String(source.profile_summary || "").trim() || "Profile set"
        : NO_PROFILE,
      badge: chosen ? "Profile set" : "Not set",
      tone: chosen ? "match" : "",
    };
  }

  /* ------------------------------------------------------------------ */
  /* Account panel placement                                             */
  /* ------------------------------------------------------------------ */

  // The docket is fixed beside the rail. Its bottom edge follows the account
  // button, so a tall panel (two-factor, updates, usage) used to grow past the
  // top of the window and lose its header. Cap it to the space that is actually
  // visible and let the panel scroll inside itself.
  function profilePanelBox(metrics) {
    const m = metrics || {};
    const gutter = Number.isFinite(m.gutter) ? m.gutter : 12;
    const viewportWidth = Math.max(0, Number(m.viewportWidth) || 0);
    const viewportHeight = Math.max(0, Number(m.viewportHeight) || 0);
    const panelWidth = Math.max(0, Number(m.panelWidth) || 260);
    const railRight = Number.isFinite(m.railRight) ? m.railRight : 0;
    const anchorBottom = Number.isFinite(m.anchorBottom) ? m.anchorBottom : 0;
    const minimum = Number.isFinite(m.minimum) ? m.minimum : 180;

    const roomBelow = Math.max(0, viewportHeight - anchorBottom);
    const highestBottom = Math.max(gutter, viewportHeight - minimum - gutter);
    const bottom = Math.min(Math.max(gutter, roomBelow), highestBottom);
    const left = Math.min(
      Math.max(gutter, railRight + gutter),
      Math.max(gutter, viewportWidth - panelWidth - gutter)
    );
    // A docket, not a wall: the panel never needs the whole window, and a
    // taller one hides the page it belongs to. Small screens still get their
    // available height, and the panel scrolls inside itself.
    const maxHeight = Math.min(
      560,
      Math.max(minimum, viewportHeight - bottom - gutter)
    );
    return {
      left: Math.round(left),
      bottom: Math.round(bottom),
      maxHeight: Math.round(maxHeight),
    };
  }

  /* ------------------------------------------------------------------ */
  /* Dialogs                                                             */
  /* ------------------------------------------------------------------ */

  function isBackdropClick(dialog, target) {
    return Boolean(dialog) && target === dialog;
  }

  function isEscapeKey(event) {
    if (!event) return false;
    const key = event.key || event.code || "";
    return key === "Escape" || key === "Esc";
  }

  // A centred modal: dimmed backdrop (the <dialog> element's own ::backdrop),
  // focus moved in on open and back where it came from on close, and Esc plus a
  // click on the backdrop closing it. Returns the controller the caller uses.
  function wireDialog(dialog, options) {
    if (!dialog) return null;
    const opts = options || {};
    let returnTo = null;

    function isOpen() {
      return Boolean(dialog.open);
    }

    function open() {
      if (isOpen()) return;
      returnTo =
        opts.returnFocus ||
        (typeof document !== "undefined" ? document.activeElement : null);
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.open = true;
      const first = opts.initialFocus;
      if (first && typeof first.focus === "function") first.focus();
    }

    function close() {
      if (!isOpen()) return;
      if (typeof dialog.close === "function") dialog.close();
      else dialog.open = false;
      const target = returnTo;
      returnTo = null;
      if (target && typeof target.focus === "function") target.focus();
    }

    // Esc: the browser fires `cancel` on the dialog itself.
    dialog.addEventListener("cancel", (event) => {
      event.preventDefault();
      close();
    });
    // A click that lands on the dialog element (not on its content) is the
    // backdrop.
    dialog.addEventListener("click", (event) => {
      if (isBackdropClick(dialog, event.target)) close();
    });

    return { open, close, isOpen };
  }

  /* ------------------------------------------------------------------ */
  /* Keyboard-operable rows                                              */
  /* ------------------------------------------------------------------ */

  const ACTIVATION_KEYS = ["Enter", " ", "Spacebar"];

  // A row (or any non-button element) that opens something must answer to a
  // keyboard as well as a mouse: button semantics, a tab stop, Enter and Space,
  // and the shared focus ring that every `:focus-visible` control already gets.
  function makeActivatable(element, activate, options) {
    if (!element) return element;
    const opts = options || {};
    element.setAttribute("role", "button");
    element.tabIndex = opts.tabIndex === undefined ? 0 : opts.tabIndex;
    if (opts.label) element.setAttribute("aria-label", opts.label);
    element.addEventListener("click", (event) => activate(event));
    element.addEventListener("keydown", (event) => {
      const key = (event && event.key) || "";
      if (ACTIVATION_KEYS.indexOf(key) === -1) return;
      // Space would scroll the pane and Enter would submit an enclosing form.
      if (typeof event.preventDefault === "function") event.preventDefault();
      activate(event);
    });
    return element;
  }

  /* ------------------------------------------------------------------ */
  /* Preview groups                                                      */
  /* ------------------------------------------------------------------ */

  // The engine may soon name a preview group itself (a friendly label instead
  // of the raw filename). Use it when it is there, fall back to the filename,
  // then to whatever label the call site already had.
  function previewGroupLabel(group, fallback) {
    if (!group) return String(fallback || "").trim();
    const candidates = [group.display_name, group.filename, group.label, group.name, fallback];
    for (const candidate of candidates) {
      const text = String(candidate == null ? "" : candidate).trim();
      if (text) return text;
    }
    return "";
  }

  /* ------------------------------------------------------------------ */
  /* Reconciliation landing scope                                        */
  /* ------------------------------------------------------------------ */

  function idText(value) {
    if (value === null || value === undefined) return "";
    const text = String(value).trim();
    return text === "0" ? "" : text;
  }

  // Where Reconciliation lands when it opens.
  //
  // `context` is the client and month the user was just working in, as the desk
  // knows it. That context decides the scope: a period left in the filters by
  // an earlier visit used to outrank it, so a CA who had been in Sharma
  // Textiles / Jul 2026 opened Reconciliation on another client's old month and
  // had to re-pick their own client every time.
  //
  // With no context the landing view is the newest period that actually holds
  // documents, so the figures are one client's month rather than a lifetime
  // aggregate across every client and year.
  //
  // Stored runs are deliberately not consulted. A run is history: it may name a
  // month whose documents have since gone, and it must never outrank either the
  // context or a period that is live now. Callers still pass `runs` in the
  // input; ignoring it is the point.
  //
  // `periods` keeps the order the caller gives it (the workspace lists newest
  // first). Ids come back as strings so they can be written straight into the
  // filter selects.
  function defaultReconScope(input) {
    const source = input || {};
    const context = source.context || {};
    const periods = (source.periods || [])
      .filter((period) => period && idText(period.id))
      .map((period) => ({
        id: idText(period.id),
        client_id: idText(period.client_id),
        file_count: Number(period.file_count) || 0,
      }));

    const contextPeriodId = idText(context.periodId);
    const contextClientId = idText(context.clientId);

    if (contextPeriodId) {
      const match = periods.find((period) => period.id === contextPeriodId);
      if (match) {
        // The month knows its own client; that is more trustworthy than a
        // client id that may have moved on since the month was opened.
        return {
          client_id: match.client_id || contextClientId,
          period_id: match.id,
          source: "context",
        };
      }
    }
    if (contextClientId) {
      // A client with no month: scope the client, leave the month open. Guessing
      // a month here would be inventing context the user did not give.
      return { client_id: contextClientId, period_id: "", source: "context-client" };
    }
    const withDocuments = periods.find((period) => period.file_count > 0);
    if (withDocuments) {
      return {
        client_id: withDocuments.client_id,
        period_id: withDocuments.id,
        source: "newest-with-documents",
      };
    }
    return { client_id: "", period_id: "", source: "none" };
  }

  function monthlyUsageText({ used, limit, month, signedIn, pending = 0, heldFromPreviousMonths = 0, suspended = false }) {
    const period = /^\d{4}-\d{2}$/.test(month || "") ? `${month}${signedIn ? " UTC" : ""}` : "this month";
    const title = signedIn
      ? "Firm-wide monthly usage across connected devices. Counts may differ until pending imports sync."
      : "Monthly files imported on this PC.";
    if (suspended) return { text: "Account suspended. File import is blocked.", title };
    const count = Number(used) || 0;
    let text = limit == null
      ? `${count} files imported · ${period} · unlimited plan`
      : `${count} of ${limit} files imported · ${period}`;
    const held = Math.max(0, Number(heldFromPreviousMonths) || 0);
    const syncing = Math.max(0, (Number(pending) || 0) - held);
    if (syncing) text += ` · ${syncing} waiting to sync`;
    if (held) text += ` · ${held} held from earlier months`;
    return { text, title };
  }

  return {
    RAIL_PAGES,
    monthlyUsageText,
    railPageForPane,
    railNavState,
    NO_PROFILE,
    profileCard,
    profilePanelBox,
    isBackdropClick,
    isEscapeKey,
    wireDialog,
    ACTIVATION_KEYS,
    makeActivatable,
    previewGroupLabel,
    defaultReconScope,
  };
});
