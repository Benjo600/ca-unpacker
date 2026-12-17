"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { test } = require("node:test");
const { bindWorkspaceSettings } = require("../workspace-settings.js");
const html = fs.readFileSync(path.resolve(__dirname, "../index.html"), "utf8");
function node(props = {}) {
  return Object.assign({
    events: {}, textContent: "", hidden: false, disabled: false, calls: 0,
    addEventListener(name, fn) { this.events[name] = fn; },
    click() { this.calls++; this.events.click?.(); },
  }, props);
}
function make(missing, getInstalledVersion) {
  const ids = [
    "settings-open", "settings-dialog", "settings-close", "settings-output-folder",
    "settings-app-version", "settings-import-limits", "settings-change-output",
    "settings-open-support", "change-output", "support-open", "output-path",
    "update-version", "import-file-limits",
  ];
  const nodes = Object.fromEntries(ids.filter(x=>x!==missing).map(id=>[id,node()]));
  Object.assign(nodes["settings-dialog"], { open: true, close(){this.open=false;} });
  bindWorkspaceSettings({ getElementById:id=>nodes[id] }, getInstalledVersion);
  return nodes;
}
test("desktop shell includes real actions next to the existing profession preference", () => {
  for (const s of ["Processing &amp; review", "Storage &amp; exports", "Diagnostics",
    'id="default-profession-form"', 'id="settings-open-support"', 'src="workspace-settings.js" defer']) assert.ok(html.includes(s),s);
});
test("shows the current folder and existing limits and refreshes on reopening", () => {
  const n=make(undefined, () => "2.7.0");
  n["output-path"].value="C:\\Example\\Packs";
  n["import-file-limits"].textContent="Up to 400 files per import.";
  n["update-version"].textContent="2.8.0";
  n["settings-open"].click();
  assert.equal(n["settings-output-folder"].textContent,"C:\\Example\\Packs");
  assert.equal(n["settings-import-limits"].textContent,"Up to 400 files per import.");
  assert.equal(n["settings-app-version"].textContent,"Installed version 2.7.0");
  n["output-path"].value="";
  n["settings-open"].click();
  assert.equal(n["settings-output-folder"].textContent,"No output folder selected");
  assert.equal(n["settings-app-version"].textContent,"Installed version 2.7.0");
});
test("hands off to the actual picker and support actions after closing Settings", () => {
  for (const [shortcut,source] of [["settings-change-output","change-output"],["settings-open-support","support-open"]]) {
    const n=make();
    n[source].events.click=()=>assert.equal(n["settings-dialog"].open,false);
    n[shortcut].click();n[shortcut].click();
    assert.equal(n[source].calls,1);
  }
});
test("leaves an in-progress preference save undisturbed", () => {
  const n=make(); n["settings-close"].disabled=true;
  n["settings-change-output"].click();
  assert.equal(n["change-output"].calls,0);
  assert.equal(n["settings-dialog"].open,true);
});
test("does not expose a pretend action if its original control is absent", () => {
  const n=make("support-open");assert.equal(n["settings-open-support"].disabled,true);
});

test("unavailable installed version is named explicitly and never guessed from the pending update", () => {
  let version;
  const n = make(undefined, () => version);
  n["update-version"].textContent = "9.9.0";
  n["settings-open"].click();
  assert.equal(n["settings-app-version"].hidden, false);
  assert.equal(n["settings-app-version"].textContent, "Installed version unavailable");
  version = " 2.7.0 ";
  n["settings-open"].click();
  assert.equal(n["settings-app-version"].textContent, "Installed version 2.7.0");
});

test("cleared bridge output clears setup and Settings instead of showing the previous folder", () => {
  const { runInNewContext } = require("node:vm");
  const app = fs.readFileSync(path.resolve(__dirname, "../app.js"), "utf8");
  const render = app.slice(app.indexOf("function setOutputLabel("), app.indexOf("function setPathWarnings("));
  const n = make();
  n["output-label"] = node();
  const applyOutput = runInNewContext(render + "\nsetOutputLabel", {
    document: { getElementById: id => n[id] },
  });
  applyOutput("C:\\Example\\OldExports");
  n["settings-open"].click();
  assert.equal(n["settings-output-folder"].textContent, "C:\\Example\\OldExports");
  applyOutput("");
  n["settings-open"].click();
  assert.equal(n["output-path"].value, "");
  assert.equal(n["output-label"].textContent, "No output folder");
  assert.equal(n["settings-output-folder"].textContent, "No output folder selected");
});
