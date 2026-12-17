"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const app = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");

function section(start, end) {
  const first = app.indexOf(start);
  const last = app.indexOf(end, first + start.length);
  assert.ok(first >= 0 && last > first, "Expected desktop UI functions");
  return app.slice(first, last);
}

const focus = [];
function button(id, { disabled = false, hidden = false } = {}) {
  return {
    tagName: "BUTTON",
    disabled,
    dataset: { reviewFileId: id },
    closest: () => hidden ? {} : null,
    focus: () => focus.push(id),
  };
}
const first = button("a");
const hidden = button("hidden", { hidden: true });
const disabled = button("disabled", { disabled: true });
const second = button("b");
const close = button("close");
let entries = [first, hidden, disabled, second];
let modal = false;
let previewVisible = false;
let active = first;
const harness = {
  document: {
    get activeElement() { return active; },
    contains: (element) => entries.includes(element),
    getElementById: (id) => id === "preview-close" ? close : null,
    querySelector: () => modal ? {} : null,
  },
  reviewListEl: { querySelectorAll: () => entries },
  deskIsVisible: () => true,
  previewPaneEl: { classList: {
    contains: () => !previewVisible,
    add: () => { previewVisible = false; },
    remove: () => { previewVisible = true; },
  } },
  previewTitleEl: {}, previewMetaEl: {}, previewBodyEl: {}, previewFootEl: {},
  loadFilePreview() {},
};
vm.createContext(harness);
vm.runInContext([
  "let previewTrigger, previewReviewFileId, previewFile, previewPage, previewPassword, previewFormatted, previewSheet, previewFit, previewSeq = 0;",
  section("function isTypingTarget(", "function showScreen("),
  section("function reviewPreviewButtons(", "function appendFileRow("),
  section("function openFilePreview(", "function renderPreviewLoading("),
].join("\n"), harness);

function key(keyName, target, extra = {}) {
  let prevented = false;
  harness.onReviewListKeydown({
    key: keyName, target, preventDefault() { prevented = true; }, ...extra,
  });
  return prevented;
}
assert.equal(key("ArrowDown", first), true);
assert.deepEqual(focus.splice(0), ["b"], "Down skips hidden and disabled rows");
assert.equal(key("ArrowUp", second), true);
assert.deepEqual(focus.splice(0), ["a"]);
assert.equal(key("ArrowUp", first), false, "Boundary does not wrap");
assert.equal(key("ArrowDown", { tagName: "SELECT" }), false);
assert.equal(key("ArrowDown", { tagName: "INPUT" }), false);
assert.equal(key("ArrowDown", { isContentEditable: true }), false);
for (const flag of ["ctrlKey", "metaKey", "altKey", "shiftKey", "isComposing", "defaultPrevented"]) {
  assert.equal(key("ArrowDown", first, { [flag]: true }), false, flag);
}
modal = true;
assert.equal(key("ArrowDown", first), false, "An open modal retains its keys");
modal = false;
assert.equal(key("Enter", first), false, "Enter is handled by the native button");
assert.deepEqual(focus.splice(0), []);

const longSourceName = "Client_Statement_".repeat(20) + ".pdf";
harness.openFilePreview({ original_name: longSourceName }, 1, first);
assert.equal(harness.previewTitleEl.textContent, longSourceName);
assert.equal(harness.previewTitleEl.title, longSourceName);
assert.equal(previewVisible, true);
assert.deepEqual(focus.splice(0), ["close"], "Focus moves into the opened preview");
harness.closeFilePreview();
assert.equal(previewVisible, false);
assert.deepEqual(focus.splice(0), ["a"], "Close restores focus to source row");

harness.openFilePreview({ original_name: "Invoice.pdf" }, 1, first);
focus.length = 0;
entries = [button("a"), second];
active = second;
harness.closeFilePreview();
assert.deepEqual(focus.splice(0), ["a"], "The same file regains focus after its row was replaced");

assert.match(app, /name\.addEventListener\("click", \(\) => openFilePreview\(file, 1, name\)\)/);
assert.match(app, /reviewListEl\.addEventListener\("keydown", onReviewListKeydown\)/);
assert.match(app, /if \(previewReviewFileId !== null && reviewKeyBlocked\(event\)\) return;\s+closeFilePreview\(\);/);
assert.match(html, /id="review-shortcuts"[^>]*>.*Enter opens the source; Esc closes it/);
console.log("document-review-shortcuts: row navigation, key safeguards and preview focus passed");
