"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const exportNotice = require("../export-notice.js");

function element(tag = "div") {
  return {
    tag,
    value: "",
    open: false,
    hidden: true,
    disabled: false,
    textContent: "",
    className: "",
    children: [],
    handlers: {},
    addEventListener(name, handler) { this.handlers[name] = handler; },
    replaceChildren(...children) { this.children = children; },
    showModal() { this.open = true; },
    close() {
      this.open = false;
      this.handlers.close?.({});
    },
    focus() { this.focused = true; },
    async fire(name) {
      return this.handlers[name]?.({ preventDefault() {} });
    },
  };
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

async function run() {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  assert.ok(html.includes('id="export-notice-dialog"'));
  assert.ok(html.includes('src="export-notice.js"'));
  assert.ok(html.indexOf('src="export-notice.js"') < html.indexOf('src="app.js"'));

  const ids = [
    "export-notice-dialog", "export-notice-title", "export-notice-summary",
    "export-notice-points", "export-notice-ack", "export-notice-error",
  ];
  const elements = Object.fromEntries(ids.map((id) => [id, element()]));
  const doc = { getElementById: (id) => elements[id], createElement: element };
  const calls = [];
  let notice = {
    ok: true,
    pending: true,
    acknowledged: false,
    title: "Exports are plain files",
    summary: "Excel packs and PDF reports are saved as ordinary files, not encrypted. They include the client name, GSTIN and period.",
    points: ["Anyone who can open the file can read it.", "Keep exports private."],
  };
  let ackResult = { ok: true, acknowledged: true, pending: false, acknowledged_at: "2026-12-15T09:00:00+00:00" };
  const api = {
    async get_export_notice() { calls.push("get"); return notice; },
    async acknowledge_export_notice() { calls.push("ack"); return ackResult; },
  };
  const bound = exportNotice.bindExportNotice(doc, () => api);
  const dialog = elements["export-notice-dialog"];
  const summary = elements["export-notice-summary"];
  const points = elements["export-notice-points"];
  const ack = elements["export-notice-ack"];
  const error = elements["export-notice-error"];

  // No external export yet: the dialog stays closed.
  notice = { ...notice, pending: false };
  await bound.check();
  assert.equal(dialog.open, false);

  // Pending warning opens once with the engine's copy.
  notice = { ...notice, pending: true };
  await bound.check();
  assert.equal(dialog.open, true);
  assert.match(summary.textContent, /not encrypted/i);
  assert.equal(points.children.length, 2);
  assert.equal(ack.focused, true);

  // A second check while already open does not stack dialogs.
  await bound.check();
  assert.equal(calls.filter((call) => call === "get").length, 2);

  // Acknowledgement is saved before the dialog closes.
  await ack.fire("click");
  await flush();
  assert.equal(dialog.open, false);
  assert.equal(calls.includes("ack"), true);

  // A failed acknowledgement keeps the dialog open and shows an error.
  notice = { ...notice, pending: true };
  await bound.check();
  ackResult = { ok: false, error: "Could not save that acknowledgement." };
  await ack.fire("click");
  await flush();
  assert.equal(dialog.open, true);
  assert.equal(error.hidden, false);
  assert.match(error.textContent, /Could not save/);

  // Escape is refused while the notice is open; it requires an acknowledgement.
  let prevented = false;
  dialog.handlers.keydown({ key: "Escape", preventDefault() { prevented = true; } });
  assert.equal(prevented, true);

  assert.equal(typeof bound.check, "function");
  console.log("Export notice tests passed");
}

run().catch((error) => { console.error(error); process.exitCode = 1; });
