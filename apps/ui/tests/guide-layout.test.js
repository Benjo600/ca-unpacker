"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
const css = fs.readFileSync(path.join(__dirname, "../styles.css"), "utf8");
const app = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");

// The onboarding guide is a flow sibling above the panes, never a fixed card
// floating over the form it asks the person to fill in.
const workspace = html.indexOf('<div class="desk-workspace">');
const guideStart = html.indexOf('<aside id="guide"');
const guideEnd = html.indexOf("</aside>", guideStart);
const panes = html.indexOf('<div class="desk-panes">');
assert.ok(workspace >= 0, "desk workspace exists");
assert.ok(guideStart > workspace, "guide lives inside the workspace");
assert.ok(guideEnd > guideStart && guideEnd < panes, "guide sits before the scrolling panes, not after them");
assert.equal((html.match(/id="guide"/g) || []).length, 1, "only one onboarding guide");
assert.ok(guideStart > html.indexOf('<div class="desk-nav"'), "guide follows the toolbar");
for (const id of ["guide-kicker", "guide-title", "guide-copy", "guide-list", "guide-skip"]) {
  const marker = `id="${id}"`;
  const at = html.indexOf(marker);
  assert.ok(at > guideStart && at < guideEnd, `${id} stays inside the guide`);
}
assert.match(html.slice(guideStart, guideEnd), /class="guide hidden"/, "guide starts hidden until a step applies");

function rule(selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = css.match(new RegExp(escaped + "\\s*\\{([^}]*)\\}"));
  return match ? match[1] : "";
}

const guideRule = rule(".guide");
assert.ok(guideRule, ".guide rule exists");
assert.doesNotMatch(guideRule, /position\s*:\s*fixed/, "guide is not a floating overlay");
assert.doesNotMatch(guideRule, /z-index\s*:/, "guide does not sit in an overlay layer");
assert.doesNotMatch(guideRule, /(^|[;\s])(right|bottom|top|left)\s*:/, "guide is not pinned into a corner");
assert.match(guideRule, /flex\s*:\s*0\s+0\s+auto/, "guide keeps its own height in the workspace column");
assert.match(guideRule, /display\s*:\s*grid/, "guide uses a compact grid layout");
assert.match(rule(".guide.hidden"), /display\s*:\s*none/, "hidden guide is removed from layout");

const workspaceRule = rule(".desk-workspace");
assert.match(workspaceRule, /flex-direction\s*:\s*column/, "workspace stacks toolbar, guide and panes");
const panesRule = rule(".desk-panes");
assert.match(panesRule, /flex\s*:\s*1/, "panes take the remaining height after the guide");
assert.match(panesRule, /min-height\s*:\s*0/, "panes can shrink inside the workspace column");

// Every step's highlight target still exists in the desktop document.
const highlights = [...app.matchAll(/highlight:\s*"([^"]+)"/g)].map((match) => match[1]);
assert.ok(highlights.length >= 8, "guide steps still declare highlights");
for (const selector of highlights) {
  const id = (selector.match(/^#([A-Za-z0-9_-]+)/) || [])[1];
  if (id) assert.ok(html.includes(`id="${id}"`), `highlight target #${id} exists in index.html`);
}

// Guide behaviour hooks remain wired.
assert.match(app, /function syncGuide\(/, "syncGuide still renders steps");
assert.match(app, /function dismissGuide\(/, "dismissGuide still persists dismissal");
assert.match(app, /getElementById\("guide-skip"\)\.addEventListener\("click", dismissGuide\)/, "Skip still dismisses");

console.log("guide layout: in-flow banner, all step highlights and hidden state verified");
