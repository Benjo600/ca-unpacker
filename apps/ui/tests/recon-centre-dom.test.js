"use strict";

/*
 * Behaviour tests for the Reconciliation Control Centre layers.
 *
 * The module is a browser IIFE that talks to a fake pywebview bridge. A tiny
 * DOM stand-in runs the real recon-centre.js in a Node VM so the tests cover
 * the actual wire-up: Esc only closes the topmost layer, manual match closes
 * the Investigate drawer, notes refresh it, and export refusal asks consent
 * before retrying.
 */

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const flush = async () => {
  for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setImmediate(resolve));
};

class FakeClassList {
  constructor(el) { this.el = el; }
  _set() { return new Set(String(this.el.className || "").split(/\s+/).filter(Boolean)); }
  _save(set) { this.el.className = [...set].join(" "); }
  add(...names) { const set = this._set(); for (const name of names) set.add(name); this._save(set); }
  remove(...names) { const set = this._set(); for (const name of names) set.delete(name); this._save(set); }
  contains(name) { return this._set().has(name); }
  toggle(name, force) {
    const set = this._set();
    const on = force === undefined ? !set.has(name) : Boolean(force);
    if (on) set.add(name); else set.delete(name);
    this._save(set);
    return on;
  }
}

class FakeNode {
  constructor(tag, text) {
    this.tagName = tag ? String(tag).toUpperCase() : "#TEXT";
    this.tag = tag || null;
    this.nodeType = tag ? 1 : 3;
    this.children = [];
    this.parentNode = null;
    this.attributes = {};
    this.style = {};
    this.dataset = {};
    this.handlers = {};
    this.className = "";
    this.classList = new FakeClassList(this);
    this._text = text === undefined || text === null ? "" : String(text);
    this.id = "";
    this.title = "";
    this.value = "";
    this.checked = false;
    this.disabled = false;
    this.hidden = false;
    this.open = false;
    this.type = "";
  }
  get firstChild() { return this.children[0] || null; }
  get textContent() {
    if (this.nodeType === 3) return this._text;
    return this.children.map((child) => child.textContent).join("");
  }
  set textContent(value) {
    if (this.nodeType === 3) { this._text = String(value); return; }
    this.children = [];
    if (value !== "" && value !== null && value !== undefined) this.append(String(value));
  }
  set innerHTML(value) {
    this.children = [];
    if (value) this.append(String(value));
  }
  append(...items) {
    for (const item of items) {
      const child = item instanceof FakeNode ? item : new FakeNode(null, item);
      child.parentNode = this;
      this.children.push(child);
    }
  }
  removeChild(child) {
    const index = this.children.indexOf(child);
    if (index !== -1) this.children.splice(index, 1);
    child.parentNode = null;
  }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  contains(node) {
    if (node === this) return true;
    return this.children.some((child) => child.contains(node));
  }
  setAttribute(name, value) {
    this.attributes[name] = value;
    if (name === "id") this.id = String(value);
    if (name === "title") this.title = String(value);
    if (name === "hidden") this.hidden = true;
    if (name === "disabled") this.disabled = true;
    if (name === "type") this.type = String(value);
  }
  removeAttribute(name) { delete this.attributes[name]; if (name === "hidden") this.hidden = false; }
  getAttribute(name) { return this.attributes[name]; }
  addEventListener(type, handler) { (this.handlers[type] ||= []).push(handler); }
  removeEventListener(type, handler) {
    this.handlers[type] = (this.handlers[type] || []).filter((fn) => fn !== handler);
  }
  dispatch(type, props) {
    const event = {
      type,
      target: this,
      currentTarget: this,
      defaultPrevented: false,
      _stopped: false,
      _immediate: false,
      preventDefault() { this.defaultPrevented = true; },
      stopPropagation() { this._stopped = true; },
      stopImmediatePropagation() { this._immediate = true; this._stopped = true; },
    };
    if (props) Object.assign(event, props);
    for (const handler of [...(this.handlers[type] || [])]) {
      handler(event);
      if (event._immediate) break;
    }
    return event;
  }
  click() { return this.dispatch("click"); }
  focus() { if (doc) doc.activeElement = this; }
  closest() { return null; }
  querySelectorAll() { return []; }
  querySelector() { return null; }
}

let doc = null;

function all(root, predicate, out = []) {
  if (!root || root.nodeType !== 1) return out;
  if (predicate(root)) out.push(root);
  for (const child of root.children) all(child, predicate, out);
  return out;
}

