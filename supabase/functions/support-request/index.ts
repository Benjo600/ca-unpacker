import { requireUser, serviceClient } from "../_shared/auth.ts";
import { errorResponse, handleCors, jsonResponse, withCors } from "../_shared/cors.ts";
import { parseJsonBody, rejectExtraKeys } from "../_shared/validate.ts";

/**
 * support-request: record a real support ticket from the in-app chat.
 *
 * The customer must pass consent: true. Nothing is emailed from here; the
 * request is stored in support_requests, visible to the customer's own
 * organisation and to admins, and the function returns a reference only after
 * the row exists. The desktop is told to claim success only when a reference
 * comes back.
 */

const MAX_SUMMARY = 1500;
const MAX_TURNS = 10;
const MAX_TURN = 500;
const MAX_EMAIL = 200;
const MAX_TOPIC = 80;
const DAILY_LIMIT = 5;

function clean(value: unknown, limit: number): string {
  if (typeof value !== "string") return "";
  return value.replace(/\s+/g, " ").trim().slice(0, limit);
}

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    if (req.method !== "POST") {
      return errorResponse("Method not allowed", 405);
    }

    const { user } = await requireUser(req);
    const body = await parseJsonBody(req);
    rejectExtraKeys(body, ["summary", "transcript", "email", "topic", "consent"]);

    if (body.consent !== true) {
      return errorResponse("Consent is required to send a support request", 400);
    }

    const summary = clean(body.summary, MAX_SUMMARY);
    if (summary.length < 10) {
      return errorResponse("Describe the problem in at least a short sentence", 400);
    }

    const admin = serviceClient();
    const day = new Date().toISOString().slice(0, 10);
    const { count, error: countError } = await admin
      .from("support_requests")
      .select("id", { count: "exact", head: true })
      .eq("user_id", user.id)
      .eq("day", day);
    if (countError) {
      console.error(countError);
      return errorResponse("Internal server error", 500);
    }
    if ((count ?? 0) >= DAILY_LIMIT) {
      return errorResponse(
        "You have sent several requests today. Please wait before sending another.",
        429,
      );
    }

    const transcript: Array<{ role: string; text: string }> = [];
    if (Array.isArray(body.transcript)) {
      for (const item of body.transcript.slice(-MAX_TURNS)) {
        const text = clean(item?.text, MAX_TURN);
        if (!text) continue;
        transcript.push({ role: item?.role === "assistant" ? "assistant" : "user", text });
      }
    }

    const { data, error } = await admin
      .from("support_requests")
      .insert({
        user_id: user.id,
        email: clean(body.email, MAX_EMAIL),
        topic: clean(body.topic, MAX_TOPIC),
        summary,
        transcript,
        day,
        status: "open",
      })
      .select("id")
      .single();
    if (error || !data) {
      console.error(error);
      return errorResponse("Could not save the request", 500);
    }

    const reference = `SR-${String(data.id).replace(/-/g, "").slice(0, 8).toUpperCase()}`;
    return jsonResponse({ ok: true, reference });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
