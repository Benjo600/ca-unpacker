import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript";
const root = new URL("../../../", import.meta.url);

function load(file, require = (name) => { throw new Error(name); }, globals = {}) {
  const module = { exports: {} };
  const js = ts.transpileModule(fs.readFileSync(new URL(file, root), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  vm.runInNewContext(js, { exports: module.exports, module, require, Response, Request, Headers, URL, console, ...globals });
  return module.exports;
}
const shared = "supabase/functions/_shared/";
const releases = load(shared + "releases.ts");
const cors = load(shared + "cors.ts");
const validate = load(shared + "validate.ts", (name) => {
  if (name === "./cors.ts") return cors;
  throw new Error(name);
});
const sample = {
  version: "1.3.0", title: "Test installer", release_notes: "Test notes",
  installer_url: "https://github.com/example/example/releases/download/v1.3.0/Setup.exe",
  installer_sha256: "a".repeat(64), installer_size: 100, mandatory: false, published_at: null,
  created_by: "not-for-customer", status: "draft",
};

test("admin-published release is the only one offered by portal and desktop", async () => {
  let handler, enabled = false, authenticated = true, candidate = { ...sample }, queries = 0;
  const deps = {
    "../_shared/auth.ts": {
      requireUser: async () => { if (!authenticated) throw cors.errorResponse("Sign in", 401); },
      serviceClient: () => ({
        from(table) {
          assert.equal(table, "app_releases");
          return { select: () => ({ eq(column, value) {
            assert.equal(column, "status");
            assert.equal(value, "published");
            return { maybeSingle: async () => {
              queries++;
              return { data: candidate?.status === "published" ? candidate : null };
            }};
          }}) };
        },
      }),
    },
    "../_shared/cors.ts": cors, "../_shared/releases.ts": releases, "../_shared/validate.ts": validate,
  };
  load("supabase/functions/latest-release/index.ts", (name) => deps[name], {
    Deno: { serve: (fn) => { handler = fn; }, env: { get: () => String(enabled) } },
  });
  const endpoint = "https://example.invalid/functions/v1/latest-release";
  const get = () => handler(new Request(endpoint));
  const post = (current_version) => handler(new Request(endpoint, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ current_version, platform: "windows", arch: "x64" }),
  }));
  authenticated = false;
  assert.equal((await get()).status, 401);
  authenticated = true;
  assert.equal((await (await get()).json()).release, null);
  assert.equal(queries, 0);
  enabled = true;
  assert.equal((await (await get()).json()).release, null);
  assert.equal((await (await post("1.2.0")).json()).update_available, false);
  candidate = { ...sample, status: "published" };
  const res = await get();
  assert.match(res.headers.get("cache-control"), /no-store/);
  const web = (await res.json()).release;
  const desktop = (await (await post("1.2.0")).json()).release;
  assert.deepEqual(web, desktop);
  assert.equal(web.created_by, undefined);
  assert.equal((await (await post("1.3.0")).json()).update_available, false);
  candidate.status = "withdrawn";
  assert.equal((await (await get()).json()).release, null);
  assert.equal((await (await post("1.2.0")).json()).update_available, false);
});

test("portal rejects a malformed or unapproved installer response", () => {
  const { parseCustomerRelease } = load("apps/web/src/lib/customerReleaseManifest.ts");
  assert.equal(parseCustomerRelease({ ...sample }).version, "1.3.0");
  assert.equal(parseCustomerRelease(null), null);
  assert.throws(() => parseCustomerRelease({ ...sample, installer_url: "https://unapproved.example/setup.exe" }));
  assert.throws(() => parseCustomerRelease({ ...sample, installer_sha256: "none" }));
});
