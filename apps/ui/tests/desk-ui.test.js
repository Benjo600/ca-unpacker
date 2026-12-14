"use strict";

/* Behaviour tests for the desk-wide helpers in desk-ui.js.
   These run in node with no browser: every helper either is pure or takes the
   element it acts on, so the behaviour can be pinned without jsdom. */

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const {
  RAIL_PAGES,
  railPageForPane,
  railNavState,
  NO_PROFILE,
  profileCard,
  profilePanelBox,
  isBackdropClick,
  isEscapeKey,
  wireDialog,
  makeActivatable,
  previewGroupLabel,
  defaultReconScope,
} = require("../desk-ui.js");

const UI_DIR = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(UI_DIR, "index.html"), "utf8");
const appSource = fs.readFileSync(path.join(UI_DIR, "app.js"), "utf8");
const css = fs.readFileSync(path.join(UI_DIR, "styles.css"), "utf8");

/* ------------------------------------------------------------------ */
/* A minimal element good enough for the helpers that take one          */
/* ------------------------------------------------------------------ */

function makeElement(tag) {
  const element = {
    tagName: String(tag || "div").toUpperCase(),
    id: "",
    className: "",
    textContent: "",
    innerHTML: "",
    hidden: false,
    tabIndex: -1,
    attrs: {},
    listeners: {},
    setAttribute(name, value) {
      this.attrs[name] = String(value);
    },
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this.attrs, name)
        ? this.attrs[name]
        : null;
    },
    removeAttribute(name) {
      delete this.attrs[name];
    },
    addEventListener(type, handler) {
      (this.listeners[type] = this.listeners[type] || []).push(handler);
    },
    dispatch(type, event) {
      for (const handler of this.listeners[type] || []) handler(event || { type });
    },
    focus() {
      this.focused = (this.focused || 0) + 1;
    },
  };
  return element;
}

/* ------------------------------------------------------------------ */
/* 3. exactly one rail item is active                                  */
/* ------------------------------------------------------------------ */

assert.deepEqual(RAIL_PAGES, ["documents", "dashboard", "recon", "reports"]);

// Every desk pane maps to its rail page.
const expectedPage = {
  clients: "documents",
  periods: "documents",
  dump: "documents",
  dashboard: "dashboard",
  recon: "recon",
  reports: "reports",
  "": "documents",
  nothing: "documents",
};
for (const [pane, page] of Object.entries(expectedPage)) {
  assert.equal(railPageForPane(pane), page, `${pane || "(empty)"} -> ${page}`);
}

// Whatever the pane, exactly one item is active and the rest are not. This is
// the defect: Documents kept its accent bar while Dashboard was highlighted.
for (const pane of Object.keys(expectedPage)) {
  const state = railNavState(pane);
  const active = RAIL_PAGES.filter((name) => state[name]);
  assert.equal(active.length, 1, `${pane || "(empty)"} has exactly one active item`);
}

assert.deepEqual(railNavState("clients"), {
  documents: true,
  dashboard: false,
  recon: false,
  reports: false,
});
assert.deepEqual(railNavState("dashboard"), {
  documents: false,
  dashboard: true,
  recon: false,
  reports: false,
});
assert.deepEqual(railNavState("recon"), {
  documents: false,
  dashboard: false,
  recon: true,
  reports: false,
});
// A page name is accepted too, so callers can pass either.
assert.deepEqual(railNavState("documents"), railNavState("clients"));

/* ------------------------------------------------------------------ */
/* 1. the profile card reflects a save                                 */
/* ------------------------------------------------------------------ */

const emptyCard = profileCard({ profile: {} });
assert.equal(emptyCard.chosen, false);
assert.equal(emptyCard.summary, NO_PROFILE);
assert.equal(emptyCard.badge, "Not set");
assert.equal(emptyCard.tone, "");

// A GSTIN by itself is not a profile: treatment checks need a profession or an
// entity, so the badge must not claim one.
assert.equal(
  profileCard({ profile: { gst_registered: true, gstin: "27AAPFU0939F1ZV" } }).chosen,
  false
);

const saved = profileCard({
  profile: { profession_key: "trader", entity_type: "", gst_registered: true },
  profile_summary: "Trader · Proprietorship",
});
assert.equal(saved.chosen, true);
assert.equal(saved.badge, "Profile set");
assert.equal(saved.tone, "match");
assert.equal(saved.summary, "Trader · Proprietorship");

