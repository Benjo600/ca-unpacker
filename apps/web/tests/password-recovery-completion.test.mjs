import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript-legacy";

const source = fs.readFileSync(new URL("../src/lib/recoveryCompletion.ts", import.meta.url), "utf8");
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const exports = {};
vm.runInNewContext(js, { exports });
const { recoveryCompletionNotice } = exports;

test("confirmed recovery sign-out gives normal next step", async () => {
  let calls = 0;
  const notice = await recoveryCompletionNotice(async () => {
    calls++;
    return { error: null };
  });
  assert.equal(calls, 1);
  assert.equal(notice, "Password updated. Sign in with your new password.");
});

test("a reported recovery sign-out error preserves the confirmed password change", async () => {
  const notice = await recoveryCompletionNotice(async () => ({ error: new Error("details") }));
  assert.match(notice, /^Password updated, but automatic sign-out could not be confirmed/);
  assert.doesNotMatch(notice, /details/);
});

test("a rejected recovery sign-out still confirms the password change", async () => {
  const notice = await recoveryCompletionNotice(async () => { throw new Error("network"); });
  assert.match(notice, /^Password updated, but automatic sign-out could not be confirmed/);
  assert.doesNotMatch(notice, /network/);
});
