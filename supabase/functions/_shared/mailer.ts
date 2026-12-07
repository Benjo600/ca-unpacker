/**
 * Outbound email for support tickets.
 *
 * Two rules matter here:
 *   1. A reply is never lost because email failed. Every notification is a row
 *      in support_email_outbox first, and the send is best effort.
 *   2. No provider key means nothing is silently dropped: rows stay `pending`
 *      with the reason in last_error, and drain as soon as the key is set.
 *
 * The provider is Resend (simple REST, one HTTP call, no SDK to pin). Any
 * provider that accepts a JSON POST can replace `sendWithResend`.
 */

import {
  MIN_SUMMARY_FOR_EMAIL,
  summariseForEmail,
} from "./tickets.ts";

export interface EmailMessage {
  subject: string;
  body: string;
}

export interface EmailTicketContext {
  reference: string;
  subject: string;
  orgName: string;
  authorEmail?: string;
  body: string;
  pageUrl?: string;
  appVersion?: string;
}

export interface MailEnv {
  key: string;
  from: string;
  desk: string;
  webUrl: string;
}

export function mailEnv(env: (name: string) => string | undefined): MailEnv {
  return {
    key: (env("RESEND_API_KEY") ?? "").trim(),
    from: (env("SUPPORT_EMAIL_FROM") ?? "").trim(),
    desk: (env("SUPPORT_DESK_EMAIL") ?? "").trim(),
    webUrl: (env("SUPPORT_WEB_URL") ?? "").trim().replace(/\/+$/, ""),
  };
}

export function mailConfigured(context: MailEnv): boolean {
  return context.key.length > 0 && context.from.length > 0;
}

function signature(ticket: EmailTicketContext, context: MailEnv): string {
  const lines = [`Ticket ${ticket.reference}`];
  if (context.webUrl) lines.push(`${context.webUrl}/app/support`);
  return lines.join("\n");
}

function footer(ticket: EmailTicketContext): string {
  const notes: string[] = [];
  if (ticket.pageUrl) notes.push(`Raised from: ${ticket.pageUrl}`);
  if (ticket.appVersion) notes.push(`App version: ${ticket.appVersion}`);
  return notes.join("\n");
}

/** To the desk: a new ticket arrived. */
export function renderNewTicketEmail(
  ticket: EmailTicketContext,
  context: MailEnv,
): EmailMessage {
  return {
    subject: `[${ticket.reference}] New support request: ${ticket.subject}`,
    body: [
      `A new support request arrived from ${ticket.orgName}.`,
      "",
      `From: ${ticket.authorEmail || "unknown"}`,
      `Subject: ${ticket.subject}`,
      "",
      summariseForEmail(ticket.body),
      "",
      footer(ticket),
      "",
      signature(ticket, context),
    ].filter((line) => line !== "").join("\n"),
  };
}

/** To the desk: the customer added something to an existing ticket. */
export function renderCustomerReplyEmail(
  ticket: EmailTicketContext,
  context: MailEnv,
): EmailMessage {
  return {
    subject: `[${ticket.reference}] Customer replied: ${ticket.subject}`,
    body: [
      `${ticket.orgName} added a message to ${ticket.reference}.`,
      "",
      `From: ${ticket.authorEmail || "unknown"}`,
      "",
      summariseForEmail(ticket.body),
      "",
      signature(ticket, context),
    ].filter((line) => line !== "").join("\n"),
  };
}

/** To the customer: the desk answered. */
export function renderAgentReplyEmail(
  ticket: EmailTicketContext,
  context: MailEnv,
): EmailMessage {
  return {
    subject: `[${ticket.reference}] CA Unpacker support replied`,
    body: [
      `Support has replied to "${ticket.subject}".`,
      "",
      summariseForEmail(ticket.body, MIN_SUMMARY_FOR_EMAIL * 2),
      "",
      ...(context.webUrl ? [`Read and reply: ${context.webUrl}/app/support`] : []),
      "",
      signature(ticket, context),
    ].filter((line) => line !== "").join("\n"),
  };
}