function byClass(root, token) {
  return all(root, (el) => String(el.className || "").split(/\s+/).includes(token));
}

function elements(root) {
  return all(root, () => true);
}

function buttonByText(root, text) {
  return all(root, (el) => el.tagName === "BUTTON" && el.textContent.trim() === text)[0] || null;
}

function overlays() {
  return all(doc.body, (el) => el.classList.contains("rc-overlay"));
}

function makeDocument() {
  const staticEls = {};
  for (const id of ["recon-tabs", "recon-refresh", "recon-run-button", "recon-export-button",
    "recon-centre", "recon-page-error", "recon-scope"]) {
    staticEls[id] = new FakeNode(id === "recon-tabs" ? "nav" : id === "recon-centre" ? "div" : "button");
    staticEls[id].id = id;
  }
  const d = {
    readyState: "complete",
    activeElement: null,
    handlers: {},
    createElement(tag) { return new FakeNode(tag); },
    createTextNode(text) { return new FakeNode(null, text); },
    addEventListener(type, handler) { (this.handlers[type] ||= []).push(handler); },
    removeEventListener(type, handler) {
      this.handlers[type] = (this.handlers[type] || []).filter((fn) => fn !== handler);
    },
    getElementById(id) {
      if (staticEls[id]) return staticEls[id];
      return all(this.body, (el) => el.id === id)[0] || null;
    },
    querySelector(selector) { return this.querySelectorAll(selector)[0] || null; },
    querySelectorAll(selector) {
      if (selector.startsWith(".")) {
        const cls = selector.slice(1);
        return all(this.body, (el) => el.classList.contains(cls));
      }
      return [];
    },
    contains(node) { return Boolean(node) && (node === this.body || this.body.contains(node)); },
    dispatchKey(key) {
      const event = {
        type: "keydown", key, defaultPrevented: false, _stopped: false, _immediate: false,
        preventDefault() { this.defaultPrevented = true; },
        stopPropagation() { this._stopped = true; },
        stopImmediatePropagation() { this._immediate = true; this._stopped = true; },
      };
      for (const handler of [...(this.handlers.keydown || [])]) {
        handler(event);
        if (event._immediate) break;
      }
      return event;
    },
  };
  d.body = new FakeNode("body");
  for (const el of Object.values(staticEls)) d.body.append(el);
  d.activeElement = d.body;
  return d;
}

