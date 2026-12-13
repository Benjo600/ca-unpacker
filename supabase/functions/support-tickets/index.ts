import { describeCaller, loadUserOrg, serviceClient } from "../_shared/auth.ts";
import {
  errorResponse,
  handleCors,
  jsonResponse,
  withCors,
} from "../_shared/cors.ts";
import { parseJsonBody, rejectExtraKeys } from "../_shared/validate.ts";
import {
  DAILY_TICKET_LIMIT,
  clampLimit,
  cleanBody,
  cleanSubject,
  countTickets,
  isTicketCategory,
  isTicketStatus,
  ticketListItem,
  ticketReference,
  type TicketRow,
} from "../_shared/tickets.ts";
import { deliverPending, mailEnv, queueEmail } from "../_shared/mailer.ts";

/**
 * support-tickets: the support queue.
 *
 * GET  ?scope=org|desk&status=&assigned=me|none&q=&limit=
 *      org  - the caller's firm's tickets (the default for everyone)
 *      desk - every firm's tickets; operators only, grant + MFA
 * POST {subject, body, category, consent, page_url?, app_version?}
 *      files a new ticket for the caller's firm.
 *
 * Nothing here trusts the browser to scope a query: the firm id always comes
 * from the caller's profile, never from the request.
 */

const MAX_PAGE_URL = 500;
const MAX_APP_VERSION = 40;
const ASSIGNEE_FILTERS = ["", "me", "none"];

function cleanLine(value: unknown, limit: number): string {
  if (typeof value !== "string") return "";
  return value.replace(/[\r\n]+/g, " ").replace(/\s+/g, " ").trim().slice(0, limit);
}

/**
 * Search text is not a PostgREST filter expression; keep it to plain words.
 * `_` and `%` are LIKE wildcards and are dropped, because a search that contains
 * them would otherwise quietly match more than the caller typed.
 */
function cleanQuery(value: string): string {
  return value.replace(/[^A-Za-z0-9 @.-]/g, " ").replace(/\s+/g, " ").trim().slice(0, 80);
}

