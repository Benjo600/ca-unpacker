/**
 * Support ticket rules shared by the Edge Functions and the web app's tests.
 *
 * Everything here is pure: no Deno globals, no database, no clock of its own.
 * The status rules are the part worth pinning — they decide what a customer
 * sees after they reply, and whether the desk still owes an answer.
 */

export const TICKET_STATUSES = [
  "open",
  "waiting_on_customer",
  "resolved",
  "closed",
] as const;
export type TicketStatus = (typeof TICKET_STATUSES)[number];

export const TICKET_PRIORITIES = ["low", "normal", "high", "urgent"] as const;
export type TicketPriority = (typeof TICKET_PRIORITIES)[number];

export const TICKET_CATEGORIES = [
  "question",
  "bug",
  "billing",
  "documents",
  "account",
  "other",
] as const;
export type TicketCategory = (typeof TICKET_CATEGORIES)[number];

export const TICKET_SOURCES = ["web", "desktop", "email", "operator"] as const;

export const MAX_SUBJECT = 120;
export const MIN_SUBJECT = 4;
export const MAX_BODY = 8000;
export const MIN_BODY = 10;
export const MIN_SUMMARY_FOR_EMAIL = 280;
export const DAILY_TICKET_LIMIT = 10;
export const DAILY_REPLY_LIMIT = 60;
export const MAX_LIST_LIMIT = 100;

export function isTicketStatus(value: unknown): value is TicketStatus {
  return typeof value === "string" &&
    (TICKET_STATUSES as readonly string[]).includes(value);
}

export function isTicketPriority(value: unknown): value is TicketPriority {
  return typeof value === "string" &&
    (TICKET_PRIORITIES as readonly string[]).includes(value);
}

export function isTicketCategory(value: unknown): value is TicketCategory {
  return typeof value === "string" &&
    (TICKET_CATEGORIES as readonly string[]).includes(value);
}

/**
 * The reference a customer is shown and quotes back: `SR-` plus the first eight
 * hex characters of the row's id.
 *
 * It is derived from the id rather than typed in, so nobody can choose a number
 * that does not match the row. It is not unique by construction — 32 bits can
 * collide — the unique index on `support_tickets.reference` is what turns a
 * collision into a failed insert instead of two tickets sharing a number. The
 * desktop intake derives the same form from the `support_requests` id, so a
 * customer keeps the number the assistant already showed them.
 */
export function ticketReference(id: string): string {
  const hex = String(id ?? "").replace(/-/g, "").toLowerCase();
  if (!/^[0-9a-f]{8,32}$/.test(hex)) {
    throw new Error("ticket id must be a uuid");
  }
  return `SR-${hex.slice(0, 8).toUpperCase()}`;
}

// Control characters (other than tab and newline) break Excel/journal copies of
// a ticket and can carry terminal escapes into a support inbox.
// eslint-disable-next-line no-control-regex
const CONTROL_CHARS = /[\u0000-\u0008\u000B\u000C\u000E-\u001F\u007F]/;

export function hasControlCharacters(value: string): boolean {
  return CONTROL_CHARS.test(value);
}

