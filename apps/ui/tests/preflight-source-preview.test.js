const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");
const preflightApi = require("../preflight-summary.js");

const source = readFileSync(join(__dirname, "../app.js"), "utf8");
const text = (a, b) => source.slice(source.indexOf(a), source.indexOf(b));
const line = text("function preflightLine(", "function reconStatusPill(");
const load = text("async function loadFilePreview(", "function renderPreviewError(");
const node = (tag) => ({
  tag, children: [], textContent: "", classList: { add() {} },
  append(...items) { this.children.push(...items); },
  addEventListener(_name, handler) { this.click = handler; },
  setAttribute(name, value) { this[name] = value; },
});
const digestA = "a".repeat(64);
const digestB = "b".repeat(64);

test("current Preflight samples preview exact same-name records, never legacy text", () => {
  let selectedPeriod = 27;
  const opened = [];
  const context = {
    preflightApi,
    viewingPeriod: (period) => period === selectedPeriod,
    openFilePreview: (file, page, trigger) => opened.push({ ...file, page, trigger }),
    document: { createElement: node },
    samples: [
      { file: "same.png", workspace_file_id: 10, source_content_sha256: digestA },
      { file: "same.png", workspace_file_id: 11, source_content_sha256: digestB },
      { file: "same.png", workspace_file_id: 12 },
      { file: "same.png" },
    ],
  };
  const render = (period) => runInNewContext(line + `
    preflightLine({level: "warning", message: "Unreadable", samples}, preflightApi, ${period})
  `, context).children[1].children[0].children;
  const [a, b, legacy, bare] = render("27");
  const buttonA = a.children.at(-1), buttonB = b.children.at(-1);
  assert.equal(buttonA.tag, "button");
  assert.equal(buttonB.tag, "button");
  assert.match(buttonA["aria-label"], /file 10/);
  assert.match(buttonB["aria-label"], /file 11/);
  assert.equal(legacy.children.length, 0);
  assert.equal(bare.children.length, 0);
  assert.ok(render("null").every(sample => sample.children.length === 0));
  buttonA.click();
  buttonB.click();
  assert.deepEqual(opened.map(o => [o.id, o.evidenceSource.periodId, o.evidenceSource.digest, o.page]), [
    [10, 27, digestA, 1], [11, 27, digestB, 1],
  ]);
  assert.equal(opened[0].trigger, buttonA);
  selectedPeriod = 28;
  buttonA.click();
  assert.equal(opened.length, 2);
});

test("evidence preview keeps the same scoped bridge for other pages and never falls back", async () => {
  const calls = [], errors = [];
  let api = {
    get_evidence_source_preview: async (...args) => { calls.push(args); return { ok: true }; },
    get_file_preview: async () => { throw new Error("must not use unscoped preview"); },
  };
  const context = {
    desktopApi: () => api, previewFile: { id: 10, evidenceSource: { periodId: 27, digest: digestA } },
    previewPage: 3, previewPassword: "one-time", previewSheet: "", previewFormatted: true,
    previewSeq: 10, viewingPeriod: () => true, renderPreviewLoading() {},
    renderPreviewError: (error) => errors.push(error), previewMetaEl: {}, previewMetaText() {},
    renderPreviewResult() {},
  };
  await runInNewContext(load + "loadFilePreview()", context);
  assert.deepEqual(calls, [[27, 10, digestA, 3, "one-time", "", true]]);
  api = { get_file_preview: api.get_file_preview };
  await runInNewContext(load + "loadFilePreview()", context);
  assert.match(errors[0], /update/i);
});

test("preview replies cannot display original source after navigating to another period", async () => {
  let viewing = true, release;
  const reply = new Promise((resolve) => { release = resolve; });
  const context = {
    desktopApi: () => ({ get_evidence_source_preview: () => reply }),
    previewFile: { id: 10, evidenceSource: { periodId: 27, digest: digestA } },
    previewPage: 1, previewPassword: "", previewSheet: "", previewFormatted: true,
    previewSeq: 10, viewingPeriod: () => viewing,
    renderPreviewLoading() {},
    renderPreviewResult() { assert.fail("must not render evidence in another period"); },
  };
  const done = runInNewContext(load + "loadFilePreview()", context);
  viewing = false;
  release({ ok: true, name: "source from the previous period" });
  await done;
});