// A save response that carries only the submitted profile (no client, no
// summary) still paints a set profile instead of "No profile set".
const afterSave = profileCard({ profile: { profession_key: "trader" } });
assert.equal(afterSave.chosen, true);
assert.equal(afterSave.badge, "Profile set");
assert.equal(afterSave.summary, "Profile set");

// An entity alone is enough, and a bare profile object works too.
assert.equal(profileCard({ profile: { entity_type: "partnership" } }).chosen, true);
assert.equal(profileCard({ profession_key: "auditor" }).chosen, true);
assert.equal(profileCard(null).chosen, false);
assert.equal(profileCard({}).chosen, false);

/* ------------------------------------------------------------------ */
/* 2. the account panel stays inside the window                        */
/* ------------------------------------------------------------------ */

const tall = profilePanelBox({
  railRight: 288,
  anchorBottom: 760,
  panelWidth: 260,
  viewportWidth: 1280,
  viewportHeight: 800,
});
assert.ok(tall.maxHeight >= 180, "the panel keeps a usable height");
assert.ok(
  tall.bottom + tall.maxHeight <= 800 - 12,
  "bottom + height never exceed the visible window"
);
assert.ok(tall.left >= 12 && tall.left + 260 <= 1280 - 12, "the panel stays on screen");

// A short window: the panel is capped and scrolls, so its header is reachable.
const short = profilePanelBox({
  railRight: 288,
  anchorBottom: 300,
  panelWidth: 260,
  viewportWidth: 1000,
  viewportHeight: 360,
});
assert.ok(short.maxHeight >= 180);
assert.ok(short.bottom + short.maxHeight <= 360);

// A wide panel on a narrow window is pulled back to the left edge, never off it.
const narrow = profilePanelBox({
  railRight: 288,
  anchorBottom: 400,
  panelWidth: 260,
  viewportWidth: 420,
  viewportHeight: 600,
});
assert.ok(narrow.left >= 12);
assert.ok(narrow.left + 260 <= 420 - 12);

// The panel is allowed to scroll internally.
assert.match(
  css,
  /\.profile-panel\s*\{[^}]*max-height:[^;]*;[^}]*overflow-y:\s*auto;/,
  "the account panel is capped and scrolls inside itself"
);

/* ------------------------------------------------------------------ */
/* 4. modal: open, Esc, backdrop click, focus                          */
/* ------------------------------------------------------------------ */

assert.equal(isBackdropClick({}, {}), false);
assert.equal(isEscapeKey({ key: "Escape" }), true);
assert.equal(isEscapeKey({ key: "Esc" }), true);
assert.equal(isEscapeKey({ key: "Enter" }), false);
assert.equal(isEscapeKey(null), false);

const dialog = makeElement("dialog");
dialog.open = false;
dialog.showModal = () => {
  dialog.open = true;
};
dialog.close = () => {
  dialog.open = false;
};
const opener = makeElement("button");
const inside = makeElement("p");
const box = wireDialog(dialog, { returnFocus: opener, initialFocus: inside });

assert.equal(box.isOpen(), false);
box.open();
assert.equal(box.isOpen(), true);
assert.equal(dialog.open, true, "opening shows the dialog as a modal");
assert.equal(inside.focused, 1, "focus moves into the dialog");

// A click on the dialog element itself is a backdrop click.
dialog.dispatch("click", { target: dialog, type: "click" });
assert.equal(box.isOpen(), false);
assert.equal(opener.focused, 1, "focus returns to whatever opened it");

// A click on the dialog's content must not close it.
box.open();
dialog.dispatch("click", { target: inside, type: "click" });
assert.equal(box.isOpen(), true, "a click inside the dialog keeps it open");

// Esc arrives as a `cancel` event on the dialog.
let prevented = false;
dialog.dispatch("cancel", { type: "cancel", preventDefault: () => { prevented = true; } });
assert.equal(prevented, true, "the browser's own close is taken over");
assert.equal(box.isOpen(), false, "Esc closes the dialog");

// Closing twice is harmless, and the close button path goes through close().
box.close();
assert.equal(box.isOpen(), false);
assert.equal(wireDialog(null), null);

