/**
 * The support screens cannot be rendered here (no jsdom, no React test runner),
 * so this file pins the pure decisions the screens depend on, plus two source
 * guards for the one mistake that would be a privacy incident: a customer
 * screen showing an internal note, or a customer page asking for desk scope.
 *
 * Run from the repo root: node apps/web/tests/support-ui.test.mjs
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript-legacy";

const root = new URL("../../../", import.meta.url);

function load(file) {
  const module = { exports: {} };
  const js = ts.transpileModule(fs.readFileSync(new URL(file, root), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  vm.runInNewContext(js, {
    exports: module.exports,
    module,
    require: (name) => {
      throw new Error(`supportClient must stay pure; it imported ${name}`);
    },
    console,
    URL,
  });
  return module.exports;
}

const helpers = load("apps/web/src/lib/supportClient.ts");

// --- a long thread is never passed off as whole -----------------------------

test("a thread at the server's cap says so", () => {
  assert.deepEqual({ ...helpers.threadLimits(3) }, { shown: 3, atLimit: false });
  assert.equal(helpers.threadLimits(499).atLimit, false);
  assert.equal(helpers.threadLimits(500).atLimit, true);
  assert.equal(helpers.threadLimits(501).atLimit, true);
  assert.deepEqual({ ...helpers.threadLimits(Number.NaN) }, { shown: 0, atLimit: false });
  assert.equal(helpers.THREAD_MESSAGE_LIMIT, 500);
  // The server's own flag wins over the count, so a truncated short page says so.
  assert.equal(helpers.threadLimits(12, true).atLimit, true);
  assert.equal(helpers.threadLimits(12, false).atLimit, false);
});

// --- one keypress, one message ---------------------------------------------

test("Enter sends, Shift+Enter is a new line, an IME is left alone", () => {
  assert.equal(helpers.isSendKey({ key: "Enter" }), true);
  assert.equal(helpers.isSendKey({ key: "Enter", shiftKey: true }), false);
  assert.equal(helpers.isSendKey({ key: "Enter", altKey: true }), false);
  assert.equal(helpers.isSendKey({ key: "Enter", metaKey: true }), false);
  assert.equal(helpers.isSendKey({ key: "Enter", isComposing: true }), false);
  assert.equal(helpers.isSendKey({ key: "Enter", keyCode: 229 }), false);
  assert.equal(helpers.isSendKey({ key: "a" }), false);
  assert.equal(helpers.isSendKey({ key: " " }), false);
});

// --- a dropped connection reads like one -----------------------------------

test("a failed call becomes a sentence a customer can act on", () => {
  const offline = helpers.OFFLINE_MESSAGE;
  assert.ok(offline.length > 20);
  for (const error of [
    new TypeError("Failed to fetch"),
    new TypeError("Load failed"),
    new Error("NetworkError when attempting to fetch resource."),
    new Error("fetch failed"),
    new Error(""),
    null,
    undefined,
  ]) {
    assert.equal(helpers.describeFailure(error), offline, `for ${String(error)}`);
  }
  assert.equal(
    helpers.describeFailure(new Error("Write at least 10 characters so the request is clear")),
    "Write at least 10 characters so the request is clear",
  );
  assert.equal(
    helpers.describeFailure(new Error("Your session has ended. Sign in again to continue.")),
    "Your session has ended. Sign in again to continue.",
  );
  assert.equal(helpers.describeFailure(new Error("x".repeat(500))).length, 240);
});

// --- history reads as words, not enum names --------------------------------

test("a change in the history is described in words", () => {
  assert.deepEqual(
    { ...helpers.describeEvent("status", "open", "waiting_on_customer") },
    { label: "Status changed", from: "Needs an answer", to: "Waiting on customer" },
  );
  assert.deepEqual(
    { ...helpers.describeEvent("priority", "normal", "urgent") },
    { label: "Priority changed", from: "Normal", to: "Urgent" },
  );
  assert.deepEqual(
    { ...helpers.describeEvent("created", "", "web") },
    { label: "Request opened", from: "", to: "" },
  );
  assert.equal(helpers.describeEvent("reopened", "closed", "open").label, "Reopened");
  assert.equal(helpers.describeEvent("assignee", "", "ca@firm.example").to, "ca@firm.example");
  assert.equal(
    helpers.describeEvent("note", "", "Check the August dump first.").to,
    "Check the August dump first.",
  );
  assert.equal(helpers.describeEvent("something_new").label, "something_new");
  assert.equal(helpers.describeEvent("").label, "Change");
});

// --- delivery honesty, restated -------------------------------------------

test("only a real send is a success, and only a real follow-up offers an address", () => {
  for (const state of ["not_configured", "no_address", "failed", "none", undefined]) {
    const notice = helpers.deliveryNotice(state ? { state } : undefined);
    assert.notEqual(notice.tone, "success", `${String(state)} must not look sent`);
    assert.equal(notice.followUp, true);
    assert.doesNotMatch(notice.title, /^sent/i);
  }
  const queued = helpers.deliveryNotice({ state: "queued" });
  assert.equal(queued.tone, "warning");
  assert.match(queued.title, /queued/i);
  assert.match(queued.detail, /next mail run/i);
  const sent = helpers.deliveryNotice({ state: "sent", recipient: "ca@firm.example" });
  assert.equal(sent.tone, "success");
  assert.equal(sent.followUp, false);
});

// --- source guards: the two ways an internal note could leak ---------------

const customerThread = fs.readFileSync(
  new URL("apps/web/src/pages/SupportThread.tsx", root),
  "utf8",
);

test("the customer thread drops internal turns and never asks for desk scope", () => {
  assert.match(customerThread, /filter\(\(message\) => !message\.internal\)/);
  assert.doesNotMatch(customerThread, /"desk"/);
  assert.doesNotMatch(customerThread, /deliveryNotice|Internal note/);
});

test("the desk thread posts the fields the backend reads", () => {
  const opsThread = fs.readFileSync(
    new URL("apps/web/src/pages/support/OpsThread.tsx", root),
    "utf8",
  );
  for (const action of ['action: "reply"', 'action: "note"', 'action: "status"', 'action: "priority"', 'action: "assign"']) {
    assert.ok(opsThread.includes(action), `desk thread should send ${action}`);
  }
  assert.match(opsThread, /assign: assignValue/);
  assert.doesNotMatch(opsThread, /assigned_email:/);
});
