import { requireAdmin, serviceClient } from "../_shared/auth.ts";
import {
  errorResponse,
  handleCors,
  jsonResponse,
  withCors,
} from "../_shared/cors.ts";
import { VALID_PLANS } from "../_shared/plans.ts";
import { parseJsonBody, rejectExtraKeys, requireUuid } from "../_shared/validate.ts";

function requirePaidThrough(value: unknown): string | null {
  if (value === null) return null;
  if (typeof value === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value) && value >= "2000-01-01") {
    const parsed = new Date(value + "T00:00:00Z");
    if (Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === value) return value;
  }
  throw errorResponse("Use a valid YYYY-MM-DD date or clear the date", 400);
}

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    if (req.method !== "POST") {
      return errorResponse("Method not allowed", 405);
    }

    const actor = await requireAdmin(req);
    const body = await parseJsonBody(req);
    if ("paid_through" in body || "expected_paid_through" in body) {
      rejectExtraKeys(body, ["org_id", "paid_through", "expected_paid_through"]);
      const orgId = requireUuid(body.org_id, "org_id");
      const paidThrough = requirePaidThrough(body.paid_through);
      const expected = requirePaidThrough(body.expected_paid_through);
      const { data, error } = await serviceClient().rpc("admin_set_plan_paid_through", {
        p_org_id: orgId,
        p_paid_through: paidThrough,
        p_expected_paid_through: expected,
        p_actor_id: actor.id,
      });
      if (error) {
        if (error.code === "P0002") return errorResponse("Firm not found", 404);
        if (error.code === "40001") {
          return errorResponse("The paid-through date changed. Reload before saving.", 409);
        }
        console.error(error);
        return errorResponse("Failed to save the paid-through date", 500);
      }
      return jsonResponse({ ok: true, plan_paid_through: data });
    }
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
