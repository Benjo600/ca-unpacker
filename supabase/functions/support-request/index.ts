import { requireUser, serviceClient } from "../_shared/auth.ts";
import { errorResponse, handleCors, jsonResponse, withCors } from "../_shared/cors.ts";
import { parseJsonBody, rejectExtraKeys } from "../_shared/validate.ts";
import { ticketReference } from "../_shared/tickets.ts";
import { deliverPending, mailEnv, queueEmail } from "../_shared/mailer.ts";

/**
 * support-request: record a real support ticket from the in-app chat.
 *
 * The customer must pass consent: true. The request is stored in
 * support_requests, visible to the customer's own organisation and to admins,
 * and the function returns a reference only after the row exists. The desktop is
 * told to claim success only when a reference comes back.
 *
 * The request also opens a ticket in the web support desk. That step is
 * idempotent and reversible on purpose: the desktop has no retry queue, so a
 * resend after a lost response must reuse the request it already created rather
 * than file a second one, and a ticket that cannot be finished must not be left
 * half-built for the desk to answer.
 */

const MAX_SUMMARY = 1500;
const MAX_TURNS = 10;
const MAX_TURN = 500;
const MAX_EMAIL = 200;
const MAX_TOPIC = 80;
const DAILY_LIMIT = 5;
// The desk's own rules (see `_shared/tickets.ts` and the migration): a subject
// is 4-120 characters there, 1-120 in the database, and a message body is
// 1-8000 in the database. `buildSubject` below satisfies both.
const MIN_SUBJECT = 4;
const MAX_SUBJECT = 120;
const MAX_MESSAGE_BODY = 8000;
const TRANSCRIPT_NOTE_PREFIX = "Assistant transcript when the request was filed:\n\n";
// A resend of the same words within this window is the same request: the customer
// pressed Send twice, or the first response was lost on a bad connection.
const REPEAT_WINDOW_MS = 10 * 60 * 1000;
/** support_requests.status for a row whose desk ticket could not be opened. */
const STATUS_TICKET_MISSING = "ticket_missing";

// Control characters other than tab/newline break a copied ticket and can carry
// terminal escapes into a support inbox. Same rule as `_shared/tickets.ts`.
const CONTROL_CHARS = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/;

function clean(value: unknown, limit: number): string {
  if (typeof value !== "string") return "";
  return value
    .replace(CONTROL_CHARS, " ")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, limit);
}

/**
 * The calendar day the customer is living in. CA Unpacker is sold to Indian
 * firms, and a limit that flips at 05:30 IST is a limit that either hands out ten
 * requests in one Indian day (05:30 boundary) or takes the quota away at 00:30.
 * The day is therefore the Indian business day, not UTC.
 */
function indianDay(now: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const part = (type: string) => parts.find((item) => item.type === type)?.value ?? "";
  return `${part("year")}-${part("month")}-${part("day")}`;
}

/** A stable signature for a conversation, used to recognise a resend. */
function transcriptKey(turns: unknown): string {
  if (!Array.isArray(turns)) return "";
  return turns
    .map((turn) => {
      const role = typeof turn?.role === "string" ? turn.role : "";
      const text = typeof turn?.text === "string" ? turn.text : "";
      return `${role}\u0001${text}`;
    })
    .join("\u0002");
}

/**
 * A subject the desk will accept: the topic when it is usable, else the first
 * sentence of the summary, else a plain fallback. Never shorter than the desk's
 * four characters and never longer than its 120.
 */
function buildSubject(topic: string, summary: string): string {
  const firstSentence = summary.split(/[.!?]/)[0] ?? "";
  const candidates = [topic, firstSentence, summary];
  for (const candidate of candidates) {
    const value = clean(candidate, MAX_SUBJECT);
    if (value.length >= MIN_SUBJECT) return value;
  }
  return "Support request";
}