// The markup keeps a real close button (a form method="dialog" submit was the
// old path and lost focus).
assert.ok(html.includes('id="support-close"'), "the support summary has a Close button");
assert.match(
  html,
  /<dialog id="support-summary"[^>]*class="[^"]*modal-card/,
  "the support summary is styled as the same centred card as Settings"
);
assert.match(css, /\.support-dialog\s*\{[^}]*max-height:[^}]*overflow:\s*auto;/, "the dialog is capped and scrolls");
assert.match(css, /\.support-dialog::backdrop\s*\{[^}]+\}/, "the dialog dims the page behind it");

/* ------------------------------------------------------------------ */
/* 9. a clickable row is operable from the keyboard                    */
/* ------------------------------------------------------------------ */

const row = makeElement("div");
let activations = 0;
makeActivatable(row, () => {
  activations += 1;
}, { label: "Open October 2026" });

assert.equal(row.getAttribute("role"), "button", "the row announces itself as a button");
assert.equal(row.tabIndex, 0, "the row is in the tab order");
assert.equal(row.getAttribute("aria-label"), "Open October 2026");

row.dispatch("click", { type: "click" });
assert.equal(activations, 1, "a mouse click still works");

let enterPrevented = false;
row.dispatch("keydown", {
  key: "Enter",
  preventDefault: () => { enterPrevented = true; },
});
assert.equal(activations, 2, "Enter activates the row");
assert.equal(enterPrevented, true);

let spacePrevented = false;
row.dispatch("keydown", {
  key: " ",
  preventDefault: () => { spacePrevented = true; },
});
assert.equal(activations, 3, "Space activates the row");
assert.equal(spacePrevented, true, "Space does not scroll the pane");

row.dispatch("keydown", { key: "Tab", preventDefault() {} });
row.dispatch("keydown", { key: "a", preventDefault() {} });
assert.equal(activations, 3, "typing does not activate the row");

// A dead element is passed through rather than throwing.
assert.equal(makeActivatable(null, () => {}), null);

// The period row is a real button in the app, styled with its own focus ring.
assert.ok(appSource.includes('className = "period-open"'), "a month opens from a real button");
assert.match(
  appSource,
  /class="period-open"|className = "period-open"/,
  "the period row uses the period-open button"
);
assert.match(
  css,
  /#pane-periods \.period-open:focus-visible\s*\{[^}]*outline:/,
  "the month button has a visible focus ring"
);

/* ------------------------------------------------------------------ */
/* optional display_name on a preview group                            */
/* ------------------------------------------------------------------ */

assert.equal(previewGroupLabel({ filename: "bank.pdf" }), "bank.pdf");
assert.equal(
  previewGroupLabel({ display_name: "HDFC current account", filename: "bank.pdf" }),
  "HDFC current account"
);
assert.equal(
  previewGroupLabel({ display_name: "   ", filename: "bank.pdf" }),
  "bank.pdf",
  "a blank display_name falls through to the filename"
);
assert.equal(previewGroupLabel({}, "Fallback"), "Fallback");
assert.equal(previewGroupLabel({ label: "Register" }), "Register");
assert.equal(previewGroupLabel(null, "Kept"), "Kept");
assert.equal(previewGroupLabel(null), "");

/* ------------------------------------------------------------------ */
/* wiring in index.html                                                */
/* ------------------------------------------------------------------ */

assert.ok(html.includes('src="desk-ui.js" defer'), "desk-ui.js is loaded");
assert.ok(
  html.indexOf('src="desk-ui.js"') < html.indexOf('src="app.js"'),
  "desk-ui.js loads before app.js uses it"
);
/* ------------------------------------------------------------------ */
/* Reconciliation lands on where the user was                          */
/* ------------------------------------------------------------------ */

// The workspace lists periods newest first. Dec 2026 is the newest but holds no
// documents; Jul 2026 is the newest one that actually does.
const periods = [
  { id: 9, client_id: 3, label: "Dec 2026", file_count: 0 },
  { id: 7, client_id: 2, label: "Jul 2026", file_count: 4 },
  { id: 5, client_id: 2, label: "Jun 2026", file_count: 2 },
];

// A stored run on the empty month, the way a test client's older run used to
// decide the landing scope.
const staleRuns = [
  { id: 11, period_id: 9, client_name: "ZZ Stress Test Co", period_label: "Dec 2026" },
];