function buildHarness(apiOverrides = {}) {
  doc = makeDocument();
  const log = { decide: [], addNote: [], exportCalls: 0, ackCalls: 0, matchCalls: 0 };
  const acme = {
    row_id: 10, reference: "ACME/26-27/0142", party: "Acme Traders", date: "2026-07-12",
    amount: 11800, currency: "INR", file_id: 11, file_name: "Tax_Invoice_Acme.pdf",
    source_page: 1, source_bbox: "",
  };
  const pur = {
    row_id: 8, reference: "PUR-88", party: "Acme Traders", date: "2026-07-12",
    amount: 11800, currency: "INR", file_id: 12, file_name: "Tally_Daybook.xml",
    source_page: 1, source_bbox: "",
  };

  let run = {
    id: 1, run_uuid: "fc443bff3bb147b995d456fd190c973e", status: "completed",
    completion_status: "completed_with_exceptions",
    workflow_label: "Purchase Invoices vs Purchase Register",
    client_name: "Sunrise Traders LLP", period_label: "Dec 2026", financial_year: "2026-27",
    ruleset_version: 1, completed_at: "2026-12-19T06:12:45Z",
    totals: {
      records_processed: 2, left_rows: 1, right_rows: 1, matched_records: 0,
      unmatched_records: 2, proposed_records: 0, duplicate_records: 0,
      amount_discrepancies: 0, open_exceptions: 3, total_exceptions: 3, match_rate: 0,
    },
    source_files: [], source_dataset_ids: { left: [], right: [] },
  };
  let rows = [
    {
      id: 2, classification: "unmatched", status: "unmatched", match_type: "none",
      confidence: 0, left: [], right: [pur], left_amount: null, right_amount: 11800,
      difference_amount: 0,
      exceptions: [{ category: "unmatched_transaction", category_label: "Unmatched transaction", status: "open" }],
    },
    {
      id: 1, classification: "unmatched", status: "unmatched", match_type: "none",
      confidence: 0, left: [acme], right: [], left_amount: 11800, right_amount: null,
      difference_amount: 0, exceptions: [],
    },
  ];
  let noteText = "";
  let exportWarningPending = true;
  let ackResult = { ok: true, required: false };

  const api = {
    async get_recon_run() { return { ok: true, ...run }; },
    async get_recon_run_rows() { return { ok: true, rows, total: rows.length, page: 1, pages: 1 }; },
    async get_recon_match(matchId) {
      log.matchCalls += 1;
      const row = rows.find((item) => item.id === matchId) || rows[0];
      return {
        ok: true,
        match: {
          ...row,
          explanation: row.classification === "unmatched"
            ? "No matching record was found in the source dataset. Possible unpresented cheque: the books record the payment but the bank has not yet shown it."
            : "Matched manually by the reviewer.",
          tolerances: [], exception_categories: [], candidates: [], allocations: [],
        },
        run,
        exceptions: [],
        previous_attempts: [],
        audit: noteText ? [{ action: "note_added", actor: "local user", created_at: "2026-12-19T06:21:27Z", reason: noteText }] : [],
      };
    },
    async recon_decide(payload) {
      log.decide.push(payload);
      if (payload.action === "manual_match") {
        run = {
          ...run,
          completion_status: "completed",
          totals: { ...run.totals, matched_records: 2, unmatched_records: 0, open_exceptions: 0, match_rate: 100 },
        };
        rows = [{
          id: 3, classification: "manual", status: "manual", match_type: "manual",
          confidence: 100, left: [acme], right: [pur], left_amount: 11800,
          right_amount: 11800, difference_amount: 0, exceptions: [],
        }];
      }
      return { ok: true, result: {} };
    },
    async recon_add_note(payload) {
      log.addNote.push(payload);
      noteText = payload.note;
      return { ok: true };
    },
    async get_source_crop() { return { ok: true, data_url: "data:image/png;base64,AA==" }; },
    async export_recon_run() {
      log.exportCalls += 1;
      if (exportWarningPending) {
        return {
          ok: false, export_warning_required: true,
          error: "Client packs saved outside the app library are not encrypted. Review the sharing notice before writing this pack.",
        };
      }
      return { ok: true, export: { xlsx: "C:\\out\\run.xlsx", pdf: "C:\\out\\run.pdf", folder: "C:\\out" } };
    },
    async acknowledge_export_warning() {
      log.ackCalls += 1;
      if (ackResult.ok) exportWarningPending = false;
      return ackResult;
    },
    ...apiOverrides,
  };
  const win = { pywebview: { api } };
  const context = vm.createContext({
    window: win,
    document: doc,
    Node: FakeNode,
    console,
    setTimeout: () => 1,
    clearTimeout: () => {},
    setInterval: () => 1,
    clearInterval: () => {},
  });
  const source = fs.readFileSync(path.join(__dirname, "../recon-centre.js"), "utf8");
  vm.runInContext(source, context, { filename: "recon-centre.js" });
  return { win, log, api };
}

function clickFocused(el) {
  assert.ok(el, "expected a clickable element");
  el.focus();
  el.click();
}

async function waitForRun(win) {
  await win.CAReconCentre.openRun(1);
  await flush();
}

async function openDrawerFor(element) {
  const button = buttonByText(element, "Investigate");
  assert.ok(button, "row has an Investigate button");
  clickFocused(button);
  await flush();
  assert.equal(overlays().length, 1);
  assert.ok(overlays()[0].classList.contains("rc-drawer-overlay"));
}

async function testEscClosesOnlyTopLayer() {
  const { win } = buildHarness();
  await waitForRun(win);
  const row = all(doc.getElementById("recon-centre"), (el) => el.tagName === "TR" && el.textContent.includes("PUR-88"))[0];
  assert.ok(row, "PUR-88 row is rendered");
  await openDrawerFor(row);
  assert.equal(doc.body.classList.contains("rc-modal-open"), true);

  const showSource = buttonByText(doc.body, "Show source page");
  clickFocused(showSource);
  await flush();
  assert.equal(overlays().length, 2, "source modal stacks over the drawer");
  assert.ok(overlays()[1].classList.contains("rc-modal-overlay"));

  // One Esc closes only the crop modal; the drawer and body class stay.
  doc.dispatchKey("Escape");
  assert.equal(overlays().length, 1);
  assert.ok(overlays()[0].classList.contains("rc-drawer-overlay"));
  assert.equal(doc.body.classList.contains("rc-modal-open"), true);
  assert.equal(doc.activeElement, showSource, "focus returns to the drawer control");

  // Second Esc closes the drawer and restores body class and focus.
  const investigate = buttonByText(doc.getElementById("recon-centre"), "Investigate");
  doc.dispatchKey("Escape");
  assert.equal(overlays().length, 0);
  assert.equal(doc.body.classList.contains("rc-modal-open"), false);
  assert.ok(doc.activeElement === investigate || doc.activeElement === row,
    "focus returns to a workbench control (got " + (doc.activeElement && (doc.activeElement.tagName + ":" + doc.activeElement.textContent.slice(0, 30))) + ")");
}

