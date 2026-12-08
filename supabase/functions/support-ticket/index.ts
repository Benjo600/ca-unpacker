import { describeCaller, loadUserOrg, serviceClient } from "../_shared/auth.ts";
import {
  errorResponse,
  handleCors,
  jsonResponse,
  withCors,
} from "../_shared/cors.ts";
import { parseJsonBody, rejectExtraKeys } from "../_shared/validate.ts";
import {
  DAILY_REPLY_LIMIT,
  cleanBody,
  isTicketPriority,
  isTicketStatus,
  statusAfterAgentReply,
  statusAfterCustomerReply,
  type TicketStatus,
} from "../_shared/tickets.ts";
import { notify, mailEnv, type NotificationResult } from "../_shared/mailer.ts";

/**
 * support-ticket: one thread, and every action on it.
 *
 * GET  ?id=<uuid>&scope=org|desk   the thread, marking it read for the caller
 * POST {id, action, ...}
 *      customer: reply | close | reopen
 *      operator: reply | note | status | priority | assign
 *
 * An operator is trusted only through describeCaller (grant + a live second
 * factor). Anything an operator marks internal is filtered out server side, so
 * a customer's browser never receives a note even if it asks for one.
 */

const MAX_TICKET_ID = 40;
const MAX_ASSIGN = 200;

function cleanLine(value: unknown, limit: number): string {
  if (typeof value !== "string") return "";
  return value.replace(/[\r\n]+/g, " ").replace(/\s+/g, " ").trim().slice(0, limit);
}

function looksLikeEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(value);
}

interface LoadedTicket {
  id: string;
  org_id: string;
  reference: string;
  subject: string;
  status: TicketStatus;
  category: string;
  priority: string;
  source: string;
  assigned_email: string;
  created_by: string | null;
  created_at: string;
  updated_at: string;
  last_customer_at: string | null;
  last_agent_at: string | null;
  page_url: string;
  app_version: string;
  organizations?: { name?: string | null } | null;
}

