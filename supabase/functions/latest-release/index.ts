import { requireUser, serviceClient } from "../_shared/auth.ts";
import {
  errorResponse,
  handleCors,
  jsonResponse,
  withCors,
} from "../_shared/cors.ts";
import { parseJsonBody } from "../_shared/validate.ts";
import {
  isSupportedArch,
  isSupportedPlatform,
  parseVersion,
  publicRelease,
  selectLatestRelease,
  type ReleaseRecord,
} from "../_shared/releases.ts";

const NO_CACHE = { "Cache-Control": "private, no-store" };

async function readPublishedRelease(): Promise<ReleaseRecord | null> {
  const { data, error } = await serviceClient().from("app_releases")
    .select("*").eq("status", "published").maybeSingle();
  if (error) throw error;
  return (data as ReleaseRecord | null) ?? null;
}

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    if (req.method !== "POST" && req.method !== "GET") {
      return errorResponse("Method not allowed", 405);
    }
    await requireUser(req);
    if (req.method === "GET") {
      // The web download is a new publication surface. Keep it disabled
      // until the operator verifies the signed production installer pipeline.
      if (Deno.env.get("CUSTOMER_RELEASE_DOWNLOADS_ENABLED") !== "true") {
        return jsonResponse({ release: null }, 200, NO_CACHE);
      }
      const release = await readPublishedRelease();
      return jsonResponse({
        release: release?.status === "published" ? publicRelease(release) : null,
      }, 200, NO_CACHE);
    }
    const body = await parseJsonBody(req);

    const allowed = ["current_version", "platform", "arch"];
    for (const key of Object.keys(body)) {
      if (!allowed.includes(key)) {
        return errorResponse(`Unexpected field: ${key}`, 400);
      }
    }
    if (!allowed.every((key) => key in body)) {
      return errorResponse("current_version, platform and arch are required", 400);
    }

    let currentVersion: string;
    try {
      currentVersion = parseVersion(body.current_version);
    } catch (err) {
      return errorResponse(
        err instanceof Error ? err.message : "current_version is invalid",
        400,
      );
    }
    if (!isSupportedPlatform(body.platform)) {
      return jsonResponse({ update_available: false });
    }
    if (!isSupportedArch(body.arch)) {
      return errorResponse("arch must be x64 or arm64", 400);
    }

    const selected = selectLatestRelease(currentVersion, await readPublishedRelease());
    if (!selected) return jsonResponse({ update_available: false }, 200, NO_CACHE);

    return jsonResponse({
      update_available: true,
      release: publicRelease(selected),
    }, 200, NO_CACHE);
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
