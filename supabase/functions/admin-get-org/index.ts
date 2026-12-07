import { requireAdmin, serviceClient } from "../_shared/auth.ts";
import { errorResponse, handleCors, jsonResponse, withCors } from "../_shared/cors.ts";
import { currentMonth, fileLimitForPlan } from "../_shared/plans.ts";
import { requireUuid } from "../_shared/validate.ts";

const DEVICE_LIMIT = 50;
const HISTORY_LIMIT = 25;

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;
  try {
    if (req.method !== "GET") return errorResponse("Method not allowed", 405);
    await requireAdmin(req);
    const orgId = requireUuid(new URL(req.url).searchParams.get("org_id"), "org_id");
    const admin = serviceClient();
    const { data: org, error: orgError } = await admin.from("organizations")
      .select("id, name, plan, created_at, plan_paid_through").eq("id", orgId).maybeSingle();
    if (orgError) throw orgError;
    if (!org) return errorResponse("Firm not found", 404);

    const [profile, usage, devices, changes] = await Promise.all([
      admin.from("profiles").select("email, last_active_at").eq("org_id", orgId)
        .eq("role", "owner").order("created_at").order("id").limit(1).maybeSingle(),
      admin.from("usage_monthly").select("files_processed").eq("org_id", orgId)
        .eq("month", currentMonth()).maybeSingle(),
      admin.from("devices").select("id, app_version, last_seen_at, active", { count: "exact" })
        .eq("org_id", orgId).order("last_seen_at", { ascending: false })
        .order("id", { ascending: false }).limit(DEVICE_LIMIT),
      admin.from("admin_plan_history").select("id, previous_plan, new_plan, actor_email, created_at")
        .eq("org_id", orgId).order("created_at", { ascending: false })
        .order("id", { ascending: false }).limit(HISTORY_LIMIT + 1),
    ]);
    for (const result of [profile, usage, devices, changes]) {
      if (result.error) throw result.error;
    }

    return jsonResponse({
      org: {
        ...org,
        email: profile.data?.email ?? "",
        last_active_at: profile.data?.last_active_at ?? null,
        files_used: usage.data?.files_processed ?? 0,
        file_limit: fileLimitForPlan(org.plan),
        device_count: devices.count ?? 0,
      },
      devices: devices.data ?? [],
      plan_history: (changes.data ?? []).slice(0, HISTORY_LIMIT),
      history_truncated: (changes.data?.length ?? 0) > HISTORY_LIMIT,
    }, 200, { "Cache-Control": "no-store" });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Failed to load firm details", 500);
  }
});
