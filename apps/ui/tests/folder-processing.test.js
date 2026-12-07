const { test } = require("node:test");
const assert = require("node:assert/strict");
const { describeImportProgress: describe, renderImportProgress: render } = require("../status-summary.js");

test("scanning, routing, and cancellation do not invent a percentage", () => {
  assert.match(describe({ status: "queued", intake: true }).label, /Scanning/);
  assert.equal(describe({ status: "queued", intake: true }).checked, null);
  assert.match(describe({ status: "routing", intake_discovered_count: 18 }).detail, /18 found.*Duplicates/);
  assert.match(describe({ status: "cancel_requested" }).label, /Cancelling/);
  for (const status of ["done", "failed", "cancelled", "done_with_warnings"]) assert.equal(describe({ status }), null);
});

test("reading uses current run counts only and leaves time for exports", () => {
  assert.equal(describe({ status: "parsing", files: [1, 2, 3] }).checked, null);
  assert.equal(describe({ status: "parsing", progress_files_checked: 1, progress_files_total: 7 }).detail,
    "1 of 7 files checked in this run");
  assert.equal(describe({ status: "parsing", progress_files_checked: 0, progress_files_total: 7 }).checked, 0);
  assert.match(describe({ status: "parsing", progress_files_checked: 7, progress_files_total: 7 }).label, /exports/);
  assert.equal(describe({ status: "parsing", progress_files_checked: 8, progress_files_total: 7 }).checked, null);
});

test("meter resets after each state and hides when work ends", () => {
  const box = { classList: { toggle() {} } }, label = {}, detail = {};
  const meter = { removeAttribute(name) { delete this[name]; } };
  const elements = { "folder-processing": box, "folder-processing-label": label,
    "folder-processing-detail": detail, "folder-processing-meter": meter };
  const doc = { getElementById: (id) => elements[id] };
  render(doc, { status: "parsing", progress_files_checked: 2, progress_files_total: 4 });
  assert.equal(box.hidden, false);
  assert.equal(meter.max, 4);
  assert.equal(meter.value, 2);
  render(doc, { status: "queued", intake: true });
  assert.equal("value" in meter, false);
  assert.match(label.textContent, /Scanning/);
  render(doc, { status: "done" });
  assert.equal(box.hidden, true);
});