export interface OutboxRow {
  kind: "new_ticket" | "customer_reply" | "agent_reply";
  toEmail: string | null | undefined;
  ticket: EmailTicketContext;
  messageId: string | null;
  ticketId: string | null;
}

/** Queue one notification. Never throws: a failed queue must not fail a reply. */
export async function queueEmail(
  db: { from: (table: string) => any },
  context: MailEnv,
  row: OutboxRow,
  log: (message: string, error?: unknown) => void = () => {},
): Promise<boolean> {
  const to = (row.toEmail ?? "").trim();
  if (!to) return false;
  const rendered = row.kind === "new_ticket"
    ? renderNewTicketEmail(row.ticket, context)
    : row.kind === "customer_reply"
    ? renderCustomerReplyEmail(row.ticket, context)
    : renderAgentReplyEmail(row.ticket, context);
  try {
    const { error } = await db.from("support_email_outbox").insert({
      ticket_id: row.ticketId,
      message_id: row.messageId,
      kind: row.kind,
      to_email: to,
      subject: rendered.subject,
      body: rendered.body,
      status: "pending",
      last_error: mailConfigured(context) ? "" : "not_configured",
    });
    if (error) {
      log("support email was not queued", error);
      return false;
    }
    return true;
  } catch (err) {
    log("support email was not queued", err);
    return false;
  }
}

export interface DeliveryResult {
  configured: boolean;
  sent: number;
  failed: number;
  remaining: number;
}

const MAX_ATTEMPTS = 5;

async function sendWithResend(
  fetchImpl: typeof fetch,
  context: MailEnv,
  to: string,
  message: EmailMessage,
  replyTo?: string,
): Promise<{ ok: boolean; error: string }> {
  const payload: Record<string, unknown> = {
    from: context.from,
    to: [to],
    subject: message.subject,
    text: message.body,
  };
  if (replyTo) payload.reply_to = replyTo;

  const response = await fetchImpl("https://api.resend.com/emails", {
    method: "POST",
    headers: {
      Authorization: `Bearer ${context.key}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  });
  if (response.ok) return { ok: true, error: "" };
  let detail = `${response.status}`;
  try {
    const text = await response.text();
    detail = `${response.status}: ${text.slice(0, 200)}`;
  } catch {
    // keep the status code alone
  }
  return { ok: false, error: detail };
}

/**
 * Send what is due. Called after every support action and by support-mail on a
 * schedule, so a backlog drains on its own once a provider key exists.
 */
export async function deliverPending(
  db: { from: (table: string) => any },
  context: MailEnv,
  fetchImpl: typeof fetch,
  limit = 5,
  log: (message: string, error?: unknown) => void = () => {},
): Promise<DeliveryResult> {
  const result: DeliveryResult = {
    configured: mailConfigured(context),
    sent: 0,
    failed: 0,
    remaining: 0,
  };
  if (!result.configured) return result;

  let rows: Array<Record<string, any>> = [];
  try {
    const { data, error } = await db
      .from("support_email_outbox")
      .select("id, to_email, subject, body, attempts")
      .eq("status", "pending")
      .order("created_at", { ascending: true })
      .limit(limit);
    if (error) {
      log("support email backlog could not be read", error);
      return result;
    }
    rows = Array.isArray(data) ? data : [];
  } catch (err) {
    log("support email backlog could not be read", err);
    return result;
  }

  for (const row of rows) {
    try {
      const outcome = await sendWithResend(
        fetchImpl,
        context,
        String(row.to_email),
        { subject: String(row.subject), body: String(row.body) },
        context.desk || undefined,
      );
      const attempts = Number(row.attempts ?? 0) + 1;
      if (outcome.ok) {
        result.sent += 1;
        await db.from("support_email_outbox").update({
          status: "sent",
          attempts,
          last_error: "",
          sent_at: new Date().toISOString(),
        }).eq("id", row.id);
      } else {
        result.failed += 1;
        await db.from("support_email_outbox").update({
          status: attempts >= MAX_ATTEMPTS ? "failed" : "pending",
          attempts,
          last_error: outcome.error.slice(0, 500),
        }).eq("id", row.id);
      }
    } catch (err) {
      result.failed += 1;
      log("support email send threw", err);
    }
  }
  return result;
}
