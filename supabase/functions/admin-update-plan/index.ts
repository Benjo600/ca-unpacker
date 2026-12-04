import { requireAdmin, serviceClient } from "../_shared/auth.ts";
import {
  errorResponse,
  handleCors,
  jsonResponse,
  withCors,
} from "../_shared/cors.ts";
import { VALID_PLANS } from "../_shared/plans.ts";
import { parseJsonBody, rejectExtraKeys, requireUuid } from "../_shared/validate.ts";

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    if (req.method !== "POST") {
      return errorResponse("Method not allowed", 405);
    }

    const actor = await requireAdmin(req);
    const body = await parseJsonBody(req);
    rejectExtraKeys(body, ["org_id", "plan", "expected_plan"]);
    const orgId = requireUuid(body.org_id, "org_id");
    const plan = body.plan;
    const expected = body.expected_plan;
    const isPlan = (value: unknown): value is typeof VALID_PLANS[number] =>
      typeof value === "string" && VALID_PLANS.includes(value as typeof VALID_PLANS[number]);

    if (!isPlan(plan) || (expected !== undefined && !isPlan(expected))) {
      return errorResponse("Plan must be starter, pro, or suspended", 400);
    }

    const { data, error } = await serviceClient().rpc("admin_change_org_plan", {
      p_org_id: orgId,
      p_plan: plan,
      p_actor_id: actor.id,
      p_actor_email: actor.email!,
      p_expected_plan: expected ?? null,
    });
    if (error) {
      if (error.code === "P0002") return errorResponse("Firm not found", 404);
      if (error.code === "40001") {
        return errorResponse("The plan changed. Reload the firm before saving.", 409);
      }
      console.error(error);
      return errorResponse("Failed to update plan", 500);
    }
    return jsonResponse({ ok: true, plan: data });

  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
