"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const source = process.env.UPDATE_RETRY_APP_SOURCE || path.join(__dirname, "../app.js");
const app = fs.readFileSync(source, "utf8");

function section(start, end) {
  const first = app.indexOf(start);
  const last = app.indexOf(end, first);
  assert(first >= 0 && last > first);
  return app.slice(first, last);
}

function scenario(api) {
  const handlers = {};
  const button = (id) => ({ addEventListener(event, callback) {
    assert.equal(event, "click");
    handlers[id] = callback;
  } });
  const available = {status: "available", version: "9.9.9"};
  const installed = [];
  const displayed = [];
  const context = vm.createContext({
    desktopApi: () => api,
    renderUpdateCard: (state) => displayed.push(state),
    syncUpdatePolling() {},
    updateInstallBtn: null,
    updateLaterBtn: null,
    updateCancelBtn: button("cancel"),
    updateDownloadBtn: button("download"),
    updatePopupInstallBtn: button("install_now"),
    available, installed,
    window: { confirm() { throw new Error("Unexpected confirmation"); } },
  });
  const declaration = app.match(/let updateAutoInstall(?:Pending|Version) = [^;]+;/);
  assert(declaration);
  vm.runInContext(`
    let updateState = available;
    ${declaration[0]}
    ${section("function applyUpdateResult", "async function refreshUpdateState")}
    ${section("async function runUpdateAction", "function dismissUpdateCard")}
    ${section("if (updateDownloadBtn) {", "if (updatePopupLaterBtn) {")}
  `, context);
  return {
    handlers, installed, displayed,
    async settle() { await new Promise((resolve) => setImmediate(resolve)); },
    update(state) { context.incoming = state; vm.runInContext("applyUpdateResult({update: incoming})", context); },
  };
}

const ready = {status: "ready", version: "9.9.9"};
const downloading = {status: "downloading", version: "9.9.9"};

async function test() {
  const api = (overrides = {}) => ({
    download_update: async () => ({update: downloading}),
    cancel_update_download: async () => ({update: downloading}),
    install_update: async () => ({ok: true}),
    ...overrides,
  });
  let calls = 0;
  const install = async () => { calls++; return {ok: true}; };
  const success = scenario(api({install_update: install}));
  success.handlers.install_now();
  await success.settle();
  success.update(ready);
  await success.settle();
  assert.equal(calls, 1, "the uninterrupted same-version attempt can install");
  success.update(ready);
  assert.equal(calls, 1, "the decision is consumed exactly once");

  calls = 0;
  const cancelled = scenario(api({install_update: install}));
  cancelled.handlers.install_now();
  await cancelled.settle();
  cancelled.handlers.cancel();
  // A successful download completion arriving before the cancellation response
  // can leave verified bytes available, but cannot authorize an install.
  cancelled.update(ready);
  await cancelled.settle();
  assert.equal(calls, 0, "cancel immediately withdraws install consent");
  cancelled.update({status: "available", version: "9.9.9"});
  cancelled.handlers.download();
  await cancelled.settle();
  cancelled.update(ready);
  assert.equal(calls, 0, "ordinary retry still requires an explicit install click");

  const failed = scenario(api({install_update: install}));
  failed.handlers.install_now();
  await failed.settle();
  failed.update({status: "error", version: "9.9.9", error: "Connection ended"});
  failed.update({status: "available", version: "9.9.9"});
  failed.handlers.download();
  await failed.settle();
  failed.update(ready);
  assert.equal(calls, 0, "prior failed attempt does not authorize a later download");

  const changed = scenario(api({install_update: install}));
  changed.handlers.install_now();
  await changed.settle();
  changed.update({status: "ready", version: "9.9.10"});
  assert.equal(calls, 0, "a different version requires a new choice");

  const rejected = scenario(api({
    download_update: async () => { throw new Error("Transport reset"); },
    install_update: install,
  }));
  rejected.handlers.install_now();
  await rejected.settle();
  rejected.update(ready);
  assert.equal(calls, 0, "an unacknowledged request cannot carry consent");
}
test().then(
  () => console.log("update retry consent checks passed"),
  (error) => { console.error(error); process.exitCode = 1; },
);