function normalise(text: string): string {
  return text
    .replace(/\r\n?/g, "\n")
    .replace(/[ \t]+\n/g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim();
}

/** A message body: real text, within limits, no control characters. */
export function cleanBody(value: unknown): string {
  if (typeof value !== "string") {
    throw new Error("Write a message before sending");
  }
  if (hasControlCharacters(value)) {
    throw new Error("The message contains characters that cannot be stored");
  }
  const body = normalise(value);
  if (body.length < MIN_BODY) {
    throw new Error(`Write at least ${MIN_BODY} characters so the request is clear`);
  }
  if (body.length > MAX_BODY) {
    throw new Error(`Keep the message under ${MAX_BODY} characters`);
  }
  return body;
}

/** A subject line: one line of text, within limits. */
export function cleanSubject(value: unknown): string {
  if (typeof value !== "string") {
    throw new Error("Give the request a short subject");
  }
  if (hasControlCharacters(value.replace(/[\r\n]+/g, " "))) {
    throw new Error("The subject contains characters that cannot be stored");
  }
  const subject = normalise(value.replace(/[\r\n]+/g, " "));
  if (subject.length < MIN_SUBJECT) {
    throw new Error("Give the request a short subject");
  }
  if (subject.length > MAX_SUBJECT) {
    throw new Error(`Keep the subject under ${MAX_SUBJECT} characters`);
  }
  return subject;
}

/**
 * A reply from the firm re-opens the thread: an answer that needs a follow-up
 * question is still an open question, whatever the desk had marked it as.
 */
export function statusAfterCustomerReply(_current: TicketStatus): TicketStatus {
  return "open";
}

/**
 * A public reply from the desk means the desk has handed the ball back, so the
 * ticket waits on the customer. Closing and resolving stay explicit actions.
 */
export function statusAfterAgentReply(_current: TicketStatus): TicketStatus {
  return "waiting_on_customer";
}

export function canAssign(priority: TicketPriority): boolean {
  return priority !== "low";
}

function time(value: string | null | undefined): number {
  if (!value) return 0;
  const parsed = Date.parse(value);
  return Number.isFinite(parsed) ? parsed : 0;
}

/**
 * Whether a side has something new to read. Each side keeps one cursor because
 * the ticket belongs to the whole firm, not to the person who opened it.
 */
export function isUnread(
  side: "org" | "desk",
  ticket: {
    last_customer_at?: string | null;
    last_agent_at?: string | null;
    org_read_at?: string | null;
    desk_read_at?: string | null;
  },
): boolean {
  if (side === "org") {
    return time(ticket.last_agent_at) > time(ticket.org_read_at);
  }
  return time(ticket.last_customer_at) > time(ticket.desk_read_at);
}

export interface TicketRow {
  id: string;
  org_id: string;
  reference: string;
  subject: string;
  category: TicketCategory;
  status: TicketStatus;
  priority: TicketPriority;
  source: string;
  assigned_email?: string | null;
  created_at: string;
  updated_at: string;
  last_customer_at?: string | null;
  last_agent_at?: string | null;
  org_read_at?: string | null;
  desk_read_at?: string | null;
  organizations?: { name?: string | null } | null;
  org_name?: string | null;
  last_body?: string | null;
  last_message_at?: string | null;
  last_author_role?: string | null;
  support_ticket_messages?: Array<{ body?: string | null; created_at?: string }>;
}

export interface TicketListItem {
  id: string;
  reference: string;
  subject: string;
  category: TicketCategory;
  status: TicketStatus;
  priority: TicketPriority;
  source: string;
  assigned_email: string;
  org_name: string;
  created_at: string;
  updated_at: string;
  last_message_at: string | null;
  last_message: string;
  unread: boolean;
}

function preview(body: string | null | undefined): string {
  return normalise(String(body ?? "")).replace(/\n+/g, " ").slice(0, 160);
}

export function ticketListItem(row: TicketRow, side: "org" | "desk"): TicketListItem {
  // The inbox view already carries the newest public message; a threaded read
  // hands over the message list instead. Either shape produces the same row.
  let lastBody = row.last_body ?? "";
  let lastAt = row.last_message_at ?? null;
  if (!lastAt && Array.isArray(row.support_ticket_messages)) {
    const messages = [...row.support_ticket_messages];
    messages.sort((a, b) => time(a.created_at) - time(b.created_at));
    const latest = messages.length > 0 ? messages[messages.length - 1] : null;
    lastBody = latest?.body ?? "";
    lastAt = latest?.created_at ?? null;
  }
  return {
    id: row.id,
    reference: row.reference,
    subject: row.subject,
    category: row.category,
    status: row.status,
    priority: row.priority,
    source: row.source,
    assigned_email: row.assigned_email ?? "",
    org_name: row.org_name ?? row.organizations?.name ?? "",
    created_at: row.created_at,
    updated_at: row.updated_at,
    last_message_at: lastAt ?? row.updated_at,
    last_message: preview(lastBody),
    unread: isUnread(side, row),
  };
}

export interface TicketCounts {
  open: number;
  waiting_on_customer: number;
  unread: number;
  total: number;
}

export function countTickets(rows: TicketRow[], side: "org" | "desk"): TicketCounts {
  const counts: TicketCounts = { open: 0, waiting_on_customer: 0, unread: 0, total: 0 };
  for (const row of rows) {
    counts.total += 1;
    if (row.status === "open") counts.open += 1;
    if (row.status === "waiting_on_customer") counts.waiting_on_customer += 1;
    if (isUnread(side, row)) counts.unread += 1;
  }
  return counts;
}

/** Newest first, then by reference so two tickets in the same second are stable. */
export function sortTickets<T extends { updated_at: string; reference?: string }>(
  rows: T[],
): T[] {
  return [...rows].sort((a, b) => {
    const delta = time(b.updated_at) - time(a.updated_at);
    if (delta !== 0) return delta;
    return String(b.reference ?? "").localeCompare(String(a.reference ?? ""));
  });
}

export function clampLimit(value: unknown, fallback = 50): number {
  const parsed = typeof value === "number" ? value : Number.parseInt(String(value ?? ""), 10);
  if (!Number.isFinite(parsed) || parsed <= 0) return fallback;
  return Math.min(Math.floor(parsed), MAX_LIST_LIMIT);
}

export function summariseForEmail(body: string, limit = MIN_SUMMARY_FOR_EMAIL): string {
  const text = normalise(body);
  if (text.length <= limit) return text;
  return `${text.slice(0, limit - 1).trimEnd()}…`;
}
