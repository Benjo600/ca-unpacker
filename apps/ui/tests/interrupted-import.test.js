"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const app = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");

function harness(api) {
  const elements = {
    "interrupted-import": { hidden: true },
    "check-interrupted-copy": { onclick: null, disabled: false },
    "interrupted-copy-result": { textContent: "" },
  };
  let period = 1;
  let busy = false;
  const [start, end] = [app.indexOf("function renderInterruptedImport("), app.indexOf("async function openPeriod(")];
  assert.ok(start >= 0 && end > start);
  const ctx = {
    document: { getElementById: (id) => elements[id] },
    window: { pywebview: { api } },
    viewingPeriod: (id) => id === period,
    periodBusy: () => busy,
  };
  vm.runInNewContext(app.slice(start, end), ctx);
  return {
    render: ctx.renderInterruptedImport,
    notice: elements["interrupted-import"],
    button: elements["check-interrupted-copy"],
    info: elements["interrupted-copy-result"],
    navigate: (id) => { period = id; },
    setBusy: (flag) => { busy = flag; },
  };
}

test("recovery check is wired below import controls; only an explicit click checks", async () => {
  assert.match(html, /<section id="interrupted-import"[^>]*hidden/);
  assert.match(html, /id="interrupted-copy-result" role="status"/);
  assert.match(app, /renderInterruptedImport\(result\.period\.id, result\.interrupted_copy_check_available\)/);
  const calls = [];
  const ui = harness({ check_interrupted_import: async (period) => {
    calls.push(period);
    return { ok: true, verified_local_copy: true };
  } });
  ui.render(1, false);
  assert.equal(ui.notice.hidden, true);
  assert.equal(ui.button.onclick, null);
  ui.render(1, true);
  assert.equal(ui.notice.hidden, false);
  assert.deepEqual(calls, []);
  ui.setBusy(true);
  await ui.button.onclick();
  assert.match(ui.info.textContent, /Wait for the current import/);
  assert.deepEqual(calls, []);
  ui.setBusy(false);
  await ui.button.onclick();
  assert.deepEqual(calls, [1]);
  assert.match(ui.info.textContent, /verified local copy.*has not added it.*re-add any missing originals/i);
});

test("stale response from another period cannot overwrite the open period", async () => {
  let finish;
  const ui = harness({ check_interrupted_import: () => new Promise((resolve) => { finish = resolve; }) });
  ui.render(1, true);
  const old = ui.button.onclick();
  assert.equal(ui.button.disabled, true);
  ui.navigate(2);
  ui.render(2, false);
  finish({ ok: true, verified_local_copy: true });
  await old;
  assert.equal(ui.notice.hidden, true);
  assert.equal(ui.info.textContent, "");
  assert.equal(ui.button.disabled, false);
});

test("unavailable bytes and an unavailable bridge give safe next-step text", async () => {
  const ui = harness({ check_interrupted_import: async () => ({ ok: true, verified_local_copy: false }) });
  ui.render(1, true);
  await ui.button.onclick();
  assert.match(ui.info.textContent, /No verified local copy.*Check the file list/);
  const broken = harness({ check_interrupted_import: async () => { throw Error("private details"); } });
  broken.render(1, true);
  await broken.button.onclick();
  assert.match(broken.info.textContent, /Nothing was changed/);
  assert.doesNotMatch(broken.info.textContent, /private details/);
  const older = harness({});
  older.render(1, true);
  assert.equal(older.notice.hidden, true);
});
