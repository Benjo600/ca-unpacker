import { requireUser } from "../_shared/auth.ts";
import {
  errorResponse,
  handleCors,
  jsonResponse,
  withCors,
} from "../_shared/cors.ts";
import { recordOrgUsage } from "../_shared/usage.ts";
import {
  parseJsonBody,
  rejectExtraKeys,
  requirePositiveInt,
  requireUuid,
} from "../_shared/validate.ts";

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    if (req.method !== "POST") {
      return errorResponse("Method not allowed", 405);
    }

    const { user } = await requireUser(req);
    const body = await parseJsonBody(req);
    rejectExtraKeys(body, ["files_processed", "operation_id"]);

    if (!("files_processed" in body)) {
      return errorResponse("files_processed is required", 400);
    }

    const filesProcessed = requirePositiveInt(
      body.files_processed,
      "files_processed",
    );
    if (filesProcessed > 400) return errorResponse("Batch usage exceeds 400 documents", 400);
    const operationId = "operation_id" in body
      ? requireUuid(body.operation_id, "operation_id")
      : null;
    const { outcome, files_used, file_limit, plan } = await recordOrgUsage(user.id, filesProcessed, operationId);

    if (outcome === "not_found") return errorResponse("Organization not found", 404);
    if (outcome === "suspended") return errorResponse("Account suspended", 403);
    if (outcome === "quota_exceeded") return errorResponse("Monthly file allowance reached", 409);
    if (outcome === "operation_conflict") return errorResponse("Usage identifier conflicts with a prior request", 422);
    if (outcome !== "ok") return errorResponse("Failed to record usage", 500);
    return jsonResponse({ files_used, file_limit, plan });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