/**
 * Open the desk ticket for a desktop request — or confirm the one already there.
 *
 * Safe to call twice for the same request: an existing ticket for
 * `legacy_request_id` is left alone. If the customer message cannot be stored,
 * the ticket row is removed again (its messages cascade) so the desk never sees
 * an empty thread. Throws when the ticket could not be opened at all, and the
 * caller records that on the request row.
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

  // `maybeSingle()` errors when a request already has more than one ticket (the
  // duplicates this function used to create on a retry), so the check asks for
  // one row and treats "any row" as done.
  const { data: already, error: alreadyError } = await admin
    .from("support_tickets")
    .select("id")
    .eq("legacy_request_id", requestId)
    .limit(1);
  if (alreadyError) throw alreadyError;
  if ((already ?? []).length > 0) return;

  const { data: profile, error: profileError } = await admin
    .from("profiles").select("org_id").eq("id", userId).single();
  if (profileError || !profile) throw profileError ?? new Error("profile not found");

  const { data: org } = await admin
    .from("organizations").select("name").eq("id", profile.org_id).single();

  const ticketId = crypto.randomUUID();
  const subject = buildSubject(topic, summary);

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
  if (messageError) {
    // A ticket with no thread is a dead row in the queue. Take it back out; the
    // request row stays, and the next send of the same request tries again.
    const { error: cleanupError } = await admin
      .from("support_tickets")
      .delete()
      .eq("id", ticketId);
    if (cleanupError) {
      console.error("could not remove the half-created support ticket", cleanupError);
    }
    throw messageError;
  }

  if (transcript.length > 0) {
    const text = transcript
      .map((turn) => `${turn.role === "assistant" ? "Assistant" : "Customer"}: ${turn.text}`)
      .join("\n");
    // The body check in the database is 1..8000 characters and it includes the
    // label, so the transcript is clipped to fit beside it. Until this was done,
    // a long conversation made this insert fail in silence and the desk lost the
    // transcript it was promised.
    const room = Math.max(0, MAX_MESSAGE_BODY - TRANSCRIPT_NOTE_PREFIX.length);
    const body = TRANSCRIPT_NOTE_PREFIX + text.slice(0, room);
    const { error: noteError } = await admin.from("support_ticket_messages").insert({
      ticket_id: ticketId,
      author_role: "system",
      body: body.slice(0, MAX_MESSAGE_BODY),
      internal: true,
      via: "system",
      created_at: created,
    });
    if (noteError) {
      // The customer's own words are already on the thread; the transcript is
      // secondary. Say so in the log rather than pretending it was stored.
      console.error("support ticket transcript note was not stored", noteError);
    }
  }

  const { error: eventError } = await admin.from("support_ticket_events").insert({
    ticket_id: ticketId,
    actor_email: email,
    role: "customer",
    kind: "created",
    to_value: "desktop",
  });
  if (eventError) {
    console.error("support ticket created event was not stored", eventError);
  }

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

/** Record that this request has no desk ticket, so it can be found and fixed. */
async function markTicketMissing(
  admin: ReturnType<typeof serviceClient>,
  requestId: string,
): Promise<void> {
  const { error } = await admin
    .from("support_requests")
    .update({ status: STATUS_TICKET_MISSING })
    .eq("id", requestId);
  if (error) console.error("could not mark the request as missing its ticket", error);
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

    const transcript: Array<{ role: string; text: string }> = [];
    if (Array.isArray(body.transcript)) {
      for (const item of body.transcript.slice(-MAX_TURNS)) {
        const text = clean(item?.text, MAX_TURN);
        if (!text) continue;
        transcript.push({ role: item?.role === "assistant" ? "assistant" : "user", text });
      }
    }

    const admin = serviceClient();
    const email = clean(body.email, MAX_EMAIL);
    const topic = clean(body.topic, MAX_TOPIC);

    // The desktop has no outbox: when a send times out the customer presses Send
    // again, and that must not file a second request and a second ticket. The
    // same words plus the same conversation, minutes apart, are the same request.
    // This is checked before the daily limit so a retry is never refused as a new
    // request.
    let requestId = "";
    let repeated = false;
    const signature = transcriptKey(transcript);
    const since = new Date(Date.now() - REPEAT_WINDOW_MS).toISOString();
    const { data: recent, error: recentError } = await admin
      .from("support_requests")
      .select("id, summary, transcript")
      .eq("user_id", user.id)
      .eq("summary", summary)
      .gte("created_at", since)
      .order("created_at", { ascending: false })
      .limit(5);
    if (recentError) {
      // A failed duplicate check must not cost the customer their request.
      console.error("could not check for a repeated support request", recentError);
    } else {
      const rows = (recent ?? []) as Array<{ id?: string; transcript?: unknown }>;
      const match = rows.find((row) => transcriptKey(row?.transcript) === signature);
      if (match?.id) {
        requestId = String(match.id);
        repeated = true;
      }
    }

    if (!requestId) {
      const day = indianDay();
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

      const { data, error } = await admin
        .from("support_requests")
        .insert({
          user_id: user.id,
          email,
          topic,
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
      requestId = String(data.id);
    }

    const reference = ticketReference(requestId);
    const created = new Date().toISOString();

    // The desktop request is also a ticket in the web support queue, so the team
    // answers it in one place instead of two. A failure here must never fail the
    // customer's request: the row above is already saved and the reference the
    // app shows is the same either way. It is not silent, though — one retry
    // covers a blip, and the request is marked so an operator can find the ones
    // that still have no ticket. The next send of the same request tries again.
    let ticketOpened = false;
    for (let attempt = 1; attempt <= 2 && !ticketOpened; attempt += 1) {
      try {
        await openTicketForRequest({
          admin,
          requestId,
          userId: user.id,
          email,
          topic,
          summary,
          transcript,
          reference,
          created,
        });
        ticketOpened = true;
      } catch (ticketError) {
        console.error(
          `support ticket was not opened for the desktop request (attempt ${attempt})`,
          requestId,
          ticketError,
        );
      }
    }
    if (!ticketOpened) {
      await markTicketMissing(admin, requestId);
    }

    return jsonResponse({ ok: true, reference, ticket: ticketOpened, repeated });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