// 1. The client and month the user was just in win.
const fromContext = defaultReconScope({
  context: { clientId: 2, periodId: 7 },
  periods,
  runs: staleRuns,
});
assert.deepEqual(fromContext, {
  client_id: "2",
  period_id: "7",
  source: "context",
});

// The month knows its own client, even when the context only carries a period
// (a deep link from the dashboard), and string/number ids are interchangeable.
assert.deepEqual(
  defaultReconScope({ context: { periodId: "7" }, periods }),
  { client_id: "2", period_id: "7", source: "context" }
);
assert.equal(
  defaultReconScope({ context: { clientId: 2, periodId: "7" }, periods }).source,
  "context"
);

// 2. No context: the newest period that actually holds documents, never the
// newest period overall (which may be an empty one).
assert.deepEqual(defaultReconScope({ periods }), {
  client_id: "2",
  period_id: "7",
  source: "newest-with-documents",
});
assert.equal(defaultReconScope({ periods: [periods[0]] }).source, "none");

// 3. A stored run never overrides either rule: it is history, and its month may
// not even hold documents any more.
const staleOnly = defaultReconScope({ periods, runs: staleRuns });
assert.equal(staleOnly.period_id, "7", "the stale run's month does not win");
assert.equal(staleOnly.source, "newest-with-documents");
assert.equal(
  defaultReconScope({ context: { clientId: 2, periodId: 7 }, periods, runs: staleRuns })
    .period_id,
  "7",
  "the stale run cannot outrank a live context"
);
// With documents everywhere gone, the scope stays empty rather than opening on
// a run's dead month.
assert.deepEqual(
  defaultReconScope({ periods: [{ id: 9, client_id: 3, file_count: 0 }], runs: staleRuns }),
  { client_id: "", period_id: "", source: "none" }
);

// A client with no month scopes the client and leaves the month open: guessing
// a month would invent context the user never gave.
assert.deepEqual(defaultReconScope({ context: { clientId: 3 }, periods }), {
  client_id: "3",
  period_id: "",
  source: "context-client",
});

// A context month that is no longer offered falls back to the client, not to an
// id the period select cannot show.
assert.deepEqual(defaultReconScope({ context: { clientId: 3, periodId: 999 }, periods }), {
  client_id: "3",
  period_id: "",
  source: "context-client",
});

// Degenerate inputs are harmless.
assert.deepEqual(defaultReconScope(), { client_id: "", period_id: "", source: "none" });
assert.deepEqual(defaultReconScope({ periods: null, context: null }), {
  client_id: "",
  period_id: "",
  source: "none",
});

// ---- wiring: the desk passes the context, the module asks the helper ------

const reconSource = fs.readFileSync(path.join(UI_DIR, "recon-centre.js"), "utf8");
assert.ok(
  reconSource.includes("defaultReconScope("),
  "recon-centre.js asks the shared helper where to land"
);
assert.equal(
  /scopeToLatestPeriod/.test(reconSource),
  false,
  "the run-based default is gone"
);
assert.match(
  reconSource,
  /context:\s*reconDeskContext\(\)|context:\s*config\.context|config\.context/,
  "recon-centre.js consumes the desk context"
);
assert.ok(
  appSource.includes("context: reconDeskContext()"),
  "app.js hands Reconciliation the client and month it was last in"
);
assert.match(
  appSource,
  /function reconDeskContext\(\)[\s\S]{0,600}sameClient/,
  "a month from another client is not passed as the month the user was in"
);

console.log("desk-ui behavior tests passed");

const { monthlyUsageText } = require("../desk-ui.js");
const rolloverUsage = monthlyUsageText({
  used: 1, limit: 100, month: "2027-01", signedIn: true, pending: 7, heldFromPreviousMonths: 5,
});
assert.equal(rolloverUsage.text, "1 of 100 files imported · 2027-01 UTC · 2 waiting to sync · 5 held from earlier months");
assert.match(rolloverUsage.title, /firm-wide monthly usage across connected devices/i);
assert.equal(monthlyUsageText({ used: 23, limit: null, month: "2027-01", signedIn: true }).text,
  "23 files imported · 2027-01 UTC · unlimited plan");
assert.doesNotMatch(monthlyUsageText({ used: 0, limit: 100, month: "2026-12", signedIn: false }).text, /UTC/);
assert.equal(monthlyUsageText({ used: 0, limit: 0, signedIn: true, suspended: true }).text,
  "Account suspended. File import is blocked.");
