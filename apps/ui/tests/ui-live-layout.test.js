"use strict";

// Layout regressions for the live-window stress findings that live in CSS:
// sticky spot-check headers painting over scrolled rows, and clients-list
// truncation of the full profile / latest month at the default window width.

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const UI_DIR = path.join(__dirname, "..");
const css = fs.readFileSync(path.join(UI_DIR, "styles.css"), "utf8");
const app = fs.readFileSync(path.join(UI_DIR, "app.js"), "utf8");
const recon = fs.readFileSync(path.join(UI_DIR, "recon-centre.js"), "utf8");
const reconCss = fs.readFileSync(path.join(UI_DIR, "recon-centre.css"), "utf8");

function cssBlock(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = css.match(new RegExp("(?:^|\\n)" + escaped + "\\s*\\{([^}]*)\\}"));
  return match ? match[1] : "";
}

// ---- F6: spot-check sticky header pins flush to the scrolling pane -------

const paneDump = cssBlock("#pane-dump");
assert.match(paneDump, /--pane-dump-pad-top:\s*28px/, "pane top padding is a variable the sticky header can follow");
assert.match(paneDump, /padding:\s*var\(--pane-dump-pad-top\)\s+32px\s+36px/, "pane keeps its original padding shape");

const stickyHead = cssBlock("#pane-dump .preview-table thead th");
assert.match(stickyHead, /position:\s*sticky/, "spot-check header stays pinned");
assert.match(
  stickyHead,
  /top:\s*calc\(-1 \* var\(--pane-dump-pad-top, 28px\) - 1px\)/,
  "header is pulled above the pane's padding so rows cannot show in a strip above it"
);
assert.match(stickyHead, /z-index:\s*3/, "header paints above scrolled rows");
assert.match(stickyHead, /background:\s*var\(--surface-head\)/, "header background is opaque so rows pass behind it");
assert.match(
  css,
  /@media \(max-width: 900px\)\s*\{[\s\S]{0,400}?#pane-dump\s*\{[^}]*--pane-dump-pad-top:\s*22px[\s\S]{0,120}?padding:\s*var\(--pane-dump-pad-top\)\s+18px\s+28px/,
  "narrow layout updates the padding variable with the sheet padding"
);

// ---- F10b: clients list shows the full profile and latest-month label ----

const profile = cssBlock("#pane-clients .client-row .client-profile");
assert.match(profile, /white-space:\s*normal/, "profile may wrap onto a second line instead of clipping");
assert.match(profile, /overflow:\s*visible/, "profile text is not hidden inside an ellipsis box");
assert.match(profile, /overflow-wrap:\s*break-word/, "an unbroken entity word still wraps inside the column");
assert.match(profile, /line-height:\s*1\.3/, "wrapped profile lines stay compact");

const narrow = css.slice(css.indexOf("@media (max-width: 1180px)"));
assert.match(
  narrow,
  /--client-cols:\s*minmax\(0,\s*1\.35fr\)\s+minmax\(0,\s*1\.15fr\)\s+128px\s+80px\s+116px/,
  "default-width layout gives latest month room for its header and 'No periods yet'"
);
assert.match(narrow, /#pane-clients \.ledger-head,\s*#pane-clients \.client-row\s*\{[^}]*gap:\s*12px/, "tighter gutters give the profile more room");
const mobile = css.slice(css.indexOf("@media (max-width: 900px)"));
assert.match(
  mobile,
  /--client-cols:\s*minmax\(0,\s*1\.2fr\)\s+minmax\(0,\s*1fr\)\s+116px\s+80px\s+108px/,
  "narrow layout keeps the latest month column whole"
);
assert.match(app, /profile\.title = profile\.textContent/, "the full profile stays available as a hover tooltip");
assert.match(app, /latest\.title = client\.latest_period/, "the latest month keeps its full tooltip");

// ---- F3 minor: workbench search placeholder fits the default filter bar ---

assert.ok(
  recon.includes('placeholder: "Search reference, party or GSTIN"'),
  "workbench search placeholder is short enough for the default 1680 filter bar"
);
assert.equal(
  recon.includes("Search reference, party, GSTIN, source file or explanation"),
  false,
  "the long placeholder that clipped mid-word is gone"
);
const searchRule = reconCss.match(/\.rc-search\s*\{([^}]*)\}/);
assert.ok(searchRule, "search input rule exists");
assert.match(searchRule[1], /min-width:\s*220px/, "search keeps its minimum width");
assert.match(searchRule[1], /text-overflow:\s*ellipsis/, "typed search text cannot clip mid-word");
assert.match(reconCss, /\.rc-search::placeholder\s*\{[^}]*text-overflow:\s*ellipsis/, "placeholder ellipsizes cleanly on narrower bars");

console.log("ui-live layout: sticky spot-check header, clients profile/latest-month layout and search placeholder passed");
