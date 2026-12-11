#!/usr/bin/env node
/**
 * Bundle inspector.
 *
 * The desktop shell loads the UI from a `file://` URL inside WebView2. Chromium
 * refuses `<script type="module">` there, and a remote request would break the
 * offline promise. This script fails if the built bundle would do either.
 *
 * Run after `npm run build`:  node scripts/inspect-bundle.mjs
 */

import { readFile, stat } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const here = dirname(fileURLToPath(import.meta.url));
const bundlePath = join(here, "..", "dist", "ui-react.js");

/** URL-shaped strings that are identifiers, never requests. */
const SAFE_URL_PREFIXES = [
  "http://www.w3.org/", // SVG / XHTML namespace identifiers
  "https://react.dev/errors/", // message lookup strings, never fetched
  "https://reactjs.org/docs/error-decoder.html",
];

/** APIs that would actually reach the network. */
const NETWORK_APIS = [
  "fetch(",
  "XMLHttpRequest",
  "sendBeacon",
  "new WebSocket",
  "EventSource",
  "importScripts",
  "navigator.serviceWorker",
];

const failures = [];
const notes = [];

let source;
try {
  source = await readFile(bundlePath, "utf8");
} catch {
  console.error(`FAIL  no bundle at ${bundlePath}. Run \`npm run build\` first.`);
  process.exit(1);
}

const info = await stat(bundlePath);

/* ---- 1. classic script, not a module ----------------------------------- */

// Module syntax can only appear as a statement or a call, never inside a CSS
// comment (the layer's stylesheet is inlined into this file, and prose in it
// says things like "an export never wears panel chrome").
const modulePatterns = [
  { pattern: /(^|[;\n}])\s*import\s*[{*"']/, label: "static import" },
  { pattern: /\bimport\s*\(/, label: "dynamic import()" },
  { pattern: /\bimport\.meta\b/, label: "import.meta" },
  { pattern: /(^|[;\n}])\s*export\s*[{*]/, label: "export statement" },
  { pattern: /(^|[;\n}])\s*export\s+(default|const|function|class)\s/, label: "export statement" },
  { pattern: /(^|[;\n}])\s*require\s*\(/, label: "CommonJS require()" },
];

for (const { pattern, label } of modulePatterns) {
  const match = pattern.exec(source);
  if (match) {
    const index = match.index;
    const context = source.slice(Math.max(0, index - 40), index + 60);
    failures.push(`${label} found in the entry: ...${context}...`);
  }
}

if (!/^var CAUiReact\s*=/.test(source) && !/^\(function\s*\(/.test(source)) {
  failures.push(
    `entry does not look like an IIFE: starts with "${source.slice(0, 40)}"`,
  );
} else {
  notes.push(`IIFE wrapper present; global assigned as window.CAUiReact`);
}

if (!source.trimEnd().endsWith("})();")) {
  notes.push(
    `tail is "${source.trimEnd().slice(-40)}" (IIFE close, or an exports return)`,
  );
}

/* ---- 2. no network surface --------------------------------------------- */

for (const api of NETWORK_APIS) {
  const index = source.indexOf(api);
  if (index !== -1) {
    const context = source.slice(Math.max(0, index - 60), index + 80);
    failures.push(`network API "${api}" present: ...${context}...`);
  }
}

const urlPattern = /https?:\/\/[^\s"'`)\\]+/g;
const urls = [...new Set(source.match(urlPattern) ?? [])];
const unsafe = urls.filter(
  (url) => !SAFE_URL_PREFIXES.some((prefix) => url.startsWith(prefix)),
);
if (unsafe.length > 0) {
  failures.push(`remote URL(s) in the bundle: ${unsafe.join(", ")}`);
} else if (urls.length > 0) {
  notes.push(
    `${urls.length} URL string(s), all identifiers not requests: ${urls.join(", ")}`,
  );
}

/* ---- 3. no inline-script escape ---------------------------------------- */

if (source.includes("</script")) {
  failures.push("bundle contains `</script`, so it cannot be inlined safely");
}

/* ---- 4. no stray stylesheet reference ---------------------------------- */

for (const marker of ["@import", "@font-face", "url(data:"]) {
  if (source.includes(marker)) {
    failures.push(`styles leaked a "${marker}" reference into the bundle`);
  }
}

/* ---- report ------------------------------------------------------------- */

const kib = (bytes) => `${(bytes / 1024).toFixed(1)} KiB`;

console.log(`bundle: ${bundlePath}`);
console.log(`size:   ${kib(info.size)}`);
console.log(`head:   ${JSON.stringify(source.slice(0, 96))}`);
console.log(`tail:   ${JSON.stringify(source.trimEnd().slice(-96))}`);
for (const note of notes) console.log(`note:   ${note}`);

if (failures.length > 0) {
  console.error(`\nFAIL  ${failures.length} problem(s):`);
  for (const failure of failures) console.error(`  - ${failure}`);
  process.exit(1);
}

console.log("\nPASS  classic single-file bundle, no module syntax, no remote fetch.");
