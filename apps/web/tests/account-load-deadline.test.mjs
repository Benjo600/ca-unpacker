import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
import ts from "typescript-legacy";

const module = { exports: {} };
const source = fs.readFileSync(new URL("../src/lib/accountDeadline.ts", import.meta.url), "utf8");
vm.runInNewContext(ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText, { exports: module.exports, AbortController, setTimeout, clearTimeout });
const { withAccountDeadline } = module.exports;

test("a stalled account check times out and a new check can succeed", async () => {
  const lifetime = new AbortController();
  let firstSignal, resolveOld;
  const first = withAccountDeadline(lifetime.signal, (signal) => {
    firstSignal = signal;
    return new Promise((resolve) => { resolveOld = resolve; });
  }, 10);
  await assert.rejects(first, /took too long/);
  assert.equal(firstSignal.aborted, true);
  assert.equal(lifetime.signal.aborted, false);
  assert.equal(await withAccountDeadline(lifetime.signal, async () => 93), 93);
  resolveOld(97);
});

test("leaving the dashboard aborts a pending check and prevents another", async () => {
  const lifetime = new AbortController();
  let request;
  const pending = withAccountDeadline(lifetime.signal, (signal) => {
    request = signal;
    return new Promise(() => {});
  });
  lifetime.abort();
  await assert.rejects(pending, { name: "AbortError" });
  assert.equal(request.aborted, true);
  await assert.rejects(withAccountDeadline(lifetime.signal, async () => {
    assert.fail("must not start another check after leaving the dashboard");
  }), { name: "AbortError" });
});
