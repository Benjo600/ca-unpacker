import { describeCaller, serviceClient } from "../_shared/auth.ts";
import {
  errorResponse,
  handleCors,
  jsonResponse,
  withCors,
} from "../_shared/cors.ts";
import { deliverPending, mailEnv } from "../_shared/mailer.ts";

/**
 * Compare two secrets without letting the comparison stop at the first wrong
 * character. A plain `!==` returns sooner the earlier they differ, which is a
 * measurable hint for guessing the token a byte at a time. The lengths are folded
 * into the same accumulator, so a wrong length does not show up any earlier than
 * a wrong character.
 */
function constantTimeEquals(left: string, right: string): boolean {
  if (typeof left !== "string" || typeof right !== "string") return false;
  const length = Math.max(left.length, right.length);
  let diff = left.length ^ right.length;
  for (let index = 0; index < length; index += 1) {
    diff |= (left.charCodeAt(index) | 0) ^ (right.charCodeAt(index) | 0);
  }
  return diff === 0;
}

/**
 * support-mail: drain the support email backlog.
 *
 * Every support action already tries to send what it queued, so this exists for
 * the two cases that leaves behind: a provider that was briefly down, and a
 * queue that built up before a provider key was set. Call it on a schedule
 * (Supabase cron, every few minutes) with the SUPPORT_MAIL_SECRET bearer, or by
 * hand as an operator.
 */
Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    const secret = (Deno.env.get("SUPPORT_MAIL_SECRET") ?? "").trim();
    const bearer = /^Bearer\s+(.+)$/i.exec(req.headers.get("Authorization") ?? "")?.[1] ?? "";
    const bySecret = secret.length > 0 && constantTimeEquals(bearer.trim(), secret);

    if (!bySecret) {
      const caller = await describeCaller(req);
      if (!caller.admin) return errorResponse("Forbidden", 403);
    }

    const admin = serviceClient();
    const context = mailEnv((name) => Deno.env.get(name));
    const result = await deliverPending(
      admin,
      context,
      fetch,
      25,
      (note, err) => console.error(note, err),
    );

    return jsonResponse({
      ok: true,
      configured: result.configured,
      sent: result.sent,
      failed: result.failed,
      pending: result.remaining,
    });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
