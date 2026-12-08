import { requireUser, serviceClient } from "../_shared/auth.ts";
import { errorResponse, handleCors, jsonResponse, withCors } from "../_shared/cors.ts";
import { parseJsonBody, rejectExtraKeys } from "../_shared/validate.ts";
import { ticketReference } from "../_shared/tickets.ts";
import { deliverPending, mailEnv, queueEmail } from "../_shared/mailer.ts";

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

/**
 * Turn a desktop request into a ticket so the web support desk answers it in the
 * same queue as everything else. Called after the legacy row exists; the caller
 * swallows a failure here on purpose.
 */
async function openTicketForRequest(input: {
  admin: ReturnType<typeof serviceClient>;
  requestId: string;
  userId: string;
  email: string;
  topic: string;
  summary: string;
  transcript: Array<{ role: string; text: string }>;
  reference: string;
  created: string;
}): Promise<void> {
  const { admin, requestId, userId, email, topic, summary, transcript, reference, created } = input;

  const { data: profile, error: profileError } = await admin
    .from("profiles").select("org_id").eq("id", userId).single();
  if (profileError || !profile) throw profileError ?? new Error("profile not found");

  const { data: org } = await admin
    .from("organizations").select("name").eq("id", profile.org_id).single();

  const ticketId = crypto.randomUUID();
  const subject = (clean(topic, MAX_TOPIC) || summary).replace(/\s+/g, " ").trim().slice(0, 120) ||
    "Support request";

  const { error: ticketError } = await admin.from("support_tickets").insert({
    id: ticketId,
    org_id: profile.org_id,
    created_by: userId,
    reference,
    subject,
    category: "other",
    status: "open",
    priority: "normal",
    source: "desktop",
    legacy_request_id: requestId,
    last_customer_at: created,
    org_read_at: created,
    created_at: created,
    updated_at: created,
  });
  if (ticketError) throw ticketError;

  const { data: messageRow, error: messageError } = await admin
    .from("support_ticket_messages")
    .insert({
      ticket_id: ticketId,
      author_role: "customer",
      author_id: userId,
      author_email: email,
      body: summary,
      internal: false,
      via: "desktop",
      created_at: created,
    })
    .select("id")
    .single();
  if (messageError) throw messageError;

  if (transcript.length > 0) {
    const text = transcript
      .map((turn) => `${turn.role === "assistant" ? "Assistant" : "Customer"}: ${turn.text}`)
      .join("\n")
      .slice(0, 8000);
    await admin.from("support_ticket_messages").insert({
      ticket_id: ticketId,
      author_role: "system",
      body: `Assistant transcript when the request was filed:\n\n${text}`,
      internal: true,
      via: "system",
      created_at: created,
    });
  }

  await admin.from("support_ticket_events").insert({
    ticket_id: ticketId,
    actor_email: email,
    role: "customer",
    kind: "created",
    to_value: "desktop",
  });

  const context = mailEnv((name) => Deno.env.get(name));
  if (messageRow) {
    await queueEmail(admin, context, {
      kind: "new_ticket",
      toEmail: context.desk,
      ticketId,
      messageId: messageRow.id,
      ticket: {
        reference,
        subject,
        orgName: org?.name ?? "",
        authorEmail: email,
        body: summary,
      },
    }, (note, err) => console.error(note, err));
    await deliverPending(admin, context, fetch, 5, (note, err) => console.error(note, err));
  }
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

    const reference = ticketReference(data.id);

    // The desktop request is also a ticket in the web support queue, so the team
    // answers it in one place instead of two. A failure here must never fail the
    // customer's request: the row above is already saved and the reference the
    // app shows is the same either way.
    try {
      await openTicketForRequest({
        admin,
        requestId: data.id,
        userId: user.id,
        email: clean(body.email, MAX_EMAIL),
        topic: clean(body.topic, MAX_TOPIC),
        summary,
        transcript,
        reference,
        created: new Date().toISOString(),
      });
    } catch (ticketError) {
      console.error("support ticket was not opened for the desktop request", ticketError);
    }

    return jsonResponse({ ok: true, reference });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