async function testNoteRefreshReplacesDrawer() {
  const { win, log } = buildHarness();
  await waitForRun(win);
  const row = all(doc.getElementById("recon-centre"), (el) => el.tagName === "TR" && el.textContent.includes("PUR-88"))[0];
  await openDrawerFor(row);

  clickFocused(buttonByText(doc.body, "Add note"));
  await flush();
  assert.equal(overlays().length, 2, "note modal stacks over drawer");
  const noteModal = overlays()[1];
  const textarea = all(noteModal, (el) => el.tagName === "TEXTAREA")[0];
  const note = "Checked invoice ACME and Tally PUR-88: same date and amount.";
  textarea.value = note;
  clickFocused(buttonByText(noteModal, "Save note"));
  await flush();
  await flush();

  assert.equal(log.addNote.length, 1);
  assert.equal(log.addNote[0].match_id, 2);
  assert.equal(log.addNote[0].note, note);
  assert.equal(doc.getElementById("recon-centre").textContent.includes(note), false, "workbench itself does not hold the note");
  assert.equal(overlays().length, 1, "old drawer was replaced, not left underneath");
  assert.ok(overlays()[0].classList.contains("rc-drawer-overlay"));
  assert.match(overlays()[0].textContent, /Note Added/);
  assert.ok(overlays()[0].textContent.includes(note), "reopened drawer shows the saved audit note");
  assert.equal(doc.body.classList.contains("rc-modal-open"), true);
}

async function testManualMatchClosesDrawerAndUpdatesWorkbench() {
  const { win, log } = buildHarness();
  await waitForRun(win);
  const row = all(doc.getElementById("recon-centre"), (el) => el.tagName === "TR" && el.textContent.includes("PUR-88"))[0];
  await openDrawerFor(row);

  clickFocused(buttonByText(doc.body, "Find counterpart"));
  await flush();
  assert.equal(overlays().length, 1, "Investigate drawer closed when Manual match opened");
  assert.ok(overlays()[0].classList.contains("rc-modal-overlay"), "only the Manual match modal remains");
  const modal = overlays()[0];
  assert.ok(modal.textContent.includes("Manual match"));
  assert.ok(modal.textContent.includes("Fixed record ID(s)"), "the fixed value is labelled as a record ID, not a count of ten");
  assert.equal(modal.textContent.includes("Fixed records"), false, "the misleading 'Fixed records 10' label is gone");

  const checkbox = all(modal, (el) => el.tagName === "INPUT" && el.type === undefined)[0]
    || all(modal, (el) => el.tagName === "INPUT" && el.getAttribute("type") === "checkbox")[0];
  assert.ok(checkbox, "candidate checkbox exists");
  checkbox.checked = true;
  checkbox.dispatch("change");
  const reason = all(modal, (el) => el.tagName === "TEXTAREA")[0];
  const text = "Same date and same amount (Rs 11,800) as Acme invoice ACME/26-27/0142.";
  reason.value = text;
  clickFocused(buttonByText(modal, "Save manual match"));
  await flush();
  await flush();

  assert.equal(log.decide.length, 1);
  assert.equal(log.decide[0].action, "manual_match");
  assert.deepEqual([...log.decide[0].left_ids], [10]);
  assert.deepEqual([...log.decide[0].right_ids], [8]);
  assert.equal(log.decide[0].reason, text);
  assert.equal(overlays().length, 0, "no stale drawer or modal remains after save");
  assert.equal(doc.body.classList.contains("rc-modal-open"), false);
  const bodyText = doc.body.textContent;
  assert.ok(bodyText.includes("Manual match saved to the audit trail."));
  assert.ok(doc.getElementById("recon-centre").textContent.includes("Manual"), "workbench refreshed to MANUAL match");
  assert.ok(bodyText.includes("₹11,800.00"));
}

async function testManualMatchCancelAlsoLeavesNoStaleDrawer() {
  const { win, log } = buildHarness();
  await waitForRun(win);
  const row = all(doc.getElementById("recon-centre"), (el) => el.tagName === "TR" && el.textContent.includes("PUR-88"))[0];
  await openDrawerFor(row);
  clickFocused(buttonByText(doc.body, "Find counterpart"));
  await flush();
  clickFocused(buttonByText(overlays()[0], "Cancel"));
  await flush();
  assert.equal(log.decide.length, 0);
  assert.equal(overlays().length, 0, "cancelling manual match does not resurrect a stale drawer");
  assert.equal(doc.body.classList.contains("rc-modal-open"), false);
}

