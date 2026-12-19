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

test("evidence disclosures give the title and detail their own wrapping columns", () => {
  const styles = readFileSync(join(__dirname, "../styles.css"), "utf8");
  const block = (selector) => {
    const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    const match = styles.match(new RegExp("(?:^|\\n)" + escaped + "\\s*\\{([^}]*)\\}"));
    return match ? match[1] : "";
  };
  const row = block("details.practice-row");
  assert.match(row, /grid-template-columns:\s*minmax\(0,\s*1fr\)\s+minmax\(0,\s*1\.15fr\)/,
    "the title and detail each get a shrinkable column instead of an auto track");
  const summary = block("details.practice-row > summary");
  assert.match(summary, /grid-column:\s*1/, "the title stays in the left column");
  assert.match(summary, /grid-row:\s*1\s*\/\s*span\s*3/, "the title spans the full disclosure block");
  assert.match(summary, /min-width:\s*0/, "the title can shrink without overflowing");
  assert.match(summary, /overflow-wrap:\s*anywhere/, "a long unbroken file name wraps inside the title column");
  const detail = block("details.practice-row > p");
  assert.match(detail, /grid-column:\s*2/, "detail, question and sources align in the right column");
  assert.match(detail, /min-width:\s*0/, "the detail column can shrink");
  assert.match(detail, /overflow-wrap:\s*anywhere/, "long detail sentences wrap instead of widening the column");
  assert.match(detail, /margin:\s*0/, "paragraph margins do not collide with the grid gap");
});
