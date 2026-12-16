import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript-legacy";

// Render both route components with just their hook inputs and the auth adapter
// substituted. Dispatch the actual form handler, not a copy of its logic.
function formFor(page, auth, pathAfterAuth = async () => "/app") {
  const source = fs.readFileSync(new URL(`../src/pages/${page}.tsx`, import.meta.url), "utf8");
  const js = ts.transpileModule(source, {
    compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
  }).outputText;
  const jsx = (type, props) => ({ type, props });
  const fields = page === "Signup"
    ? ["user@example.test", "Example123", "Test Firm"]
    : ["user@example.test", "Example123"];
  const changes = [];
  let stateIndex = 0;
  const destinations = [];
  const deps = {
    react: {
      useState: (initial) => {
        const index = stateIndex++;
        return [index < fields.length ? fields[index] : initial, (value) => changes.push([index, value])];
      },
      useRef: (initial) => ({ current: initial }),
    },
    "react/jsx-runtime": { jsx, jsxs: jsx },
    "react-router-dom": {
      Link: "Link",
      useSearchParams: () => [new URLSearchParams()],
      useNavigate: () => (...args) => destinations.push(args),
    },
    "../lib/postAuth": { pathAfterAuth },
    "../lib/supabase": { supabase: { auth } },
  };
  const exports = {};
  vm.runInNewContext(js, { exports, require: (name) => deps[name], window: { location: { origin: "https://example.test" } } });
  function find(node) {
    if (!node || typeof node !== "object") return undefined;
    if (node.type === "form") return node;
    return [node.props?.children].flat().map(find).find(Boolean);
  }
  const form = find(exports.default());
  return { submit: () => form.props.onSubmit({ preventDefault() {} }), changes, destinations, loadingIndex: fields.length + (page === "Signup" ? 2 : 1) };
}

for (const [page, method, expected] of [
  ["Login", "signInWithPassword", /could not sign in/i],
  ["Signup", "signUp", /could not create/i],
]) {
  test(`${page} recovers from a rejected request and can be retried`, async () => {
    let attempts = 0;
    const view = formFor(page, { [method]: async () => {
      if (++attempts === 1) throw new Error("Synthetic timeout");
      return { data: { session: {} }, error: null };
    } });
    await view.submit();
    assert.ok(view.changes.some(([, value]) => typeof value === "string" && expected.test(value)));
    assert.deepEqual(view.changes.at(-1), [view.loadingIndex, false]);
    await view.submit();
    assert.equal(attempts, 2);
    assert.equal(view.destinations[0][0], "/app");
  });

  test(`${page} sends one request while submit is already pending`, async () => {
    let settle, attempts = 0;
    const response = new Promise((resolve) => { settle = resolve; });
    const view = formFor(page, { [method]: () => { attempts++; return response; } });
    const first = view.submit();
    const second = view.submit();
    settle({ data: { session: {} }, error: null });
    await Promise.all([first, second]);
    assert.equal(attempts, 1);
    assert.equal(view.destinations.length, 1);
  });
}

for (const [page, method, expected] of [
  ["Login", "signInWithPassword", "Could not sign in. Check your email and password, or reset your password."],
  ["Signup", "signUp", "Could not create the account. Check your details and try again. If you already have an account, log in instead."],
]) {
  test(`${page} gives safe next steps without displaying backend error details`, async () => {
    let attempts = 0;
    const view = formFor(page, { [method]: async () => {
      if (++attempts === 1) return { error: { message: "Synthetic upstream error: internal diagnostic id 987" } };
      return { data: { session: {} }, error: null };
    } });
    await view.submit();
    assert.ok(view.changes.some(([, value]) => value === expected));
    assert.ok(!view.changes.some(([, value]) => String(value).includes("internal diagnostic")));
    assert.deepEqual(view.changes.at(-1), [view.loadingIndex, false]);
    assert.equal(view.destinations.length, 0);
    await view.submit();
    assert.equal(attempts, 2);
    assert.equal(view.destinations[0][0], "/app");
  });
}