/** A page address worth putting in a desk email; anything else is dropped. */
function cleanPageUrl(value: unknown, limit: number): string {
  const line = cleanLine(value, limit);
  return /^https?:\/\/\S+$/i.test(line) ? line : "";
}

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    const caller = await describeCaller(req);
    const admin = serviceClient();

    if (req.method === "GET") {
      const url = new URL(req.url);
      const scope = url.searchParams.get("scope") === "desk" ? "desk" : "org";
      if (scope === "desk" && !caller.admin) {
        return errorResponse("Forbidden", 403);
      }

      let orgId = "";
      if (scope === "org") {
        orgId = (await loadUserOrg(caller.user.id)).orgId;
      }

      const statusFilter = url.searchParams.get("status") ?? "";
      if (statusFilter && !isTicketStatus(statusFilter)) {
        return errorResponse("Unknown status", 400);
      }
      const assigned = url.searchParams.get("assigned") ?? "";
      if (!ASSIGNEE_FILTERS.includes(assigned)) {
        return errorResponse("Unknown assignee filter", 400);
      }
      if (assigned === "me" && !caller.user.email) {
        // Silently dropping the filter would hand back the whole queue and let
        // the caller believe it was filtered.
        return errorResponse("Your account has no email address to filter by", 400);
      }
      const search = cleanQuery(url.searchParams.get("q") ?? "");
      const limit = clampLimit(url.searchParams.get("limit"), 50);

      function baseQuery(columns: string, withStatus: boolean) {
        let query = admin.from("support_ticket_inbox").select(columns);
        if (scope === "org") query = query.eq("org_id", orgId);
        if (assigned === "me" && caller.user.email) {
          // Case-insensitive: an operator who assigned themselves as
          // "Ben@Firm.com" must still see their own queue.
          query = query.ilike("assigned_email", caller.user.email);
        } else if (assigned === "none") {
          query = query.eq("assigned_email", "");
        }
        if (search) {
          // Quoted values, so a dot or a space in the search text cannot be read
          // as PostgREST filter syntax.
          const pattern = `%${search}%`;
          query = query.or(
            [
              `subject.ilike."${pattern}"`,
              `reference.ilike."${pattern}"`,
              `org_name.ilike."${pattern}"`,
            ].join(","),
          );
        }
        if (withStatus && statusFilter) {
          query = query.eq("status", statusFilter);
        }
        return query;
      }

      const page = await baseQuery("*", true)
        .order("updated_at", { ascending: false })
        .limit(limit);

      if (page.error) {
        console.error(page.error);
        return errorResponse("Could not load tickets", 500);
      }

      // Counts describe the queue the caller is looking at, so they ignore the
      // status filter but keep the firm and search filters. Newest first, so the
      // 2000-row window is the recent queue rather than an arbitrary page of it.
      const counter = await baseQuery(
        "id, status, last_customer_at, last_agent_at, org_read_at, desk_read_at",
        false,
      ).order("updated_at", { ascending: false }).limit(2000);
      if (counter.error) {
        console.error(counter.error);
        return errorResponse("Could not load tickets", 500);
      }

      const rows = (page.data ?? []) as TicketRow[];
      const all = (counter.data ?? []) as TicketRow[];
      return jsonResponse({
        // The assignee is a desk note about an operator, so the firm's people
        // are not handed it.
        tickets: rows.map((row) => {
          const item = ticketListItem(row, scope);
          return scope === "org" ? { ...item, assigned_email: "" } : item;
        }),
        counts: countTickets(all, scope),
        scope,
      });
    }

    if (req.method !== "POST") {
      return errorResponse("Method not allowed", 405);
    }

    const body = await parseJsonBody(req);
    rejectExtraKeys(body, [
      "subject",
      "body",
      "category",
      "consent",
      "page_url",
      "app_version",
    ]);

    if (body.consent !== true) {
      return errorResponse("Confirm that support may read this request", 400);
    }

    let subject = "";
    let message = "";
    try {
      subject = cleanSubject(body.subject);
      message = cleanBody(body.body);
    } catch (err) {
      return errorResponse((err as Error).message, 400);
    }

    const category = isTicketCategory(body.category) ? body.category : "question";
    const { orgId } = await loadUserOrg(caller.user.id);

    const dayStart = new Date();
    dayStart.setUTCHours(0, 0, 0, 0);
    const { count, error: countError } = await admin
      .from("support_tickets")
      .select("id", { count: "exact", head: true })
      .eq("org_id", orgId)
      .gte("created_at", dayStart.toISOString());
    if (countError) {
      console.error(countError);
      return errorResponse("Could not check today's requests", 500);
    }
    if ((count ?? 0) >= DAILY_TICKET_LIMIT) {
      return errorResponse(
        "Your firm has opened several requests today. Reply on an existing one instead.",
        429,
      );
    }

    const { data: org, error: orgError } = await admin
      .from("organizations")
      .select("name")
      .eq("id", orgId)
      .single();
    if (orgError) {
      console.error(orgError);
      return errorResponse("Could not load your firm", 500);
    }

    const now = new Date().toISOString();
    const email = cleanLine(caller.user.email, 200);
    const pageUrl = cleanPageUrl(body.page_url, MAX_PAGE_URL);
    const appVersion = cleanLine(body.app_version, MAX_APP_VERSION);

    const insertTicket = (ticketId: string, ticketRef: string) =>
      admin.from("support_tickets").insert({
        id: ticketId,
        org_id: orgId,
        created_by: caller.user.id,
        reference: ticketRef,
        subject,
        category,
        status: "open",
        priority: category === "billing" ? "high" : "normal",
        source: "web",
        page_url: pageUrl,
        app_version: appVersion,
        last_customer_at: now,
        org_read_at: now,
        desk_read_at: null,
        created_at: now,
        updated_at: now,
      });

    // The reference is eight hex characters of the ticket id, and the column is
    // unique, so a busy desk can in principle land on one that is taken. One
    // retry with a fresh id costs a round trip; failing the customer a second
    // time is the honest end of the road.
    let id = crypto.randomUUID();
    let reference = ticketReference(id);
    let insertResult: { error: { code?: string; message?: string } | null } =
      await insertTicket(id, reference);
    if (insertResult.error?.code === "23505") {
      console.error("ticket reference collided; retrying", insertResult.error);
      id = crypto.randomUUID();
      reference = ticketReference(id);
      insertResult = await insertTicket(id, reference);
    }
    const insertError = insertResult.error;
    if (insertError) {
      console.error(insertError);
      return errorResponse("Could not open the request", 500);
    }

    const { data: messageRow, error: messageError } = await admin
      .from("support_ticket_messages")
      .insert({
        ticket_id: id,
        author_role: "customer",
        author_id: caller.user.id,
        author_email: email,
        body: message,
        internal: false,
        via: "web",
        created_at: now,
      })
      .select("id")
      .single();
    if (messageError) {
      console.error(messageError);
      // The ticket row exists but its first message does not: an empty thread in
      // the queue, still counted against today's limit. Take it back out.
      const { error: cleanupError } = await admin
        .from("support_tickets")
        .delete()
        .eq("id", id);
      if (cleanupError) console.error(cleanupError);
      return errorResponse("Could not save the message", 500);
    }

    await admin.from("support_ticket_events").insert({
      ticket_id: id,
      actor_email: email,
      role: "customer",
      kind: "created",
      to_value: "web",
    });

    const context = mailEnv((name) => Deno.env.get(name));
    await queueEmail(admin, context, {
      kind: "new_ticket",
      toEmail: context.desk,
      ticketId: id,
      messageId: messageRow?.id ?? null,
      ticket: {
        reference,
        subject,
        orgName: org?.name ?? "",
        authorEmail: email,
        body: message,
        pageUrl,
        appVersion,
      },
    }, (note, err) => console.error(note, err));
    await deliverPending(admin, context, fetch, 5, (note, err) => console.error(note, err));

    return jsonResponse({
      ok: true,
      reference,
      ticket: {
        id,
        reference,
        subject,
        status: "open",
        priority: category === "billing" ? "high" : "normal",
        created_at: now,
      },
      email_configured: context.key.length > 0 && context.from.length > 0,
    }, 201);
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
