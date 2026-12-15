"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { bindExportWarning } = require("../export-warning.js");

const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");

function element() {
  return {
    open: false,
    hidden: true,
    disabled: false,
    textContent: "",
    handlers: {},
    focused: false,
    addEventListener(name, handler) { this.handlers[name] = handler; },
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() { this.focused = true; },
    fire(name, event = {}) {
      this.handlers[name]?.(event);
    },
  };
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

async function test() {
  const ids = [
    "export-warning-dialog",
    "export-warning-ack",
    "export-warning-cancel",
    "export-warning-error",
  ];
  for (const id of ids) assert.ok(html.includes('id="' + id + '"'), id + " exists");
  assert.ok(html.indexOf('src="export-warning.js"') < html.indexOf('src="app.js"'));
  assert.match(html, /Client packs are not encrypted/);
  assert.match(html, /name, GSTIN and period/);
  assert.match(source, /guardExportWrite/);

  const elements = Object.fromEntries(ids.map((id) => [id, element()]));
  const doc = { getElementById: (id) => elements[id] };
  const dialog = elements["export-warning-dialog"];
  const ackButton = elements["export-warning-ack"];
  const cancelButton = elements["export-warning-cancel"];
  const error = elements["export-warning-error"];

  let ackCalls = 0;
  let ackResult = { ok: true, required: false };
  const api = {
    async acknowledge_export_warning() {
      ackCalls += 1;
      return ackResult;
    },
  };
  const warning = bindExportWarning(doc, () => api);

  // No warning needed: the call passes straight through.
  let result = await warning.guard(async () => ({ ok: true, job_id: 4 }));
  assert.deepEqual(result, { ok: true, job_id: 4 });
  assert.equal(dialog.open, false);
  assert.equal(ackCalls, 0);

  // First external write asks. Cancelling does not persist an acknowledgement.
  let callCount = 0;
  let pending = warning.guard(async () => {
    callCount += 1;
    return callCount === 1 ? { ok: false, export_warning_required: true } : { ok: true, job_id: 7 };
  });
  await flush();
  assert.equal(dialog.open, true);
  assert.equal(callCount, 1);
  cancelButton.fire("click");
  result = await pending;
  assert.deepEqual(result, { ok: false, cancelled: true });
  assert.equal(ackCalls, 0);
  assert.equal(dialog.open, false);

  // The next attempt still asks until the user accepts.
  callCount = 0;
  pending = warning.guard(async () => {
    callCount += 1;
    return callCount === 1 ? { ok: false, export_warning_required: true } : { ok: true, job_id: 8 };
  });
  await flush();
  assert.equal(dialog.open, true);
  ackResult = { ok: false, error: "Could not save the export notice acknowledgement." };
  ackButton.fire("click");
  await flush();
  assert.equal(dialog.open, true);
  assert.equal(error.hidden, false);
  assert.match(error.textContent, /Could not save/);
  assert.equal(callCount, 1);

  ackResult = { ok: true, required: false };
  ackButton.fire("click");
  result = await pending;
  assert.deepEqual(result, { ok: true, job_id: 8 });
  assert.equal(ackCalls, 2);
  assert.equal(callCount, 2);
  assert.equal(dialog.open, false);
  assert.equal(error.hidden, true);

  // Write the acknowledgement happened in the bridge; later calls pass through.
  callCount = 0;
  result = await warning.guard(async () => {
    callCount += 1;
    return { ok: true, job_id: 9 };
  });
  assert.deepEqual(result, { ok: true, job_id: 9 });
  assert.equal(dialog.open, false);
  assert.equal(ackCalls, 2);

  // Escape/cancel event dismisses without acknowledging.
  callCount = 0;
  pending = warning.guard(async () => {
    callCount += 1;
    return { ok: false, export_warning_required: true };
  });
  await flush();
  let prevented = false;
  dialog.fire("cancel", { preventDefault() { prevented = true; } });
  assert.equal(prevented, true);
  assert.deepEqual(await pending, { ok: false, cancelled: true });
  assert.equal(ackCalls, 2);
}

test().then(
  () => console.log("export warning checks passed"),
  (failure) => { console.error(failure); process.exitCode = 1; }
);
