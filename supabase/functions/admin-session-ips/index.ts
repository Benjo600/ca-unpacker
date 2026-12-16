import { requireAdmin, serviceClient } from "../_shared/auth.ts";
import { handleCors, jsonResponse, withCors } from "../_shared/cors.ts";
import { requireUuid } from "../_shared/validate.ts";

const noCache = { "Cache-Control": "no-store" };

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;
  try {
    if (req.method !== "GET") return jsonResponse({ error: "Method not allowed" }, 405, noCache);
    const actor = await requireAdmin(req);
    if (Deno.env.get("ADMIN_SESSION_IPS_ENABLED") !== "true") {
      return jsonResponse({ enabled: false, sessions: [] }, 200, noCache);
    }
    const orgId = requireUuid(new URL(req.url).searchParams.get("org_id"), "org_id");
    const { data, error } = await serviceClient().rpc("admin_firm_session_ips", {
      p_actor_id: actor.id,
      p_org_id: orgId,
    });
    if (error) throw error;
    return jsonResponse({ enabled: true, sessions: data ?? [] }, 200, noCache);
  } catch (err) {
    if (err instanceof Response) {
      const headers = new Headers(err.headers);
      headers.set("Cache-Control", "no-store");
      return withCors(new Response(err.body, { status: err.status, headers }));
    }
    // Do not log request headers, database result rows, or error details.
    return jsonResponse({ error: "Could not load session IPs." }, 500, noCache);
  }
});