async function testExportWarningConsentFlow() {
  const { win, log } = buildHarness();
  await waitForRun(win);

  // First call is refused: ask for consent, cancel writes nothing.
  let pending = win.CAReconCentre.exportRun(1);
  await flush();
  assert.equal(log.exportCalls, 1);
  assert.equal(overlays().length, 1);
  let modal = overlays()[0];
  assert.ok(modal.textContent.includes("Export outside the library"));
  assert.match(modal.textContent, /not encrypted/i);
  assert.match(modal.textContent, /GSTIN/);
  clickFocused(buttonByText(modal, "Cancel"));
  await pending;
  await flush();
  assert.equal(log.exportCalls, 1, "cancel does not call export again");
  assert.equal(log.ackCalls, 0, "cancel does not persist an acknowledgement");
  assert.equal(overlays().length, 0);
  assert.ok(doc.body.textContent.includes("Export cancelled. Nothing was written."));

  // Accepting: a failed acknowledgement keeps the modal open and shows why.
  pending = win.CAReconCentre.exportRun(1);
  await flush();
  modal = overlays()[0];
  const accept = buttonByText(modal, "I understand — export");
  assert.ok(accept, "consent action uses clear wording");
  // The harness only exposes ackResult through the closure, so start with the
  // happy path and cover a failed acknowledgement through a second harness.
  clickFocused(accept);
  await pending;
  await flush();
  assert.equal(log.ackCalls, 1);
  assert.equal(log.exportCalls, 3, "export retried only after acceptance");
  assert.equal(overlays().length, 1);
  assert.ok(overlays()[0].textContent.includes("Reconciliation export created"));
  assert.ok(overlays()[0].textContent.includes("C:\\out\\run.xlsx"));
  clickFocused(buttonByText(overlays()[0], "Close"));
  assert.equal(overlays().length, 0);
}

async function testFailedAcknowledgementKeepsConsentOpen() {
  // A tiny bridge override: the first acknowledgement fails, the second works.
  const harness = buildHarness();
  let ackCalls = 0;
  let exported = 0;
  let warningPending = true;
  harness.api.acknowledge_export_warning = async () => {
    ackCalls += 1;
    if (ackCalls === 1) return { ok: false, error: "Could not save the export notice acknowledgement." };
    warningPending = false;
    return { ok: true, required: false };
  };
  harness.api.export_recon_run = async () => {
    if (warningPending) {
      return { ok: false, export_warning_required: true, error: "Client packs saved outside the app library are not encrypted." };
    }
    exported += 1;
    return { ok: true, export: { xlsx: "C:\\out\\run.xlsx", pdf: "C:\\out\\run.pdf", folder: "C:\\out" } };
  };
  const win = harness.win;
  await waitForRun(win);
  const pending = win.CAReconCentre.exportRun(1);
  await flush();
  const modal = overlays()[0];
  clickFocused(buttonByText(modal, "I understand — export"));
  await flush();
  assert.equal(ackCalls, 1);
  assert.equal(overlays().length, 1, "modal stays open after failed acknowledgement");
  assert.match(modal.textContent, /Could not save the export notice acknowledgement/);
  assert.equal(exported, 0, "nothing exported before acknowledgement succeeds");
  clickFocused(buttonByText(modal, "I understand — export"));
  await pending;
  await flush();
  assert.equal(ackCalls, 2);
  assert.equal(exported, 1);
  assert.ok(overlays()[0].textContent.includes("Reconciliation export created"));
}

