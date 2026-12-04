import { requireAdmin, serviceClient } from "../_shared/auth.ts";
import { errorResponse, handleCors, jsonResponse, withCors } from "../_shared/cors.ts";

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;
  try {
    if (req.method !== "GET") return errorResponse("Method not allowed", 405);
    await requireAdmin(req);
    const { data, error } = await serviceClient().rpc("admin_release_health");
    if (error) throw error;
    return jsonResponse(data, 200, { "Cache-Control": "no-store" });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Could not load release adoption", 500);
  }
});
