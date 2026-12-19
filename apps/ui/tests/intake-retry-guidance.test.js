"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const app = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");

function section(start, end) {
  const first = app.indexOf(start);
  const last = app.indexOf(end, first + start.length);
  assert.ok(first >= 0 && last > first, `Expected ${start}`);
  return app.slice(first, last);
}

function harness(options = {}) {
  function make(tag) {
    return {
      tag, dataset: {}, children: [], events: {}, classList: { add() {} },
      addEventListener(name, handler) { this.events[name] = handler; },
      setAttribute() {},
      append(...children) { this.children.push(...children); },
    };
  }
  function descendants(el) {
    return el.children.flatMap((child) => [child, ...descendants(child)]);
  }
  const calls = [];
  const reviewListEl = make("review");
  const ctx = {
    document: { createElement: make },
    reviewListEl,
    window: {
      pywebview: { api: { pick_files: options.pick || (async () => ({ ok: true, paths: ["chosen.pdf"] })) } },
      CAStatusSummary: { isUnreadFile: () => false, outcomeLabel: (outcome) => outcome },
    },
    fileNeedsPassword: () => true,
    kindSelect: () => make("kind"),
    currencySelect: () => make("currency"),
    removeFileButton: () => make("remove"),
    openFilePreview: (...args) => calls.push(["preview", ...args]),
    openUnlockModal: () => calls.push(["unlock"]),
    showError: (_element, message) => calls.push(["error", message]),
    dumpErrorEl: {},
    periodRequest: 10,
    currentPeriod: { id: 1 },
    viewingPeriod: (period) => ctx.currentPeriod?.id === period,
    periodBusy: () => ctx.busy,
    busy: false,
    startDump: (paths, period) => calls.push(["import", [...paths], period]),
  };
  vm.createContext(ctx);
  vm.runInContext([
    section("function appendFileRow(", "function removeFileButton("),
    section("async function pickFilesForPeriod(", "addFilesBtn.addEventListener("),
  ].join("\n"), ctx);
  return { ctx, calls, render(file) { ctx.appendFileRow(reviewListEl, file, "review-row"); return descendants(reviewListEl); } };
}

const stranded = {
  id: 10, period_id: 1, storage_key: "", parse_outcome: "failed",
  original_name: "missing.pdf", kind: "bank", parse_reason_message: "Import stopped before adding this file.",
};

test("a file without a library copy offers re-add, not Preview, Unlock or type changes", async () => {
  const { calls, render } = harness();
  const entries = render(stranded);
  const name = entries.find((el) => el.textContent === "missing.pdf");
  assert.equal(name.tag, "span");
  assert.equal(name.events.click, undefined);
  assert.equal(entries.some((el) => ["kind", "currency"].includes(el.tag) || el.textContent === "Unlock"), false);
  const retry = entries.find((el) => el.textContent === "Choose files to re-add");
  await retry.events.click();
  assert.deepEqual(calls, [["import", ["chosen.pdf"], 1]]);
});

test("a retained document keeps preview, review navigation and its existing actions", () => {
  const { calls, render } = harness();
  const entries = render({ ...stranded, storage_key: "1/1/file.pdf" });
  const name = entries.find((el) => el.textContent === "missing.pdf");
  assert.equal(name.tag, "button");
  assert.equal(name.dataset.reviewFileId, "10");
  name.events.click();
  assert.equal(calls[0][0], "preview");
  assert.ok(entries.some((el) => el.tag === "kind"));
  assert.ok(entries.some((el) => el.textContent === "Unlock"));
  assert.equal(entries.some((el) => el.textContent === "Choose files to re-add"), false);
});

test("the picker can't import or show stale errors after switching periods and returning", async () => {
  let finish;
  const { ctx, calls, render } = harness({ pick: () => new Promise((resolve) => { finish = resolve; }) });
  const retry = render(stranded).find((el) => el.textContent === "Choose files to re-add");
  const click = retry.events.click();
  ctx.periodRequest += 2;
  finish({ ok: true, paths: ["earlier.pdf"] });
  await click;
  assert.deepEqual(calls, []);
});

test("cancelled, unavailable and busy file pickers don't start a job", async () => {
  const cancelled = harness({ pick: async () => ({ ok: true, paths: [] }) });
  await cancelled.ctx.pickFilesForPeriod(1);
  assert.deepEqual(cancelled.calls, []);
  const broken = harness({ pick: async () => { throw Error("private detail"); } });
  await broken.ctx.pickFilesForPeriod(1);
  assert.match(broken.calls[0][1], /Could not open the file picker/);
  assert.doesNotMatch(broken.calls[0][1], /private detail/);
  const busy = harness({ pick: async () => { assert.fail("busy period must not open a picker"); } });
  busy.ctx.busy = true;
  await busy.ctx.pickFilesForPeriod(1);
  assert.deepEqual(busy.calls, []);
});
