"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { TERMS, searchTerms } = require("../glossary.js");

test("blank search returns the grouped glossary without losing terms", () => {
  assert.equal(searchTerms(" ").length, TERMS.length);
  assert.ok(new Set(TERMS.map(term => term.group)).size >= 3);
  assert.equal(new Set(TERMS.map(term => term.term)).size, TERMS.length);
  assert.notStrictEqual(searchTerms(""), TERMS);
});
test("query matches names, aliases, definition and group case-insensitively", () => {
  assert.deepEqual(searchTerms("text in a scan").map(t => t.term), ["OCR"]);
  assert.deepEqual(searchTerms("TABLE MATCHING bank").map(t => t.term), ["Bank reconciliation"]);
  assert.ok(searchTerms("Plan usage").every(t => t.group === "Plan usage"));
});
test("form number works with spaces, hyphens or no punctuation", () => {
  for (const q of ["GSTR-2B", "gstr 2b", "GSTR2B", "GSTR–2B"]) {
    assert.deepEqual(searchTerms(q).map(t => t.term), ["GSTR-2B"]);
  }
});
test("blank punctuation returns all; no matching result on an unrelated query", () => {
  assert.equal(searchTerms("—").length, TERMS.length);
  assert.deepEqual(searchTerms("unrelated phrase past all terms"), []);
});
test("desktop shell wires the accessible local dialog and its scripts", () => {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  assert.match(html, /id="glossary-launcher"[^>]*aria-haspopup="dialog"[^>]*aria-controls="glossary-dialog"/);
  assert.match(html, /<dialog id="glossary-dialog"[^>]*aria-labelledby="glossary-title"/);
  assert.match(html, /<label for="glossary-search"/);
  assert.match(html, /id="glossary-count"[^>]*aria-live="polite"/);
  assert.match(html, /<script src="glossary\.js" defer><\/script>/);
  assert.match(html, /<link rel="stylesheet" href="glossary\.css"/);
});
