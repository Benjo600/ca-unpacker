const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
const engine = fs.readFileSync(path.join(__dirname, "../../engine/dump.py"), "utf8");
function limit(name) {
  const match = engine.match(new RegExp("^" + name + "\\s*=\\s*([0-9_]+)\\s*$", "m"));
  assert.ok(match, "Missing engine limit: " + name);
  return Number(match[1].replaceAll("_", "")).toLocaleString("en-US");
}

const intake = html.slice(html.indexOf('id="drop-zone"'), html.indexOf('id="folder-processing"'));
const hint = intake.match(/<p[^>]*id="import-file-limits"[^>]*>(.*?)<\/p>/s);
assert.ok(hint, "File limits must be shown in the import drop zone");
assert.ok(hint[1].includes(limit("MAX_FOLDER_FILES") + " files per import"));
assert.ok(hint[1].includes(limit("MAX_PERIOD_FILES") + " documents per period"));
for (const id of ["add-files", "add-folder"]) {
  const button = intake.match(new RegExp('<button[^>]*id="' + id + '"[^>]*>'));
  assert.ok(button && button[0].includes('aria-describedby="import-file-limits"'), id + " must announce the limit");
  assert.ok(intake.indexOf(hint[0]) < intake.indexOf(button[0]), "Show limits before " + id);
}
console.log("Import limit hints match the intake engine and describe both import buttons.");
