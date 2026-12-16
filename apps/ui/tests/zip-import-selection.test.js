const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");
const source = readFileSync(join(__dirname, "../app.js"), "utf8");
const block = source.slice(source.indexOf("let zipImportChoosing"), source.indexOf("function pollJob"));

function mockElement() {
  const children = [];
  const listeners = {};
  const node = {
    children, listeners, style: {},
    append(...elements) { children.push(...elements); },
    addEventListener(name, fn) { listeners[name] = fn; },
    remove() {}, setAttribute() {},
    close() { node.open = false; listeners.close?.(); },
    showModal() { node.open = true; },
  };
  return node;
}
function getHarness() {
  const calls = [], notices = [];
  const dialog = mockElement(), [cancel, submit, status, options] = Array.from({ length: 4 }, mockElement);
  dialog.querySelectorAll = () => [cancel, submit];
  dialog.querySelector = selector => selector === ".zip-import-options" ? options : status;
  const api = {
    list_zip_import_members: async () => ({ ok: true, snapshot: "stamp", max_selected: 200,
      members: [{ index: 1, name: "a.csv" }, { index: 2, name: "b.csv" }] }),
    start_dump: async (...args) => { calls.push(args); return { ok: true, job_id: 1 }; },
  };
  const context = {
    currentPeriod: { id: 33 }, viewingPeriod: () => true, periodBusy: () => false,
    pendingImports: new Set(), devMode: true, authState: {}, dumpErrorEl: {},
    setDumpStatus() {}, setDumpBusy() {}, pollJob() {}, showError(_, error) { notices.push(error); },
    guardExportWrite: call => call(),
    window: { pywebview: { api }, CAStatusSummary: { summarizeFiles: () => "" } },
    document: { createElement: tag => tag === "dialog" ? dialog : mockElement(), body: mockElement() },
  };
  runInNewContext(block + "\nthis.start = startDump;", context);
  return { api, calls, dialog, cancel, submit, options, notices, start: context.start };
}

test("explicit ZIP shows source entries and submits only checked members", async () => {
  const h = getHarness();
  const pending = h.start(["C:\\Inbox\\received.ZIP"]);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(h.submit.disabled, true);
  const [first, second] = h.options.children[0].children.slice(1).map(label => label.children[0]);
  assert.equal(first.checked, undefined);
  second.checked = true;
  second.listeners.change();
  assert.equal(h.submit.disabled, false);
  h.submit.listeners.click();
  await pending;
  assert.deepEqual(JSON.parse(JSON.stringify(h.calls)), [[33, ["C:\\Inbox\\received.ZIP"], [{
    path: "C:\\Inbox\\received.ZIP", snapshot: "stamp", members: [2],
  }]]]);
});

test("Escape/cancel never starts an import; ordinary files bypass the chooser", async () => {
  const h = getHarness();
  const pending = h.start(["sample.zip", "plain.csv"]);
  await new Promise(resolve => setImmediate(resolve));
  h.cancel.listeners.click();
  await pending;
  assert.equal(h.calls.length, 0);
  await h.start(["sample.csv"]);
  assert.deepEqual(h.calls, [[33, ["sample.csv"]]]);
});

test("the native file picker and File Explorer drop both call the same intake", () => {
  const picker = source.slice(source.indexOf("async function pickFilesForPeriod"), source.indexOf('addFolderBtn.addEventListener("click"'));
  assert.match(picker, /addFilesBtn\.addEventListener\("click", \(\) => pickFilesForPeriod\(currentPeriod\?\.id\)\)/);
  const drop = source.slice(source.indexOf("async function handleDumpDrop"), source.indexOf("const wipeModal"));
  assert.match(picker, /pick_files\(\)[\s\S]*startDump\(picked.paths, periodId\)/);
  assert.match(drop, /pathsFromDropEvent\(event\)[\s\S]*startDump\(paths, periodId\)/);
});

test("cancelling a pending ZIP scan immediately releases import and ignores a late bridge error", { timeout: 1000 }, async () => {
  const h = getHarness();
  let rejectScan;
  h.api.list_zip_import_members = () => new Promise((_, reject) => { rejectScan = reject; });
  const pending = h.start(["large.zip", "leftover.csv"]);
  assert.equal(h.dialog.open, true);
  h.cancel.listeners.click();
  await pending;
  assert.equal(h.calls.length, 0);
  await h.start(["different.csv"]);
  rejectScan(new Error("Late archive inspection failure"));
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(h.calls, [[33, ["different.csv"]]]);
  assert.deepEqual(h.notices, [""]);
});

test("a bridge error arriving between dialog dismissal and its close event stays silent", async () => {
  const h = getHarness();
  let rejectScan;
  h.api.list_zip_import_members = () => new Promise((_, reject) => { rejectScan = reject; });
  const pending = h.start(["large.zip"]);
  h.dialog.open = false;
  rejectScan(new Error("Inspection failed while close event was queued"));
  await pending;
  assert.deepEqual(h.notices, []);
  assert.deepEqual(h.calls, []);
});
