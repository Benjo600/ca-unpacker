const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");

const source = readFileSync(join(__dirname, "../app.js"), "utf8");
const queue = source.slice(source.indexOf("function renderEvidenceQueue("), source.indexOf("function renderDashboardActivity("));
const review = source.slice(source.indexOf("function renderEvidenceReview("), source.indexOf("function renderPack("));
const node = () => ({
  children: [], textContent: "", append(...items) { this.children.push(...items); },
  addEventListener(_event, handler) { this.handler = handler; },
  classList: { toggle() {} },
});

test("follow-up action opens its own period and does not imply filing clearance", () => {
  const list = node();
  const opened = [];
  runInNewContext(queue + `renderEvidenceQueue([
   {period_id: 102, checked: false, client_name: "Ravi", period_label: "Jul"},
   {period_id: 200, checked: true, client_name:"Asha", period_label:"Aug", expected_missing:["Bank statement"], review:0, needs_evidence:0}
  ], 2);`, {document: {getElementById: () => list, createElement: node},
    clearNode: () => {}, setText() {}, openPeriod: (id) => opened.push(id)});
  assert.match(list.children[0].children[1].textContent, /Not checked/);
  assert.match(list.children[1].children[1].textContent, /Expected: Bank statement/);
  list.children[1].handler();
  assert.deepEqual(opened, [200]);
});

test("evidence panel renders the maths and plain source text", () => {
  const list = node();
  runInNewContext(review + `renderEvidenceReview({evidence_review:{finding_counts:{review:1},
    findings:[{title:"Cash difference", detail:"300 minus 180 = 120", question:"Ask for voucher",
    sources:["<sample filename>#p2"]}]}});`, {document: {getElementById: () => list, createElement: node},
    clearNode: () => {}, setText() {}});
  assert.equal(list.children[0].children[1].textContent, "300 minus 180 = 120");
  assert.equal(list.children[0].children[3].textContent, "Sources: <sample filename>#p2");
});
