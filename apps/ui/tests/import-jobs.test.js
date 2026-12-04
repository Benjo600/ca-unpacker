const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");

const source = readFileSync(join(__dirname, "../app.js"), "utf8");
const helpers = source.slice(source.indexOf("const importJobs"), source.indexOf("\n}", source.indexOf("function viewingPeriod")) + 2);
const polling = source.slice(source.indexOf("function pollJob"), source.indexOf("async function chooseOutputFolder"));

test("a job only updates the rendered file list for its own period", async () => {
  const renders = [];
  const timers = new Map();
  const statuses = { 11: "parsing", 22: "parsing" };
  let nextTimer = 0;
  const context = {
    currentPeriod: { id: 2 },
    paneDump: { classList: { contains: () => false } },
    window: {
      pywebview: { api: { get_job: async (id) => ({
        ok: true, job: { period_id: id / 11, status: statuses[id], files: [id] },
      }) } },
      CAStatusSummary: { summarizeJobStatus: () => ({}) },
    },
    setInterval: (callback) => { timers.set(++nextTimer, callback); return nextTimer; },
    clearInterval: (timer) => timers.delete(timer),
    renderFiles: (files) => renders.push(files[0]),
    setDumpBusy() {}, setDumpStatus() {}, syncGuide() {}, refreshCabinetCounts() {},
    openPeriod() { assert.fail("background completion must not open another period"); },
  };
  runInNewContext(helpers + polling + "pollJob(11, 1); pollJob(22, 2);", context);
  await timers.get(1)();
  await timers.get(2)();
  assert.deepEqual(renders, [22]);
  statuses[11] = "done";
  await timers.get(1)();
  assert.equal(timers.has(1), false);
  assert.equal(timers.has(2), true);
});
