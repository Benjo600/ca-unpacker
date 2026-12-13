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

function signature(ticket: EmailTicketContext, context: MailEnv, withLink = true): string {
  const lines = [`Ticket ${ticket.reference}`];
  if (withLink && context.webUrl) lines.push(`${context.webUrl}/app/support`);
  return lines.join("\n");
}

function footer(ticket: EmailTicketContext): string {
  const notes: string[] = [];
  if (ticket.pageUrl) notes.push(`Raised from: ${ticket.pageUrl}`);
  if (ticket.appVersion) notes.push(`App version: ${ticket.appVersion}`);
  return notes.join("\n");
}

/**
 * Join the blocks of an email body.
 *
 * Blank lines are the paragraph breaks, so they must survive: dropping every
 * empty string (the old behaviour) glued the greeting, the message and the
 * signature into one dense block. Only the runs of two or more blanks, and the
 * blanks at the edges, are removed.
 */
function compose(lines: string[]): string {
  return lines
    .join("\n")
    .replace(/[ \t]+$/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/** To the desk: a new ticket arrived. */
export function renderNewTicketEmail(
  ticket: EmailTicketContext,
  context: MailEnv,
): EmailMessage {
  const lines = [
    `A new support request arrived from ${ticket.orgName}.`,
    "",
    `From: ${ticket.authorEmail || "unknown"}`,
    `Subject: ${ticket.subject}`,
    "",
    summariseForEmail(ticket.body),
  ];
  const extra = footer(ticket);
  if (extra) lines.push("", extra);
  lines.push("", signature(ticket, context));
  return {
    subject: `[${ticket.reference}] New support request: ${ticket.subject}`,
    body: compose(lines),
  };
}

/** To the desk: the customer added something to an existing ticket. */
export function renderCustomerReplyEmail(
  ticket: EmailTicketContext,
  context: MailEnv,
): EmailMessage {
  return {
    subject: `[${ticket.reference}] Customer replied: ${ticket.subject}`,
    body: compose([
      `${ticket.orgName} added a message to ${ticket.reference}.`,
      "",
      `From: ${ticket.authorEmail || "unknown"}`,
      "",
      summariseForEmail(ticket.body),
      "",
      signature(ticket, context),
    ]),
  };
}

/** To the customer: the desk answered. */
export function renderAgentReplyEmail(
  ticket: EmailTicketContext,
  context: MailEnv,
): EmailMessage {
  const lines = [
    `Support has replied to "${ticket.subject}".`,
    "",
    summariseForEmail(ticket.body, MIN_SUMMARY_FOR_EMAIL * 2),
  ];
  if (context.webUrl) lines.push("", `Read and reply: ${context.webUrl}/app/support`);
  // The link is already above, so the signature only names the ticket.
  lines.push("", signature(ticket, context, false));
  return {
    subject: `[${ticket.reference}] CA Unpacker support replied`,
    body: compose(lines),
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
  if (!outcome.claimed) {
    // A concurrent drain took the row first, so this call cannot say it was
    // sent. The row is still in the outbox and will be retried.
    return { ...base, state: "queued", reason: "", will_retry: true };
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

/**
 * A provider that accepts the connection and then says nothing must not hold a
 * customer's reply path open. Deno and Node both expose `AbortSignal.timeout`;
 * when they do not, the send stays unbounded rather than failing outright.
 */
const SEND_TIMEOUT_MS = 15_000;

function sendSignal(): AbortSignal | undefined {
  try {
    if (typeof AbortSignal === "undefined") return undefined;
    if (typeof AbortSignal.timeout !== "function") return undefined;
    return AbortSignal.timeout(SEND_TIMEOUT_MS);
  } catch {
    return undefined;
  }
}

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

  const init: RequestInit = {
    method: "POST",
    headers: {
      Authorization: `Bearer ${context.key}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(payload),
  };
  const signal = sendSignal();
  if (signal) init.signal = signal;

  const response = await fetchImpl("https://api.resend.com/emails", init);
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

interface SendOutcome {
  ok: boolean;
  error: string;
  attempts: number;
  /** False when another sender owns the row, or the claim could not be made. */
  claimed: boolean;
}

/**
 * Take ownership of one pending row before sending it.
 *
 * Two drains overlap in real life: support-mail on its cron and the request path
 * that has just queued a notification. Both read the same `pending` rows, so
 * without a claim the customer receives the same email twice. The claim is one
 * conditional UPDATE: `attempts` flips n -> n+1 only for the sender that read n,
 * and PostgREST reports the rows it changed, so exactly one sender wins.
 */
async function claimRow(
  db: { from: (table: string) => any },
  id: unknown,
  attempts: number,
): Promise<boolean> {
  try {
    const { data, error } = await db
      .from("support_email_outbox")
      .update({ attempts: attempts + 1 })
      .eq("id", id)
      .eq("status", "pending")
      .eq("attempts", attempts)
      .select("id");
    if (error) return false;
    if (Array.isArray(data)) return data.length > 0;
    return Boolean(data);
  } catch {
    return false;
  }
}

/** The useful part of whatever was thrown, without trusting its realm. */
function errorText(error: unknown): string {
  if (error && typeof error === "object" && "message" in error) {
    const message = (error as { message?: unknown }).message;
    if (typeof message === "string" && message.trim()) return message;
  }
  if (typeof error === "string" && error.trim()) return error;
  return "send failed";
}

/** Record a failed attempt. Never throws: the caller still needs its answer. */
async function recordFailure(
  db: { from: (table: string) => any },
  id: unknown,
  attempts: number,
  error: unknown,
  log: (message: string, error?: unknown) => void,
): Promise<void> {
  const reason = String(errorText(error))
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, 500) || "send failed";
  try {
    const { error: writeError } = await db
      .from("support_email_outbox")
      .update({
        status: attempts >= MAX_ATTEMPTS ? "failed" : "pending",
        attempts,
        last_error: reason,
      })
      .eq("id", id);
    if (writeError) log("support email attempt was not recorded", writeError);
  } catch (err) {
    log("support email attempt was not recorded", err);
  }
}

/**
 * Send one stored row and record the outcome on it. Shared by the reply path
 * (which reports to the desk) and the backlog drain (which only counts).
 *
 * Every attempt is written down, including one that throws. An unrecorded
 * attempts counter leaves the row `pending` with attempts 0 for ever, and since
 * the backlog is drained oldest-first, one such row starves every later email.
 */
async function attemptSend(
  db: { from: (table: string) => any },
  context: MailEnv,
  fetchImpl: typeof fetch,
  row: { id: unknown; to_email: string; subject: string; body: string; attempts?: number },
  log: (message: string, error?: unknown) => void = () => {},
): Promise<SendOutcome> {
  const read = Number(row.attempts ?? 0);
  const current = Number.isFinite(read) && read > 0 ? Math.floor(read) : 0;
  const attempts = current + 1;
  if (attempts > MAX_ATTEMPTS) {
    // A row should never sit pending this long, but never send a sixth time:
    // retire it so it cannot block the drained window for ever.
    await recordFailure(db, row.id, current, "too many attempts", log);
    return { ok: false, error: "too many attempts", attempts: current, claimed: false };
  }
  if (!(await claimRow(db, row.id, current))) {
    return { ok: false, error: "already being sent", attempts: current, claimed: false };
  }
  try {
    const outcome = await sendWithResend(
      fetchImpl,
      context,
      String(row.to_email),
      { subject: String(row.subject), body: String(row.body) },
      context.desk || undefined,
    );
    if (outcome.ok) {
      const { error: writeError } = await db.from("support_email_outbox").update({
        status: "sent",
        attempts,
        last_error: "",
        sent_at: new Date().toISOString(),
      }).eq("id", row.id);
      if (writeError) log("support email was sent but not marked sent", writeError);
      return { ok: true, error: "", attempts, claimed: true };
    }
    await recordFailure(db, row.id, attempts, outcome.error, log);
    return { ok: false, error: outcome.error, attempts, claimed: true };
  } catch (err) {
    const reason = errorText(err);
    await recordFailure(db, row.id, attempts, reason, log);
    return { ok: false, error: reason, attempts, claimed: true };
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
    const outcome = await attemptSend(db, context, fetchImpl, row, log);
    if (outcome.ok) {
      result.sent += 1;
    } else if (outcome.claimed) {
      result.failed += 1;
    }
    // An unclaimed row belongs to another drain: it is neither sent nor failed
    // here, and it still counts in `remaining` below.
  }

  try {
    const { count, error } = await db
      .from("support_email_outbox")
      .select("id", { count: "exact", head: true })
      .eq("status", "pending");
    if (error) log("support email backlog could not be counted", error);
    else result.remaining = Number(count ?? 0);
  } catch (err) {
    log("support email backlog could not be counted", err);
  }
  return result;
}
