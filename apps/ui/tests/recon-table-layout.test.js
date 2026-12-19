"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const css = fs.readFileSync(path.join(__dirname, "../recon-centre.css"), "utf8");
const app = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
const recon = fs.readFileSync(path.join(__dirname, "../recon-centre.js"), "utf8");

function cssBlock(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = css.match(new RegExp("(?:^|\\n)" + escaped + "\\s*\\{([^}]*)\\}"));
  return match ? match[1] : "";
}

function nthWidths(prefix, count, source = css) {
  const widths = [];
  for (let n = 1; n <= count; n += 1) {
    const re = new RegExp(prefix.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\s+th:nth-child\\(" + n + "\\)\\s*\\{[^}]*width:\\s*([0-9.]+)%");
    const match = source.match(re);
    if (match) widths.push(Number(match[1]));
  }
  return widths;
}

function sum(list) {
  return Math.round(list.reduce((total, n) => total + n, 0) * 100) / 100;
}

function minWidth(selector) {
  const match = cssBlock(selector).match(/min-width:\s*([0-9.]+)px/);
  return match ? Number(match[1]) : null;
}

// The workbench must fit the normal ~836px sheet at 150% scaling without
// hiding Status/Confidence/Source A/B/Party/Amounts/Difference/Exception or
// Investigate off the right edge. Source evidence folds away below 1501px.
const workbenchMin = minWidth(".rc-workbench-table");
assert.ok(workbenchMin !== null && workbenchMin <= 760, "workbench floor fits the normal sheet, got " + workbenchMin);
const baseCss = css.slice(0, css.indexOf("@media (min-width: 1501px)"));
const baseWidths = nthWidths(".rc-workbench-table", 11, baseCss);
assert.equal(baseWidths.length, 10, "ten visible workbench columns at normal width");
assert.equal(sum(baseWidths), 100, "normal-width workbench percentages total 100%, got " + sum(baseWidths));
assert.match(css, /\.rc-workbench-table th:nth-child\(10\),\s*\.rc-workbench-table td:nth-child\(10\)\s*\{\s*display:\s*none;\s*\}/,
  "Source evidence column folds away at normal width");
const wideMedia = css.slice(css.indexOf("@media (min-width: 1501px)"));
assert.ok(wideMedia.length > 0, "wide-screen media query exists");
const wideChunk = wideMedia.slice(0, wideMedia.indexOf("}\n\n"));
assert.match(wideChunk, /display:\s*table-cell/, "Source evidence returns on wide screens");
const wideWidths = [];
for (let n = 1; n <= 11; n += 1) {
  const match = wideChunk.match(new RegExp("th:nth-child\\(" + n + "\\)\\s*\\{[^}]*width:\\s*([0-9.]+)%"));
  if (match) wideWidths.push(Number(match[1]));
}
assert.equal(wideWidths.length, 11, "all eleven wide-screen columns carry widths");
assert.equal(sum(wideWidths), 100, "wide-screen workbench percentages total 100%, got " + sum(wideWidths));

// Exception Centre and Run History use measured percentages that total 100 and
// stay word-safe at the same sheet width.
for (const [selector, count] of [[".rc-exception-table", 9], [".rc-run-history-table", 12]]) {
  const floor = minWidth(selector);
  assert.ok(floor !== null && floor <= 760, selector + " floor fits the normal sheet, got " + floor);
  const widths = nthWidths(selector, count);
  assert.equal(widths.length, count, selector + " has a width for each column");
  assert.equal(sum(widths), 100, selector + " percentages total 100%, got " + sum(widths));
}

// The sheet never scrolls sideways; wide tables scroll inside their own
// bounded, focusable container with a visible scrollbar.
const sheet = cssBlock(".recon-sheet");
assert.match(sheet, /overflow-x:\s*clip/, "recon sheet clips page-level sideways scroll");
assert.match(css, /@media \(max-width: 1280px\)\s*\{[\s\S]*?\.recon-sheet\s*\{\s*padding:\s*20px 18px 38px;/, "normal desktop widths get slimmer sheet padding");
const wrap = cssBlock(".rc-table-wrap");
assert.match(wrap, /min-width:\s*0/, "table wrapper can shrink");
assert.match(wrap, /max-width:\s*100%/, "table wrapper stays inside the card");
assert.match(wrap, /overflow-x:\s*auto/, "overflowing tables scroll inside the wrapper");
assert.match(wrap, /scrollbar-color:/, "the horizontal scrollbar is visible");
assert.match(css, /\.rc-table-wrap:focus-visible\s*\{[^}]*outline:/, "scroll container shows keyboard focus");
assert.match(recon, /role:\s*"region",\s*\n\s*tabindex:\s*"0",\s*\n\s*"aria-label":\s*"Reconciliation rows"/,
  "workbench scroll region is keyboard accessible");
assert.match(recon, /"aria-label":\s*"Exception queue"/, "exception scroll region is labelled");
assert.match(recon, /"aria-label":\s*"Run history"/, "run history scroll region is labelled");

// Compact type keeps headers and pills inside their measured columns.
assert.match(css, /\.rc-workbench-table th\s*\{[^}]*font-size:\s*8px/, "workbench header fits narrow columns");
assert.match(css, /\.rc-workbench-table td\.rc-num\s*\{[^}]*white-space:\s*normal/, "large amounts wrap instead of overlapping");
assert.match(css, /\.rc-exception-table th\s*\{[^}]*font-size:\s*8px/, "exception header fits");
assert.match(css, /\.rc-run-history-table th\s*\{[^}]*font-size:\s*8px/, "run history header fits");

// Legacy reconciliation exports (exceptions workbook / one-page summary) go
// through the shared export-warning consent guard and retry after acceptance.
const legacyStart = app.indexOf("async function exportReconFile(");
const legacyEnd = app.indexOf("\n}", legacyStart) + 2;
const legacy = app.slice(legacyStart, legacyEnd);
assert.ok(legacy.length > 100, "legacy recon export function found");
assert.match(legacy, /guardExportWrite\(\(\)\s*=>\s*fn\(periodId\)\)/, "legacy recon export asks for consent through the shared guard");
assert.match(legacy, /result\.cancelled/, "cancelling the sharing notice is handled quietly");

assert.match(cssBlock(".rc-workbench-table"), /min-width/, "workbench block exists");
assert.match(cssBlock(".rc-table.rc-workbench-table th"), /font-size:\s*8px/, "workbench header metric rule exists");

// The studio skin's `html[data-skin="studio"] th` rule outranks a single-class
// table selector and forced 9.5px / 0.10em tracking on these dense registers,
// clipping CONFIDENCE and COUNTERPARTY at the normal window width. The dense
// table rules must carry two classes so the compact 8px sizes actually win.
const studioCss = fs.readFileSync(path.join(__dirname, "../skin/studio.css"), "utf8");
assert.match(studioCss, /html\[data-skin="studio"\]\s+th\s*\{[^}]*font-size:\s*9\.5px/, "studio th rule is the cascade this guards against");
for (const selector of [".rc-table.rc-workbench-table th", ".rc-table.rc-exception-table th", ".rc-table.rc-run-history-table th"]) {
  const block = cssBlock(selector);
  assert.match(block, /font-size:\s*8px/, selector + " keeps its 8px header size in the studio skin");
  assert.match(block, /letter-spacing:\s*0\.02em/, selector + " keeps its compact tracking");
}

// Column shares at the normal ~830px sheet: Confidence and Party need room
// for whole header words; amounts keep their gutter; Exception gets the widest
// block after the two source columns, and Investigate stays whole.
assert.ok(baseWidths[1] >= 8.5, "Confidence fits its whole header, got " + baseWidths[1] + "%");
assert.ok(baseWidths[2] >= 13.4 && baseWidths[3] >= 13.4, "Source A/B keep reference room");
assert.ok(baseWidths[4] >= 9.5, "Party / counterparty fits its whole header, got " + baseWidths[4] + "%");
assert.ok(baseWidths[5] >= 8.5 && baseWidths[6] >= 8.5 && baseWidths[7] >= 8.5, "amount columns keep a readable share");
assert.ok(baseWidths[8] >= 10, "Exception gets room for its pill");
assert.ok(baseWidths[9] >= 8, "Investigate stays whole, got " + baseWidths[9] + "%");
assert.match(cssBlock(".rc-workbench-table td"), /padding:\s*6px 5px/, "workbench cells keep a gutter between values");

const exceptionWidths = nthWidths(".rc-exception-table", 9);
assert.ok(exceptionWidths[2] >= 27, "Exception description gets the widest data column, got " + exceptionWidths[2] + "%");
assert.ok(exceptionWidths[5] <= 10, "Status column stays compact");
assert.ok(exceptionWidths[6] <= 8, "Severity column stays compact");
assert.ok(exceptionWidths[8] >= 8, "Investigate stays whole in Exception Centre, got " + exceptionWidths[8] + "%");

console.log("recon table layout: workbench/exception/history widths, scroll regions and legacy export guard passed");
