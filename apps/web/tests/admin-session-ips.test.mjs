import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";
import vm from "node:vm";
import ts from "typescript-legacy";

const root = new URL("../../../", import.meta.url);
const actor = "aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa";
const firm = "bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb";

function load(path, deps = {}, globals = {}) {
  const module = { exports: {} };
  const { outputText } = ts.transpileModule(fs.readFileSync(new URL(path, root), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  });
  vm.runInNewContext(outputText, {
    module, exports: module.exports, require(name) {
      assert.ok(Object.hasOwn(deps, name), name);
      return deps[name];
    }, Request, Response, Headers, URL, ...globals,
  });
  return module.exports;
}

const cors = load("supabase/functions/_shared/cors.ts");
const validate = load("supabase/functions/_shared/validate.ts", { "./cors.ts": cors });
function fixture({ signedIn = true, confirmed = true, grant = true, aal = "aal2", enabled = true, rpcError = false } = {}) {
  let handler, calls = 0;
  const env = { SUPABASE_SERVICE_ROLE_KEY: "fixture-service", ADMIN_SESSION_IPS_ENABLED: String(enabled) };
  const auth = load("supabase/functions/_shared/auth.ts", {
    "./cors.ts": cors,
    "https://esm.sh/@supabase/supabase-js@2": { createClient: (_, key) => key === "fixture-service"
      ? {
          from: (table) => {
            assert.equal(table, "admin_account_grants");
            return { select: () => ({ eq: () => ({ maybeSingle: async () => ({ data: grant ? { user_id: actor } : null }) }) }) };
          },
          rpc: async (name, args) => {
            calls++;
            assert.equal(name, "admin_firm_session_ips");
            assert.equal(args.p_actor_id, actor);
            assert.equal(args.p_org_id, firm);
            return rpcError ? { error: Error("private database detail") } : {
              data: [{ account_email: "qa@example.invalid", session_started_at: "2026-12-14T12:00:00Z", ip_address: "192.0.2.30" }],
            };
          },
        }
      : {
          auth: {
            getUser: async () => ({ data: { user: signedIn ? { id: actor, email: "admin@example.invalid", email_confirmed_at: confirmed ? "2026-01-01" : null } : null } }),
            getClaims: async () => ({ data: { claims: { aal, sub: actor, role: "authenticated" } } }),
          },
        } },
  }, { Deno: { env: { get: (key) => env[key] } } });
  load("supabase/functions/admin-session-ips/index.ts", {
    "../_shared/auth.ts": auth, "../_shared/cors.ts": cors, "../_shared/validate.ts": validate,
  }, { Deno: { serve: (fn) => { handler = fn; }, env: { get: (key) => env[key] } } });
  return { get: (id = firm, method = "GET") => handler(new Request(`https://fixture.invalid?org_id=${id}`,
    { method, headers: { Authorization: "Bearer fixture" } })), calls: () => calls };
}

for (const [label, setup, status] of [
  ["signed out", { signedIn: false }, 401],
  ["unconfirmed admin email", { confirmed: false }, 403],
  ["customer with MFA", { grant: false }, 403],
  ["operator without MFA", { aal: "aal1" }, 403],
]) {
  test(`session IPs deny ${label} without querying sessions`, async () => {
    const f = fixture(setup);
    const response = await f.get();
    assert.equal(response.status, status);
    assert.equal(response.headers.get("cache-control"), "no-store");
    assert.equal(f.calls(), 0);
  });
}
test("the view is default-off before any session query", async () => {
  const f = fixture({ enabled: false });
  assert.deepEqual(await (await f.get()).json(), { enabled: false, sessions: [] });
  assert.equal(f.calls(), 0);
});
test("a verified admin views one firm without caching", async () => {
  const f = fixture();
  const response = await f.get();
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.equal((await response.json()).sessions[0].ip_address, "192.0.2.30");
  assert.equal(f.calls(), 1);
});
test("invalid firm, unsupported method and database failure do not disclose data", async () => {
  const f = fixture({ rpcError: true });
  assert.equal((await f.get("bad")).status, 400);
  assert.equal((await f.get(firm, "POST")).status, 405);
  assert.equal(f.calls(), 0);
  const failure = await f.get();
  assert.equal(failure.status, 500);
  assert.deepEqual(await failure.json(), { error: "Could not load session IPs." });
});
