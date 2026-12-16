import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript-legacy";
const root = new URL("../../../", import.meta.url);

function load(file, require = (name) => { throw new Error(name); }, globals = {}) {
  const module = { exports: {} };
  const js = ts.transpileModule(fs.readFileSync(new URL(file, root), "utf8").replaceAll("import.meta.env.", "__testEnv."), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  vm.runInNewContext(js, { exports: module.exports, module, require, Response, Request, Headers, URL, TextDecoder, TextEncoder, AbortController, setTimeout, clearTimeout, console, __testEnv: {}, ...globals });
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


test("a Windows download check cannot wait forever and a new check can succeed", async () => {
  const { withReleaseCheckDeadline } = load("apps/web/src/lib/customerReleaseDeadline.ts");
  const controller = new AbortController();
  let lateReply;
  let oldSignal;
  const stalled = withReleaseCheckDeadline(controller.signal, (requestSignal) => {
    oldSignal = requestSignal;
    return new Promise((resolve) => { lateReply = resolve; });
  }, 15);
  await assert.rejects(stalled, /timed out/);
  assert.equal(oldSignal.aborted, true);
  assert.equal(controller.signal.aborted, false);
  lateReply("old result");
  assert.equal(await withReleaseCheckDeadline(controller.signal, async () => "new result"), "new result");
});

test("leaving the Windows download screen cancels an in-flight check", async () => {
  const { withReleaseCheckDeadline } = load("apps/web/src/lib/customerReleaseDeadline.ts");
  const controller = new AbortController();
  let requestSignal;
  const check = withReleaseCheckDeadline(controller.signal, (signal) => {
    requestSignal = signal;
    return new Promise(() => {});
  }, 1000);
  controller.abort();
  await assert.rejects(check, { name: "AbortError" });
  assert.equal(requestSignal.aborted, true);
  let started = false;
  await assert.rejects(withReleaseCheckDeadline(controller.signal, async () => {
    started = true;
  }), { name: "AbortError" });
  assert.equal(started, false);
});

test("a timed-out session lookup never sends a late download request", async () => {
  const controller = new AbortController();
  const deadline = load("apps/web/src/lib/customerReleaseDeadline.ts").withReleaseCheckDeadline;
  let resumeSession;
  let stalled = true;
  let requests = 0;
  const session = { data: { session: { access_token: "synthetic-test-token" } }, error: null };
  const { fetchCustomerRelease } = load("apps/web/src/lib/customerRelease.ts", (dep) => {
    if (dep === "./customerReleaseDeadline") {
      return { withReleaseCheckDeadline: (signal, check) => deadline(signal, check, 20) };
    }
    if (dep === "./customerReleaseManifest") return load("apps/web/src/lib/customerReleaseManifest.ts");
    if (dep === "./supabase") return { supabase: { auth: { getSession() {
      return stalled ? new Promise((resolve) => { resumeSession = resolve; }) : Promise.resolve(session);
    } } } };
    throw new Error(dep);
  }, {
    __testEnv: { VITE_SUPABASE_URL: "https://example.invalid" },
    async fetch(url, options) {
      assert.equal(url, "https://example.invalid/functions/v1/latest-release");
      assert.equal(options.signal.aborted, false);
      requests += 1;
      return Response.json({ release: sample });
    },
  });
  await assert.rejects(fetchCustomerRelease(controller.signal), /timed out/);
  assert.equal(requests, 0);
  stalled = false;
  resumeSession(session);
  assert.equal((await fetchCustomerRelease(controller.signal)).version, "1.3.0");
  assert.equal(requests, 1);
});

test("a stalled admin release adoption check times out and can be retried", async () => {
  const deadlinePath = "apps/web/src/lib/customerReleaseDeadline.ts";
  const deadline = load(deadlinePath).withReleaseCheckDeadline;
  const session = { data: { session: { access_token: "synthetic-test-token" } } };
  let resumeSession;
  let stallSession = true;
  let requests = 0;
  const stats = { recent_devices: 2, published_devices: 1 };
  const { fetchReleaseHealth } = load("apps/web/src/lib/admin.ts", (dep) => {
    if (dep === "./customerReleaseDeadline") {
      return { withReleaseCheckDeadline: (signal, check) => deadline(signal, check, 20) };
    }
    if (dep === "./supabase") return { supabase: { auth: { getSession() {
      return stallSession ? new Promise((resolve) => { resumeSession = resolve; }) : Promise.resolve(session);
    } } } };
    throw new Error(dep);
  }, {
    __testEnv: { VITE_SUPABASE_URL: "https://example.invalid" },
    fetch: async (url, options) => {
      requests++;
      assert.equal(url, "https://example.invalid/functions/v1/admin-release-health");
      assert.equal(options.cache, "no-store");
      assert.equal(options.signal.aborted, false);
      return Response.json(stats);
    },
  });
  const initial = fetchReleaseHealth(new AbortController().signal);
  const outcome = await Promise.race([
    initial.then(() => "loaded", (error) => error.message),
    new Promise((resolve) => setTimeout(() => resolve("still waiting"), 350)),
  ]);
  assert.match(outcome, /timed out/i);
  resumeSession(session);
  await new Promise((resolve) => setImmediate(resolve));
  assert.equal(requests, 0);
  stallSession = false;
  assert.deepEqual(await fetchReleaseHealth(new AbortController().signal), stats);
  assert.equal(requests, 1);
});
