"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  SUGGESTIONS,
  MAX_MESSAGE,
  truncate,
  buildEscalationSummary,
} = require("../support-bot.js");

const UI_DIR = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(UI_DIR, "index.html"), "utf8");

/* --- pure helpers ------------------------------------------------------- */

assert.equal(truncate("hello", 10), "hello");
assert.equal(truncate("  hello  ", 10), "hello");
const clipped = truncate("abcdefghij".repeat(5), 12);
assert.equal(clipped.length, 12);
assert.ok(clipped.endsWith("…"));

assert.ok(Array.isArray(SUGGESTIONS) && SUGGESTIONS.length >= 5);
for (const item of SUGGESTIONS) {
  assert.equal(typeof item, "string");
  assert.ok(item.trim().length > 5);
}

/* The summary must carry only what the customer typed. */
const messages = [
  { role: "user", text: "my GSTR-2B import fails on the third file" },
  { role: "assistant", text: "a long assistant answer that must not be sent" },
  { role: "user", text: "ok now the export is empty" },
  { role: "assistant", text: "another long assistant answer" },
];
const summary = buildEscalationSummary(messages);
assert.ok(summary.includes("GSTR-2B"), "summary keeps the customer's words");
assert.ok(summary.includes("export is empty"), "summary keeps the latest question");
assert.ok(!summary.includes("assistant answer"), "summary never includes bot replies");

const capped = buildEscalationSummary(
  [{ role: "user", text: "word ".repeat(400) }],
  300,
);
assert.ok(capped.length <= 300, "summary is capped");

assert.equal(buildEscalationSummary([]), "");
assert.equal(
  buildEscalationSummary([{ role: "assistant", text: "only bot words" }]),
  "",
);

/* The chat must never send more than the bridge accepts. */
assert.ok(MAX_MESSAGE <= 1200);
assert.ok(buildEscalationSummary(messages, 1500).length <= 1500);

/* --- index.html wiring -------------------------------------------------- */

for (const id of [
  "chat-launcher",
  "chat-panel",
  "chat-messages",
  "chat-suggestions",
  "chat-typing",
  "chat-input",
  "chat-send",
  "chat-consent",
  "chat-new",
  "chat-close",
]) {
  assert.ok(html.includes(`id="${id}"`), `index.html must contain #${id}`);
}
assert.ok(
  html.includes('href="support-bot.css"'),
  "index.html must load support-bot.css",
);
assert.ok(
  html.includes('src="support-bot.js" defer'),
  "index.html must load support-bot.js",
);

/* The composer must cap what the customer can type. */
assert.ok(html.includes('maxlength="1200"'), "composer caps input length");

console.log("support-bot behavior tests passed");