async function testEscapeDuringAcknowledgementDoesNotStrandConsent() {
  const harness = buildHarness();
  const win = harness.win;
  let warningPending = true;
  let exportCalls = 0;
  let ackCalls = 0;
  let resolveAck = null;
  harness.api.export_recon_run = async () => {
    exportCalls += 1;
    if (warningPending) {
      return { ok: false, export_warning_required: true, error: "Client packs saved outside the app library are not encrypted." };
    }
    return { ok: true, export: { xlsx: "C:\\out\\run.xlsx", pdf: "C:\\out\\run.pdf", folder: "C:\\out" } };
  };
  harness.api.acknowledge_export_warning = () => {
    ackCalls += 1;
    return new Promise((resolve) => {
      resolveAck = () => {
        warningPending = false;
        resolve({ ok: true, required: false });
      };
    });
  };
  await waitForRun(win);
  const pending = win.CAReconCentre.exportRun(1);
  await flush();
  let modal = overlays()[0];
  assert.ok(modal.textContent.includes("Export outside the library"));
  const accept = buttonByText(modal, "I understand — export");
  const cancel = buttonByText(modal, "Cancel");
  clickFocused(accept);
  await flush();
  assert.equal(ackCalls, 1);
  assert.equal(exportCalls, 1);
  assert.equal(accept.disabled, true, "consent button is busy while acknowledgement is pending");
  assert.equal(cancel.disabled, true, "cancel is disabled while acknowledgement is pending");

  // Esc, Cancel, the close button and the backdrop are all ignored while the
  // acknowledgement is in flight, so the UI cannot claim cancellation.
  doc.dispatchKey("Escape");
  cancel.click();
  const closeButton = all(modal, (el) => el.tagName === "BUTTON" && el.getAttribute("aria-label") === "Close")[0];
  assert.ok(closeButton, "modal close button exists");
  closeButton.click();
  modal.dispatch("mousedown", { target: modal });
  assert.equal(overlays().length, 1, "consent modal stays open while acknowledgement is pending");
  assert.equal(doc.body.textContent.includes("Export cancelled. Nothing was written."), false);

  // The late acknowledgement completes once; the export retries once and the
  // success dialog appears instead of a false cancellation.
  resolveAck();
  await pending;
  await flush();
  assert.equal(ackCalls, 1, "acknowledgement is saved once");
  assert.equal(exportCalls, 2, "export retries after acceptance");
  modal = overlays()[0];
  assert.ok(modal && modal.textContent.includes("Reconciliation export created"));
  assert.equal(doc.body.textContent.includes("Export cancelled. Nothing was written."), false);
  clickFocused(buttonByText(overlays()[0], "Close"));
  await flush();
  assert.equal(overlays().length, 0);
  assert.equal(doc.body.classList.contains("rc-modal-open"), false);
}

async function testFailedAcknowledgementAfterEscapeAttemptCanCancel() {
  const harness = buildHarness();
  const win = harness.win;
  let warningPending = true;
  let exportCalls = 0;
  let ackCalls = 0;
  let failAck = null;
  harness.api.export_recon_run = async () => {
    exportCalls += 1;
    if (warningPending) {
      return { ok: false, export_warning_required: true, error: "Client packs saved outside the app library are not encrypted." };
    }
    return { ok: true, export: { xlsx: "C:\\out\\run.xlsx", pdf: "C:\\out\\run.pdf", folder: "C:\\out" } };
  };
  harness.api.acknowledge_export_warning = () => {
    ackCalls += 1;
    return new Promise((resolve) => {
      failAck = () => resolve({ ok: false, error: "Could not save the export notice acknowledgement." });
    });
  };
  await waitForRun(win);
  const pending = win.CAReconCentre.exportRun(1);
  await flush();
  const modal = overlays()[0];
  clickFocused(buttonByText(modal, "I understand — export"));
  await flush();
  doc.dispatchKey("Escape");
  assert.equal(overlays().length, 1, "Esc ignored while acknowledgement pending");
  failAck();
  await flush();
  assert.equal(ackCalls, 1);
  assert.equal(exportCalls, 1, "nothing retried after failed acknowledgement");
  assert.equal(overlays().length, 1, "dialog stays open with the error");
  assert.match(modal.textContent, /Could not save the export notice acknowledgement/);
  const accept = buttonByText(modal, "I understand — export");
  const cancel = buttonByText(modal, "Cancel");
  assert.equal(accept.disabled, false, "consent button is usable again");
  assert.equal(cancel.disabled, false, "cancel is usable again after failure");
  clickFocused(cancel);
  await pending;
  await flush();
  assert.equal(overlays().length, 0, "cancel closes once no acknowledgement is in flight");
  assert.ok(doc.body.textContent.includes("Export cancelled. Nothing was written."));
  assert.equal(warningPending, true, "failed acknowledgement did not stick");
}

