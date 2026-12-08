/**
 * Pure support-desk helpers, kept away from React and Supabase so they can be
 * tested with plain Node (apps/web/tests/support-tickets.test.mjs).
 *
 * Two rules live here:
 *   1. What the browser says about a notification must match what the server
 *      actually did. A reply that was never emailed must never look emailed.
 *   2. A customer never reads server jargon. "Forbidden" and
 *      "Request failed (404)" become something they can act on.
 */

import type { TicketCategory } from "./support";

export type DeliveryState =
  | "sent"
  | "queued"
  | "not_configured"
  | "no_address"
  | "failed"
  | "none";

export interface DeliveryOutcome {
  state: DeliveryState;
  reason?: string;
  recipient?: string;
  will_retry?: boolean;
}

export interface DeliveryNotice {
  tone: "success" | "warning" | "error";
  title: string;
  detail: string;
  /** True when the customer was not notified and someone should follow up. */
  followUp: boolean;
  /** A real address to write to by hand, when one exists. */
  recipient: string;
}

const PORTAL_NOTE = "The reply is still on the customer's portal.";

/**
 * Turn the server's real delivery outcome into words an operator can trust.
 * `failed` and `undefined` never read as success.
 */
export function deliveryNotice(outcome: DeliveryOutcome | null | undefined): DeliveryNotice {
  const state = outcome?.state ?? "none";
  const recipient = (outcome?.recipient ?? "").trim();

  switch (state) {
    case "sent":
      return {
        tone: "success",
        title: "Reply sent.",
        detail: `The customer was emailed and the reply is on their portal.`,
        followUp: false,
        recipient,
      };
    case "queued":
      return {
        tone: "warning",
        title: "Reply saved. The email is queued.",
        detail: "It will be sent on the next mail run. The reply is on the customer's portal.",
        followUp: false,
        recipient,
      };
    case "not_configured":
      return {
        tone: "warning",
        title: "Reply saved, but the customer was not emailed.",
        detail: `Email is not set up on the server, so nothing was sent. ${PORTAL_NOTE} Follow up another way.`,
        followUp: true,
        recipient,
      };
    case "no_address":
      return {
        tone: "warning",
        title: "Reply saved, but the customer was not emailed.",
        detail: `This customer has no email address on file. ${PORTAL_NOTE} Follow up another way.`,
        followUp: true,
        recipient,
      };
    case "failed": {
      const reason = (outcome?.reason ?? "").trim();
      return {
        tone: "error",
        title: "Reply saved, but the email failed.",
        detail: `The mail provider refused the send${reason ? ` (${reason})` : ""}. ${PORTAL_NOTE} Follow up another way.`,
        followUp: true,
        recipient,
      };
    }
    case "none":
    default:
      return {
        tone: "warning",
        title: "Reply saved, but no email was sent.",
        detail: `${PORTAL_NOTE} Follow up another way if the customer needs to know.`,
        followUp: true,
        recipient,
      };
  }
}

/** The payload the browser posts when filing a request. Consent is the tick. */
export function buildTicketPayload(input: {
  subject: string;
  body: string;
  category: TicketCategory;
  consent: boolean;
  pageUrl?: string;
  appVersion?: string;
}): Record<string, unknown> {
  const fallbackUrl = typeof window !== "undefined"
    ? `${window.location.origin}/app/support`
    : "";
  return {
    subject: input.subject,
    body: input.body,
    category: input.category,
    // Never send a consent the customer did not give.
    consent: input.consent === true,
    page_url: input.pageUrl ?? fallbackUrl,
    app_version: input.appVersion ?? "",
  };
}

/** Server text that is really a log line, not an answer for a customer. */
const TECHNICAL = /\b(forbidden|unauthori[sz]ed|internal server|exception|stack|trace|undefined|null|bad gateway|request failed|error:)\b/i;

function usableServerMessage(value: string): string {
  const text = value.replace(/\s+/g, " ").trim().slice(0, 240);
  if (!text) return "";
  if (TECHNICAL.test(text)) return "";
  return text;
}

/**
 * A plain sentence for the customer. Status codes get action; a validation
 * message from the server is kept when it is actually written for a person.
 */
export function plainErrorMessage(status: number, serverError?: string): string {
  const fromServer = usableServerMessage(serverError ?? "");

  if (status === 400 || status === 422) {
    return fromServer || "Please check the form and try again.";
  }
  if (status === 401) {
    return "Your session has ended. Sign in again to continue.";
  }
  if (status === 403) {
    return "You do not have access to this. Ask an administrator in your firm to check your role.";
  }
  if (status === 404) {
    return "That request could not be found. It may belong to another firm, or it may have been removed.";
  }
  if (status === 409) {
    return "That request changed while you were working. Refresh the page and try again.";
  }
  if (status === 429) {
    return fromServer || "That is a lot of messages in one day. Please try again tomorrow.";
  }
  if (status >= 500) {
    return "Something went wrong on our side. Please try again in a moment.";
  }
  return "Something went wrong. Please try again.";
}
