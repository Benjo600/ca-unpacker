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

/**
 * What actually happened to one notification. The desk shows this verbatim, so
 * every state here is a claim we can stand behind:
 *
 *   sent            the provider accepted it
 *   queued          stored and waiting for the next send attempt
 *   not_configured  stored, but no provider key, so nothing was sent
 *   no_address      no recipient address, so nothing was stored or sent
 *   failed          stored, the provider refused it (or it could not be stored)
 */
export type NotificationState =
  | "sent"
  | "queued"
  | "not_configured"
  | "no_address"
  | "failed";

export interface NotificationResult {
  state: NotificationState;
  /** Short technical reason, empty unless the state is `failed`. */
  reason: string;
  recipient: string;
  /** The outbox row this notification became, when one was written. */
  outbox_id: number | string | null;
  /** True when a stored row will be retried by support-mail. */
  will_retry: boolean;
}

interface QueueAttempt {
  queued: boolean;
  id: number | string | null;
}

function renderForKind(row: OutboxRow, context: MailEnv): EmailMessage {
  if (row.kind === "new_ticket") return renderNewTicketEmail(row.ticket, context);
  if (row.kind === "customer_reply") return renderCustomerReplyEmail(row.ticket, context);
  return renderAgentReplyEmail(row.ticket, context);
}

/** Store one notification. Never throws: a failed queue must not fail a reply. */
async function insertOutbox(
  db: { from: (table: string) => any },
  context: MailEnv,
  row: OutboxRow,
  log: (message: string, error?: unknown) => void,
): Promise<QueueAttempt> {
  const to = (row.toEmail ?? "").trim();
  if (!to) return { queued: false, id: null };
  const rendered = renderForKind(row, context);
  try {
    const { data, error } = await db.from("support_email_outbox").insert({
      ticket_id: row.ticketId,
      message_id: row.messageId,
      kind: row.kind,
      to_email: to,
      subject: rendered.subject,
      body: rendered.body,
      status: "pending",
      last_error: mailConfigured(context) ? "" : "not_configured",
    }).select("id").single();
    if (error) {
      log("support email was not queued", error);
      return { queued: false, id: null };
    }
    return { queued: true, id: data?.id ?? null };
  } catch (err) {
    log("support email was not queued", err);
    return { queued: false, id: null };
  }
}

/** Queue one notification. Never throws: a failed queue must not fail a reply. */
export async function queueEmail(
  db: { from: (table: string) => any },
  context: MailEnv,
  row: OutboxRow,
  log: (message: string, error?: unknown) => void = () => {},
): Promise<boolean> {
  return (await insertOutbox(db, context, row, log)).queued;
}

/**
 * Queue one notification and report what really happened to it.
 *
 * This is the only path the support desk should use when it tells an operator
 * "the customer was emailed". A missing address writes no row at all, because
 * an outbox row with no recipient is a lie that drains into nothing.
 */
export async function notify(
  db: { from: (table: string) => any },
  context: MailEnv,
  row: OutboxRow,
  fetchImpl: typeof fetch | null,
  log: (message: string, error?: unknown) => void = () => {},
): Promise<NotificationResult> {
  const to = (row.toEmail ?? "").trim();
  if (!to) {
    return {
      state: "no_address",
      reason: "",
      recipient: "",
      outbox_id: null,
      will_retry: false,
    };
  }

  const stored = await insertOutbox(db, context, row, log);
  if (!stored.queued) {
    return {
      state: "failed",
      reason: "the notification could not be stored",
      recipient: to,
      outbox_id: null,
      will_retry: false,
    };
  }

  const base = {
    recipient: to,
    outbox_id: stored.id,
  };

  if (!mailConfigured(context)) {
    return {
      ...base,
      state: "not_configured",
      reason: "",
      will_retry: true,
    };
  }
  if (!fetchImpl) {
    return { ...base, state: "queued", reason: "", will_retry: true };
  }

  const rendered = renderForKind(row, context);
  const outcome = await attemptSend(db, context, fetchImpl, {
    id: stored.id,
    to_email: to,
    subject: rendered.subject,
    body: rendered.body,
    attempts: 0,
  });
  if (outcome.ok) {
    return { ...base, state: "sent", reason: "", will_retry: false };
  }
  return {
    ...base,
    state: "failed",
    reason: shortReason(outcome.error),
    // The row stays `pending` until the fifth attempt, so support-mail retries.
    will_retry: outcome.attempts < MAX_ATTEMPTS,
  };
}

/** One line, short enough to show an operator without a log viewer. */
function shortReason(error: string): string {
  const flat = String(error ?? "").replace(/\s+/g, " ").trim().slice(0, 160);
  return flat || "send failed";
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
 * Send one stored row and record the outcome on it. Shared by the reply path
 * (which reports to the desk) and the backlog drain (which only counts).
 */
async function attemptSend(
  db: { from: (table: string) => any },
  context: MailEnv,
  fetchImpl: typeof fetch,
  row: { id: unknown; to_email: string; subject: string; body: string; attempts?: number },
): Promise<{ ok: boolean; error: string; attempts: number }> {
  const attempts = Number(row.attempts ?? 0) + 1;
  try {
    const outcome = await sendWithResend(
      fetchImpl,
      context,
      String(row.to_email),
      { subject: String(row.subject), body: String(row.body) },
      context.desk || undefined,
    );
    if (outcome.ok) {
      await db.from("support_email_outbox").update({
        status: "sent",
        attempts,
        last_error: "",
        sent_at: new Date().toISOString(),
      }).eq("id", row.id);
      return { ok: true, error: "", attempts };
    }
    await db.from("support_email_outbox").update({
      status: attempts >= MAX_ATTEMPTS ? "failed" : "pending",
      attempts,
      last_error: outcome.error.slice(0, 500),
    }).eq("id", row.id);
    return { ok: false, error: outcome.error, attempts };
  } catch (err) {
    return {
      ok: false,
      error: err instanceof Error ? err.message : "send failed",
      attempts,
    };
  }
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
    const outcome = await attemptSend(db, context, fetchImpl, row);
    if (outcome.ok) {
      result.sent += 1;
    } else {
      result.failed += 1;
    }
  }
  return result;
}
