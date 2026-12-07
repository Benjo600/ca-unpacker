import { serviceClient } from "./auth.ts";
import { currentMonth } from "./plans.ts";
import { errorResponse } from "./cors.ts";

export async function loadMonthlyUsage(orgId: string, month = currentMonth()) {
  const { data, error } = await serviceClient()
    .from("usage_monthly")
    .select("files_processed")
    .eq("org_id", orgId)
    .eq("month", month)
    .maybeSingle();

  if (error) {
    throw errorResponse("Failed to load usage", 500);
  }

  return data?.files_processed ?? 0;
}

export async function recordOrgUsage(
  userId: string,
  filesProcessed: number,
  operationId: string | null,
  usageMonth: string | null,
) {
  const { data, error } = await serviceClient().rpc("record_org_usage", {
    actor: userId,
    delta: filesProcessed,
    operation_id: operationId,
    expected_month: usageMonth,
  }).single();
  if (error || !data) throw errorResponse("Failed to record usage", 500);
  return data as { outcome: string; files_used: number; file_limit: number | null; plan: string };
}