async function testWorkbenchTableSemantics() {
  const { win } = buildHarness();
  await waitForRun(win);
  const centre = doc.getElementById("recon-centre");
  const table = byClass(centre, "rc-workbench-table")[0];
  assert.ok(table, "workbench table rendered");
  assert.equal(byClass(table, "rc-pill").length >= 1, true);
  const wrap = byClass(centre, "rc-table-wrap")[0];
  assert.ok(wrap, "table sits in a scroll container");
  assert.equal(wrap.getAttribute("role"), "region");
  assert.equal(wrap.getAttribute("tabindex"), "0");
  assert.equal(wrap.getAttribute("aria-label"), "Reconciliation rows");
  const td = all(table, (el) => el.tagName === "TD" && el.getAttribute("title") && el.getAttribute("title").includes("Tally_Daybook.xml"))[0];
  assert.ok(td, "source cell keeps the file name in its tooltip");
}

async function testInvestigateDrawerShowsStatusOnceAndTidiesExplanation() {
  // Unmatched: classification and status are both "unmatched"; show one pill.
  const plain = buildHarness();
  await waitForRun(plain.win);
  const plainRow = all(doc.getElementById("recon-centre"), (el) => el.tagName === "TR" && el.textContent.includes("PUR-88"))[0];
  await openDrawerFor(plainRow);
  let pills = all(overlays()[0], (el) => el.classList.contains("rc-pill"));
  assert.equal(pills.filter((pill) => pill.textContent.toUpperCase() === "UNMATCHED").length, 1, "UNMATCHED is not printed twice");

  // Manual: same duplicate risk, plus the reason already ended in a full stop.
  const acme = {
    row_id: 10, reference: "ACME/26-27/0142", party: "Acme Traders", date: "2026-07-12",
    amount: 11800, currency: "INR", file_id: 11, file_name: "Tax_Invoice_Acme.pdf",
    source_page: 1, source_bbox: "", direction: "debit", document_type: "INV",
  };
  const pur = {
    row_id: 8, reference: "PUR-88", party: "Acme Traders", date: "2026-07-12",
    amount: 11800, currency: "INR", file_id: 12, file_name: "Tally_Daybook.xml",
    source_page: 1, source_bbox: "", direction: "debit", document_type: "",
  };
  const manual = buildHarness({
    async get_recon_match() {
      return {
        ok: true,
        match: {
          id: 3, classification: "manual", status: "manual", match_type: "manual",
          confidence: 100, left: [acme], right: [pur], left_amount: 11800,
          right_amount: 11800, difference_amount: 0, differences: { date_days: 0 },
          currency: "INR",
          explanation:
            "Manually matched by local user. Reason: Same invoice ACME/26-27/0142; the reference is unclear... but the amount and date agree.. Source values were not modified.",
          matched_fields: [], tolerances: [], exception_categories: [],
          candidates: [], allocations: [],
        },
        run: {
          workflow_label: "Purchase Invoices vs Purchase Register",
          client_name: "Sunrise Traders LLP", period_label: "Dec 2026",
        },
        exceptions: [], previous_attempts: [], audit: [],
      };
    },
  });
  await waitForRun(manual.win);
  const manualRow = all(doc.getElementById("recon-centre"), (el) => el.tagName === "TR" && el.textContent.includes("Acme Traders"))[0];
  await openDrawerFor(manualRow);
  const drawer = overlays()[0];
  pills = all(drawer, (el) => el.classList.contains("rc-pill"));
  assert.equal(pills.filter((pill) => pill.textContent.toUpperCase() === "MANUAL").length, 1, "MANUAL is not printed twice");
  assert.equal(drawer.textContent.includes("agree.. Source"), false, "doubled full stop from the reason sentence is removed");
  assert.ok(drawer.textContent.includes("agree. Source values were not modified."), "the closing sentence still reads normally");
  assert.ok(drawer.textContent.includes("unclear... but"), "a deliberate ellipsis is preserved");
}

