import { supabase } from "./supabase";
import {
  buildTicketPayload,
  describeFailure,
  plainErrorMessage,
  type DeliveryOutcome,
} from "./supportClient";

/**
 * Fired when a thread has been opened, so the shell's unread badge stops
 * claiming there is something new to read.
 */
export const SUPPORT_READ_EVENT = "caunpacker:support-read";

export function announceThreadRead(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(SUPPORT_READ_EVENT));
}

export type TicketStatus = "open" | "waiting_on_customer" | "resolved" | "closed";
export type TicketPriority = "low" | "normal" | "high" | "urgent";
export type TicketCategory =
  | "question"
  | "bug"
  | "billing"
  | "documents"
  | "account"
  | "other";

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

export interface TicketMessage {
  id: string;
  author_role: "customer" | "agent" | "system";
  author_email: string;
  body: string;
  internal: boolean;
  via: string;
  created_at: string;
}

export interface TicketEvent {
  id: number;
  actor_email: string;
  role: string;
  kind: string;
  from_value: string;
  to_value: string;
  created_at: string;
}

export interface TicketDetail {
  id: string;
  org_id: string;
  org_name: string;
  reference: string;
  subject: string;
  category: TicketCategory;
  status: TicketStatus;
  priority: TicketPriority;
  source: string;
  assigned_email: string;
  created_by: string | null;
  created_at: string;
  updated_at: string;
  last_customer_at: string | null;
  last_agent_at: string | null;
  page_url: string;
  app_version: string;
}

export interface TicketCounts {
  open: number;
  waiting_on_customer: number;
  unread: number;
  total: number;
}

export type TicketScope = "org" | "desk";

export const STATUS_LABELS: Record<TicketStatus, string> = {
  open: "Open",
  waiting_on_customer: "Waiting on you",
  resolved: "Resolved",
  closed: "Closed",
};

export const DESK_STATUS_LABELS: Record<TicketStatus, string> = {
  open: "Needs an answer",
  waiting_on_customer: "Waiting on customer",
  resolved: "Resolved",
  closed: "Closed",
};

export const CATEGORY_LABELS: Record<TicketCategory, string> = {
  question: "A question",
  bug: "Something went wrong",
  billing: "Billing or plan",
  documents: "A document did not read",
  account: "Sign-in or account",
  other: "Something else",
};

export const PRIORITY_LABELS: Record<TicketPriority, string> = {
  low: "Low",
  normal: "Normal",
  high: "High",
  urgent: "Urgent",
};

function functionsBaseUrl(): string {
  return `${import.meta.env.VITE_SUPABASE_URL}/functions/v1`;
}

async function authHeaders(): Promise<HeadersInit> {
  const {
    data: { session },
  } = await supabase.auth.getSession();
  if (!session?.access_token) {
    throw new Error("Your session has ended. Sign in again to continue.");
  }
  return {
    Authorization: `Bearer ${session.access_token}`,
    apikey: import.meta.env.VITE_SUPABASE_ANON_KEY ?? "",
    "Content-Type": "application/json",
  };
}

async function readError(res: Response): Promise<string> {
  let serverError = "";
  try {
    const body = await res.json();
    if (body && typeof body.error === "string") serverError = body.error;
  } catch {
    // the status alone is enough for a plain message
  }
  return plainErrorMessage(res.status, serverError);
}

async function call<T>(name: string, query = "", init?: RequestInit): Promise<T> {
  const base = functionsBaseUrl();
  if (!/^https?:\/\//.test(base)) {
    throw new Error("Support is not available in this build. Please use the app.");
  }
  let res: Response;
  try {
    res = await fetch(`${base}/${name}${query}`, {
      ...init,
      headers: { ...(await authHeaders()), ...(init?.headers ?? {}) },
    });
  } catch (err) {
    // A dropped connection throws a TypeError with a browser-specific log line.
    throw new Error(describeFailure(err));
  }
  if (!res.ok) throw new Error(await readError(res));
  try {
    return (await res.json()) as T;
  } catch (err) {
    throw new Error(describeFailure(err));
  }
}

export async function listTickets(params: {
  scope: TicketScope;
  status?: TicketStatus | "";
  assigned?: "me" | "none" | "";
  q?: string;
  limit?: number;
}): Promise<{ tickets: TicketListItem[]; counts: TicketCounts; scope: TicketScope }> {
  const search = new URLSearchParams();
  search.set("scope", params.scope);
  if (params.status) search.set("status", params.status);
  if (params.assigned) search.set("assigned", params.assigned);
  if (params.q) search.set("q", params.q);
  if (params.limit) search.set("limit", String(params.limit));
  return call("support-tickets", `?${search.toString()}`);
}

export async function createTicket(input: {
  subject: string;
  body: string;
  category: TicketCategory;
  consent: boolean;
  pageUrl?: string;
  appVersion?: string;
}): Promise<{ ok: boolean; reference: string; ticket: { id: string }; email_configured: boolean }> {
  return call("support-tickets", "", {
    method: "POST",
    body: JSON.stringify(buildTicketPayload(input)),
  });
}

export async function fetchThread(
  id: string,
  scope: TicketScope,
): Promise<{
  ticket: TicketDetail;
  messages: TicketMessage[];
  /** True when the server kept the newest turns and dropped older ones. */
  messages_truncated: boolean;
  events: TicketEvent[];
  scope: TicketScope;
}> {
  return call("support-ticket", `?id=${encodeURIComponent(id)}&scope=${scope}`);
}

export type TicketAction =
  | { action: "reply"; body: string }
  | { action: "note"; body: string }
  | { action: "close" }
  | { action: "reopen" }
  | { action: "status"; status: TicketStatus }
  | { action: "priority"; priority: TicketPriority }
  | { action: "assign"; assign: string };

export async function runTicketAction(
  id: string,
  scope: TicketScope,
  payload: TicketAction,
): Promise<{
  ok: boolean;
  status?: TicketStatus;
  email?: DeliveryOutcome;
  email_queued?: boolean;
}> {
  return call("support-ticket", `?scope=${scope}`, {
    method: "POST",
    body: JSON.stringify({ id, ...payload }),
  });
}

/** The signed-in operator's email, for the one-click "assign to me". */
export async function currentUserEmail(): Promise<string> {
  try {
    const { data } = await supabase.auth.getUser();
    return data.user?.email ?? "";
  } catch {
    return "";
  }
}

export function formatWhen(value: string | null | undefined): string {
  if (!value) return "-";
  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) return "-";
  return parsed.toLocaleString(undefined, {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function statusTone(status: TicketStatus): string {
  switch (status) {
    case "open":
      return "bg-accent/12 text-accent border-accent/25";
    case "waiting_on_customer":
      return "bg-amber-50 text-amber-800 border-amber-200";
    case "resolved":
      return "bg-emerald-50 text-ok border-emerald-200";
    default:
      return "border-rule bg-paper-bright text-mute";
  }
}

export function priorityTone(priority: TicketPriority): string {
  switch (priority) {
    case "urgent":
      return "bg-red-50 text-bad border-red-200";
    case "high":
      return "bg-amber-50 text-amber-800 border-amber-200";
    case "low":
      return "border-rule bg-paper-bright text-mute";
    default:
      return "border-rule bg-white text-ink";
  }
}