Deno.serve(async (req) => {
  const cors = handleCors(req);
  if (cors) return cors;

  try {
    const caller = await describeCaller(req);
    const admin = serviceClient();
    const context = mailEnv((name) => Deno.env.get(name));

    const url = new URL(req.url);
    const requestedScope = url.searchParams.get("scope") === "desk" ? "desk" : "org";

    async function loadTicket(id: string, scope: "org" | "desk"): Promise<LoadedTicket | null> {
      if (!/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id)) return null;
      const { data, error } = await admin
        .from("support_tickets")
        .select(
          "id, org_id, reference, subject, status, category, priority, source, " +
            "assigned_email, created_by, created_at, updated_at, last_customer_at, " +
            "last_agent_at, page_url, app_version, organizations(name)",
        )
        .eq("id", id)
        .maybeSingle();
      if (error || !data) return null;
      if (scope === "org") {
        const { orgId } = await loadUserOrg(caller.user.id);
        if (data.org_id !== orgId) return null;
      }
      return data as unknown as LoadedTicket;
    }

    if (req.method === "GET") {
      const id = (url.searchParams.get("id") ?? "").slice(0, MAX_TICKET_ID);
      if (!id) return errorResponse("Missing ticket id", 400);
      if (requestedScope === "desk" && !caller.admin) {
        return errorResponse("Forbidden", 403);
      }
      const ticket = await loadTicket(id, requestedScope);
      if (!ticket) return errorResponse("Ticket not found", 404);

      let messagesQuery = admin
        .from("support_ticket_messages")
        .select("id, author_role, author_email, body, internal, via, created_at")
        .eq("ticket_id", ticket.id)
        .order("created_at", { ascending: true })
        .limit(500);
      if (requestedScope === "org") messagesQuery = messagesQuery.eq("internal", false);
      const { data: messages, error: messagesError } = await messagesQuery;
      if (messagesError) {
        console.error(messagesError);
        return errorResponse("Could not load the conversation", 500);
      }

      let events: Array<Record<string, unknown>> = [];
      if (requestedScope === "desk") {
        const { data: eventRows } = await admin
          .from("support_ticket_events")
          .select("id, actor_email, role, kind, from_value, to_value, created_at")
          .eq("ticket_id", ticket.id)
          .order("created_at", { ascending: true })
          .limit(200);
        events = eventRows ?? [];
      }

      const now = new Date().toISOString();
      const readColumn = requestedScope === "org" ? "org_read_at" : "desk_read_at";
      await admin.from("support_tickets").update({ [readColumn]: now }).eq("id", ticket.id);

      return jsonResponse({
        ticket: {
          ...ticket,
          org_name: ticket.organizations?.name ?? "",
        },
        messages: messages ?? [],
        events,
        scope: requestedScope,
      });
    }

    if (req.method !== "POST") {
      return errorResponse("Method not allowed", 405);
    }

    const body = await parseJsonBody(req);
    rejectExtraKeys(body, ["id", "action", "body", "status", "priority", "assign"]);
    const ticketId = cleanLine(body.id, MAX_TICKET_ID);
    const action = cleanLine(body.action, 20);
    if (!ticketId) return errorResponse("Missing ticket id", 400);

    if (requestedScope === "desk" && !caller.admin) {
      return errorResponse("Forbidden", 403);
    }
    const ticket = await loadTicket(ticketId, requestedScope);
    if (!ticket) return errorResponse("Ticket not found", 404);

    const actorEmail = cleanLine(caller.user.email, 200);
    const now = new Date().toISOString();
    const isDesk = requestedScope === "desk";
    const update: Record<string, unknown> = { updated_at: now };
    let statusChanged: { from: TicketStatus; to: TicketStatus } | null = null;
    let priorityChanged: { from: string; to: string } | null = null;
    let assignedChanged: { from: string; to: string } | null = null;
    let messageRow: { id: string } | null = null;
    let outgoing: "none" | "customer_reply" | "agent_reply" = "none";
    let email: NotificationResult | null = null;

    if (action === "reply") {
      let message = "";
      try {
        message = cleanBody(body.body);
      } catch (err) {
        return errorResponse((err as Error).message, 400);
      }

      if (!isDesk) {
        const dayStart = new Date();
        dayStart.setUTCHours(0, 0, 0, 0);
        const { data: orgTickets } = await admin
          .from("support_tickets").select("id").eq("org_id", ticket.org_id).limit(500);
        const ticketIds = (orgTickets ?? []).map((row: { id: string }) => row.id);
        if (ticketIds.length > 0) {
          const { count } = await admin
            .from("support_ticket_messages")
            .select("id", { count: "exact", head: true })
            .eq("author_role", "customer")
            .gte("created_at", dayStart.toISOString())
            .in("ticket_id", ticketIds);
          if ((count ?? 0) >= DAILY_REPLY_LIMIT) {
            return errorResponse("Too many messages today. Please try again tomorrow.", 429);
          }
        }
      }

      const nextStatus = isDesk
        ? statusAfterAgentReply(ticket.status)
        : statusAfterCustomerReply(ticket.status);
      if (nextStatus !== ticket.status) {
        statusChanged = { from: ticket.status, to: nextStatus };
        update.status = nextStatus;
        if (nextStatus === "open") {
          update.resolved_at = null;
          update.closed_at = null;
        }
      }
      if (isDesk) {
        update.last_agent_at = now;
        update.desk_read_at = now;
        outgoing = "agent_reply";
      } else {
        update.last_customer_at = now;
        update.org_read_at = now;
        outgoing = "customer_reply";
      }

      const { data: inserted, error: insertError } = await admin
        .from("support_ticket_messages")
        .insert({
          ticket_id: ticket.id,
          author_role: isDesk ? "agent" : "customer",
          author_id: isDesk ? null : caller.user.id,
          author_email: actorEmail,
          body: message,
          internal: false,
          via: "web",
          created_at: now,
        })
        .select("id")
        .single();
      if (insertError) {
        console.error(insertError);
        return errorResponse("Could not save the message", 500);
      }
      messageRow = inserted;
    } else if (action === "note") {
      if (!isDesk) return errorResponse("Forbidden", 403);
      let note = "";
      try {
        note = cleanBody(body.body);
      } catch (err) {
        return errorResponse((err as Error).message, 400);
      }
      const { data: inserted, error: insertError } = await admin
        .from("support_ticket_messages")
        .insert({
          ticket_id: ticket.id,
          author_role: "agent",
          author_email: actorEmail,
          body: note,
          internal: true,
          via: "web",
          created_at: now,
        })
        .select("id")
        .single();
      if (insertError) {
        console.error(insertError);
        return errorResponse("Could not save the note", 500);
      }
      messageRow = inserted;
      update.desk_read_at = now;
      await admin.from("support_ticket_events").insert({
        ticket_id: ticket.id,
        actor_email: actorEmail,
        role: "agent",
        kind: "note",
        to_value: note.slice(0, 120),
      });
    } else if (action === "close") {
      if (ticket.status === "closed") {
        return jsonResponse({ ok: true, status: "closed" });
      }
      statusChanged = { from: ticket.status, to: "closed" };
      update.status = "closed";
      update.closed_at = now;
      update[isDesk ? "desk_read_at" : "org_read_at"] = now;
      await admin.from("support_ticket_events").insert({
        ticket_id: ticket.id,
        actor_email: actorEmail,
        role: isDesk ? "agent" : "customer",
        kind: "closed",
        from_value: ticket.status,
        to_value: "closed",
      });
    } else if (action === "reopen") {
      if (!["resolved", "closed"].includes(ticket.status)) {
        return jsonResponse({ ok: true, status: ticket.status });
      }
      statusChanged = { from: ticket.status, to: "open" };
      update.status = "open";
      update.resolved_at = null;
      update.closed_at = null;
      update[isDesk ? "desk_read_at" : "org_read_at"] = now;
      await admin.from("support_ticket_events").insert({
        ticket_id: ticket.id,
        actor_email: actorEmail,
        role: isDesk ? "agent" : "customer",
        kind: "reopened",
        from_value: ticket.status,
        to_value: "open",
      });
    } else if (action === "status") {
      if (!isDesk) return errorResponse("Forbidden", 403);
      if (!isTicketStatus(body.status)) return errorResponse("Unknown status", 400);
      if (body.status !== ticket.status) {
        statusChanged = { from: ticket.status, to: body.status };
        update.status = body.status;
        update.resolved_at = body.status === "resolved" ? now : null;
        update.closed_at = body.status === "closed" ? now : null;
        update.desk_read_at = now;
        await admin.from("support_ticket_events").insert({
          ticket_id: ticket.id,
          actor_email: actorEmail,
          role: "agent",
          kind: "status",
          from_value: ticket.status,
          to_value: body.status,
        });
      }
    } else if (action === "priority") {
      if (!isDesk) return errorResponse("Forbidden", 403);
      if (!isTicketPriority(body.priority)) return errorResponse("Unknown priority", 400);
      if (body.priority !== ticket.priority) {
        priorityChanged = { from: ticket.priority, to: body.priority };
        update.priority = body.priority;
        update.desk_read_at = now;
        await admin.from("support_ticket_events").insert({
          ticket_id: ticket.id,
          actor_email: actorEmail,
          role: "agent",
          kind: "priority",
          from_value: ticket.priority,
          to_value: body.priority,
        });
      }
    } else if (action === "assign") {
      if (!isDesk) return errorResponse("Forbidden", 403);
      const target = cleanLine(body.assign, MAX_ASSIGN);
      if (target && !looksLikeEmail(target)) {
        return errorResponse("Assign to an operator email address", 400);
      }
      if (target !== ticket.assigned_email) {
        assignedChanged = { from: ticket.assigned_email, to: target };
        update.assigned_email = target;
        update.desk_read_at = now;
        await admin.from("support_ticket_events").insert({
          ticket_id: ticket.id,
          actor_email: actorEmail,
          role: "agent",
          kind: "assignee",
          from_value: ticket.assigned_email,
          to_value: target,
        });
      }
    } else {
      return errorResponse("Unknown action", 400);
    }

    const { error: updateError } = await admin
      .from("support_tickets")
      .update(update)
      .eq("id", ticket.id);
    if (updateError) {
      console.error(updateError);
      return errorResponse("Could not update the ticket", 500);
    }

    if (outgoing !== "none" && messageRow) {
      let recipient = "";
      if (outgoing === "agent_reply") {
        if (ticket.created_by) {
          const { data: profile } = await admin
            .from("profiles").select("email").eq("id", ticket.created_by).maybeSingle();
          recipient = profile?.email ?? "";
        }
        // A ticket filed from the desktop or by a colleague may have no profile
        // row for its author; the address they wrote from is still a real one.
        if (!recipient) {
          const { data: firstCustomerMessage } = await admin
            .from("support_ticket_messages")
            .select("author_email")
            .eq("ticket_id", ticket.id)
            .eq("author_role", "customer")
            .order("created_at", { ascending: true })
            .limit(1)
            .maybeSingle();
          recipient = firstCustomerMessage?.author_email ?? "";
        }
      } else {
        recipient = context.desk;
      }

      email = await notify(admin, context, {
        kind: outgoing,
        toEmail: recipient,
        ticketId: ticket.id,
        messageId: messageRow.id,
        ticket: {
          reference: ticket.reference,
          subject: ticket.subject,
          orgName: ticket.organizations?.name ?? "",
          authorEmail: actorEmail,
          body: String(body.body ?? ""),
          pageUrl: ticket.page_url ?? "",
          appVersion: ticket.app_version ?? "",
        },
      }, fetch, (note, err) => console.error(note, err));
    }

    return jsonResponse({
      ok: true,
      status: (update.status as string) ?? ticket.status,
      status_changed: statusChanged,
      priority_changed: priorityChanged,
      assigned_changed: assignedChanged,
      message_id: messageRow?.id ?? null,
      // The one field the desk should read. `email_queued` is kept for old
      // callers, but it now means "a notification was sent or is waiting".
      email: email ?? {
        state: "none",
        reason: "",
        recipient: "",
        outbox_id: null,
        will_retry: false,
      },
      email_queued: email ? email.state === "sent" || email.state === "queued" : false,
    });
  } catch (err) {
    if (err instanceof Response) return withCors(err);
    console.error(err);
    return errorResponse("Internal server error", 500);
  }
});