async function testAsymmetricFieldComparisonExplainsMissingSide() {
  const acme = {
    row_id: 10, reference: "ACME/26-27/0142", party: "", date: "2026-07-12",
    amount: 11800, currency: "INR", file_id: 11, file_name: "Tax_Invoice_Acme.pdf",
    source_page: 1, source_bbox: "", direction: "debit", document_type: "",
  };
  const pur = {
    row_id: 8, reference: "PUR-88", party: "Acme Traders", date: "2026-07-12",
    amount: 11800, currency: "INR", file_id: 12, file_name: "Tally_Daybook.xml",
    source_page: 1, source_bbox: "", direction: "debit", document_type: "INV",
  };
  const harness = buildHarness({
    async get_recon_match() {
      return {
        ok: true,
        match: {
          id: 3, classification: "manual", status: "manual", match_type: "manual",
          confidence: 100, left: [acme], right: [pur], left_amount: 11800,
          right_amount: 11800, difference_amount: 0, differences: { date_days: 0 },
          currency: "INR",
          explanation: "Manually matched by local user. Reason: Same invoice. Source values were not modified.",
          matched_fields: [
            { field: "Party", left: "", right: "Acme Traders", matched: null, note: "" },
            { field: "Party", left: "Acme Traders", right: "Acme Traders", matched: true, note: "Token overlap" },
            { field: "GSTIN", left: "27AAPFU0939F1ZV", right: "", matched: null, note: "" },
            {
              field: "Document type", left: "", right: "INV", matched: null,
              note: "Source document classification is preserved; the engine does not reclassify it",
            },
            { field: "Amount", left: 11800, right: 11800, matched: true, note: "Difference ₹0.00 within tolerance" },
            { field: "Taxable value", left: 10000, right: null, matched: null, note: "" },
          ],
          tolerances: [], exception_categories: [], candidates: [], allocations: [],
        },
        run: {
          workflow_label: "Purchase Invoices vs Purchase Register",
          client_name: "Sunrise Traders LLP", period_label: "Dec 2026",
        },
        exceptions: [], previous_attempts: [], audit: [],
      };
    },
  });
  await waitForRun(harness.win);
  const row = all(doc.getElementById("recon-centre"), (el) => el.tagName === "TR" && el.textContent.includes("Acme Traders"))[0];
  await openDrawerFor(row);
  const table = byClass(overlays()[0], "rc-field-table")[0];
  assert.ok(table, "field-by-field comparison table rendered");
  const rows = all(table, (el) => el.tagName === "TR").slice(1);
  const cells = (tr) => all(tr, (el) => el.tagName === "TD").map((td) => td.textContent);
  const resultText = (tr) => {
    const pillEl = byClass(tr, "rc-pill")[0];
    return pillEl ? pillEl.textContent : "";
  };

  const missingParty = rows[0];
  assert.equal(cells(missingParty)[1], "—", "blank Source A stays a dash");
  assert.equal(cells(missingParty)[2], "Acme Traders", "Source B party is shown");
  assert.equal(resultText(missingParty), "Not compared", "asymmetric party is labelled Not compared, not unexplained Not comparable");
  assert.ok(
    cells(missingParty)[3].includes("Only one side has a party value — Source A is blank, so it was not compared."),
    "evidence says which side is blank and why it was not compared"
  );

  const agreedParty = rows[1];
  assert.equal(cells(agreedParty)[1], "Acme Traders");
  assert.equal(cells(agreedParty)[2], "Acme Traders");
  assert.equal(resultText(agreedParty), "Agrees", "same party on both sides agrees");
  assert.equal(cells(agreedParty)[3], "Token overlap");

  const missingGstin = rows[2];
  assert.equal(resultText(missingGstin), "Not compared");
  assert.ok(
    cells(missingGstin)[3].includes("Only one side has a GSTIN value — Source B is blank, so it was not compared."),
    "the same explanation works for GSTIN with its acronym preserved"
  );

  const missingDocType = rows[3];
  assert.equal(resultText(missingDocType), "Not compared");
  assert.ok(cells(missingDocType)[3].includes("Only one side has a document type value — Source A is blank"));
  assert.ok(cells(missingDocType)[3].includes("Source document classification is preserved"), "engine note is kept beside the explanation");

  const agreedAmount = rows[4];
  assert.equal(resultText(agreedAmount), "Agrees");

  const missingTaxable = rows[5];
  assert.equal(resultText(missingTaxable), "Not compared");
  assert.ok(
    cells(missingTaxable)[3].includes("Only one side has a taxable value — Source B is blank, so it was not compared."),
    "a field already ending in 'value' is not described as 'value value'"
  );
}

async function run() {
  await testEscClosesOnlyTopLayer();
  await testNoteRefreshReplacesDrawer();
  await testManualMatchClosesDrawerAndUpdatesWorkbench();
  await testManualMatchCancelAlsoLeavesNoStaleDrawer();
  await testExportWarningConsentFlow();
  await testFailedAcknowledgementKeepsConsentOpen();
  await testEscapeDuringAcknowledgementDoesNotStrandConsent();
  await testFailedAcknowledgementAfterEscapeAttemptCanCancel();
  await testWorkbenchTableSemantics();
  await testInvestigateDrawerShowsStatusOnceAndTidiesExplanation();
  await testAsymmetricFieldComparisonExplainsMissingSide();
  console.log("recon-centre layers, drawer refresh, export consent and table semantics passed");
}

run().catch((error) => { console.error(error); process.exitCode = 1; });
