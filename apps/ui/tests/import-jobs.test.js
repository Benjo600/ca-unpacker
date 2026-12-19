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
      CAStatusSummary: { isUnreadFile: () => false, summarizeJobStatus: () => ({}) },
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

function runDuplicateImport(source, jobOptions, lastFiles = []) {
  const sourceText = readFileSync(join(__dirname, "../app.js"), "utf8");
  const take = (start, end) => sourceText.slice(
    sourceText.indexOf(start),
    sourceText.indexOf(end, sourceText.indexOf(start) + start.length),
  );
  const duplicateUI = take(sourceText.includes("function duplicateIntakeCount")
    ? "// The engine stores at most 50" : "// Files whose bytes were already", "\nfunction reviewFiles");
  const pollingUI = take("function pollJob", "async function chooseOutputFolder");
  const text = [];
  const notice = { hidden: true, textContent: "" };
  let tick;
  const context = {
    document: { getElementById: () => notice },
    importJobs: new Map(),
    viewingPeriod: () => true,
    lastFiles,
    periodBusy: () => false,
    window: {
      pywebview: { api: { get_job: async () => ({
        ok: true,
        job: { period_id: 2, status: "done", intake_accepted_count: 0, skipped_duplicates: source, ...jobOptions },
      }) } },
      CAStatusSummary: { ...require("../status-summary.js"), summarizeJobStatus: () => ({ text: "standard terminal status" }) },
    },
    setInterval: (callback) => { tick = callback; return 1; },
    clearInterval() {}, setDumpBusy() {}, renderFiles() {}, showError() {}, refreshCabinetCounts() {}, syncGuide() {},
    setDumpStatus: ({ text: rendered }) => text.push(rendered),
    openPeriod: async () => {},
  };
  runInNewContext(duplicateUI + "\n" + pollingUI + "\npollJob(11, 2);", context);
  return tick().then(() => ({ notice, text: text[0] }));
}

test("a 50-example duplicate record cannot claim exactly 50 at completion", async () => {
  const names = Array.from({ length: 50 }, (_, i) => ({ name: "copy-" + i + ".pdf", of: "retained.pdf" }));
  const result = await runDuplicateImport(names);
  assert.match(result.text, /Nothing new: at least 50 files matched a copy already counted/);
  assert.match(result.notice.textContent, /^At least 50 files matched a copy already counted/);
});

test("duplicate counts use files, not deduplicated display names", async () => {
  const label = { name: "same-name.pdf", of: "prior.pdf" };
  const result = await runDuplicateImport([label, label]);
  assert.match(result.text, /Nothing new: 2 files matched a copy already counted/);
  assert.match(result.notice.textContent, /^2 files matched a copy already counted/);
  assert.equal(result.notice.textContent.split("same-name.pdf").length, 2);
  const singular = await runDuplicateImport([label]);
  assert.match(singular.text, /Nothing new: 1 file matched a copy already counted/);
});

test("a cancelled import never becomes a duplicate-only success message", async () => {
  const result = await runDuplicateImport([{ name: "previous.pdf" }], {
    status: "cancelled", intake_duplicate_count: 1,
  });
  assert.equal(result.text, "standard terminal status");
});

test("a new import reports the exact total and labels capped names as examples", async () => {
  const names = Array.from({ length: 50 }, () => ({ name: "same-name.pdf", of: "retained.pdf" }));
  const result = await runDuplicateImport(names, { intake_duplicate_count: 55 });
  assert.match(result.text, /Nothing new: 55 files matched a copy already counted/);
  assert.match(result.notice.textContent, /^55 files matched a copy already counted/);
  assert.match(result.notice.textContent, /Examples: same-name\.pdf/);
  for (const invalid of [null, 49, "55", 55.5]) {
    const fallback = await runDuplicateImport(names, { intake_duplicate_count: invalid });
    assert.match(fallback.text, /at least 50 files/);
  }
});

test("a cancelled import reports persisted unread files separately from failed classification", async () => {
  const unread = { storage_key: "1/2/saved.pdf", processed_at: null, parse_outcome: "unclassified" };
  const result = await runDuplicateImport([], { status: "cancelled", run_outcome_counts: { unclassified: 1 } }, [unread]);
  assert.match(result.text, /^Import cancelled. 1 saved file has not been read. Resume reading to update Excel./);
});
