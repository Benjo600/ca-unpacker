import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Copy, Mail, RefreshCw, RotateCcw, Send, StickyNote } from "lucide-react";
import { Alert, PrimaryButton, SelectInput, TextInput } from "../../components/ui";
import {
  DESK_STATUS_LABELS,
  PRIORITY_LABELS,
  fetchThread,
  formatWhen,
  priorityTone,
  runTicketAction,
  statusTone,
  type TicketDetail,
  type TicketEvent,
  type TicketMessage,
  type TicketPriority,
  type TicketStatus,
} from "../../lib/support";
import { deliveryNotice, type DeliveryNotice } from "../../lib/supportClient";

const STATUSES: TicketStatus[] = ["open", "waiting_on_customer", "resolved", "closed"];
const PRIORITIES: TicketPriority[] = ["low", "normal", "high", "urgent"];

export default function OpsThread() {
  const { id = "" } = useParams();
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [messages, setMessages] = useState<TicketMessage[]>([]);
  const [events, setEvents] = useState<TicketEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<DeliveryNotice | null>(null);
  const [reply, setReply] = useState("");
  const [internal, setInternal] = useState(false);
  const [busy, setBusy] = useState(false);
  const [assignTo, setAssignTo] = useState("");

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await fetchThread(id, "desk");
      setTicket(data.ticket);
      setMessages(data.messages);
      setEvents(data.events);
      setAssignTo(data.ticket.assigned_email ?? "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this ticket");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
  }, [load]);

  async function act(payload: Parameters<typeof runTicketAction>[2], success: string) {
    setBusy(true);
    setNotice(null);
    setError(null);
    try {
      const result = await runTicketAction(id, "desk", payload);
      if (payload.action === "reply") {
        // The server tells us what really happened to the email. Never infer it.
        setNotice(deliveryNotice(result.email));
        setReply("");
      } else if (payload.action === "note") {
        setNotice({
          tone: "success",
          title: "Note saved.",
          detail: "Notes are internal and are never emailed to the customer.",
          followUp: false,
          recipient: "",
        });
        setReply("");
      } else {
        setNotice({ tone: "success", title: success, detail: "", followUp: false, recipient: "" });
      }
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update the ticket");
    } finally {
      setBusy(false);
    }
  }

  function noticeTone(tone: DeliveryNotice["tone"]): string {
    if (tone === "success") return "border-emerald-200 bg-emerald-50 text-ok";
    if (tone === "error") return "border-red-200 bg-red-50 text-bad";
    return "border-amber-200 bg-amber-50 text-amber-900";
  }

  if (loading) {
    return <div className="h-64 animate-pulse rounded-xl bg-rule/40" />;
  }

  if (error && !ticket) {
    return (
      <div>
        <Link to="/ops" className="inline-flex items-center gap-2 text-sm text-mute hover:text-ink">
          <ArrowLeft className="h-4 w-4" /> Queue
        </Link>
        <div className="mt-6">
          <Alert variant="error">{error}</Alert>
        </div>
      </div>
    );
  }

  if (!ticket) return null;

  return (
    <div>
      <Link
        to="/ops"
        className="inline-flex items-center gap-2 text-sm text-mute no-underline hover:text-ink"
      >
        <ArrowLeft className="h-4 w-4" /> Queue
      </Link>

      <header className="mt-4 mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display text-3xl tracking-tight text-ink">{ticket.subject}</h1>
            <span
              className={`rounded-full border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider ${statusTone(ticket.status)}`}
            >
              {DESK_STATUS_LABELS[ticket.status]}
            </span>
            <span
              className={`rounded-full border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider ${priorityTone(ticket.priority)}`}
            >
              {PRIORITY_LABELS[ticket.priority]}
            </span>
          </div>
          <p className="mt-1.5 text-xs text-mute">
            <span className="mono">{ticket.reference}</span> · {ticket.org_name || "Unknown firm"} ·
            opened {formatWhen(ticket.created_at)} · via {ticket.source}
          </p>
          {ticket.page_url ? (
            <p className="mt-1 break-all text-xs text-mute">Raised from {ticket.page_url}</p>
          ) : null}
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40"
          >
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
          {ticket.status === "resolved" || ticket.status === "closed" ? (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void act(
                  { action: "reopen" },
                  "Ticket reopened. The customer can see the thread again.",
                )
              }
              className="inline-flex h-10 items-center gap-2 rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40 disabled:opacity-50"
            >
              <RotateCcw className="h-4 w-4" /> Reopen
            </button>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => void act({ action: "close" }, "Ticket closed.")}
              className="inline-flex h-10 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40 disabled:opacity-50"
            >
              Close
            </button>
          )}
        </div>
      </header>

      {notice ? (
        <div
          role="status"
          className={`mb-5 rounded-lg border px-4 py-3 text-sm ${noticeTone(notice.tone)}`}
        >
          <p className="font-semibold">{notice.title}</p>
          {notice.detail ? <p className="mt-1">{notice.detail}</p> : null}
          {notice.followUp && notice.recipient ? (
            <button
              type="button"
              onClick={() => void navigator.clipboard?.writeText(notice.recipient)}
              className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-current px-2 py-1 text-xs font-semibold"
            >
              <Copy className="h-3.5 w-3.5" /> Copy {notice.recipient}
            </button>
          ) : null}
        </div>
      ) : null}
      {error ? <div className="mb-5"><Alert variant="error">{error}</Alert></div> : null}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_320px]">
        <div>
          <ol className="space-y-4">
            {messages.map((message) => {
              const mine = message.author_role === "agent";
              return (
                <li
                  key={message.id}
                  className={`rounded-xl border p-5 shadow-card ${
                    message.internal
                      ? "border-amber-200 bg-amber-50"
                      : mine
                      ? "border-accent/25 bg-accent/5"
                      : "border-rule/80 bg-white"
                  }`}
                >
                  <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                    <span className="font-semibold text-ink">
                      {message.internal
                        ? "Internal note"
                        : mine
                        ? "CA Unpacker support"
                        : message.author_role === "customer"
                        ? "Customer"
                        : "System"}
                    </span>
                    {message.author_email ? (
                      <span className="text-mute">{message.author_email}</span>
                    ) : null}
                    <span className="text-mute">{formatWhen(message.created_at)}</span>
                    {message.via !== "web" ? (
                      <span className="rounded-full border border-rule bg-white px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-mute">
                        {message.via}
                      </span>
                    ) : null}
                  </div>
                  <p className="whitespace-pre-wrap text-[15px] text-ink">{message.body}</p>
                </li>
              );
            })}
          </ol>

          <form
            className="mt-6 rounded-xl border border-rule/80 bg-white p-5 shadow-card"
            onSubmit={(event) => {
              event.preventDefault();
              void act(
                internal ? { action: "note", body: reply } : { action: "reply", body: reply },
                internal ? "Note saved." : "Reply sent.",
              );
            }}
          >
            <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
              <label
                htmlFor="ops-reply"
                className="text-xs font-semibold uppercase tracking-wider text-mute"
              >
                {internal ? "Internal note" : "Reply to the customer"}
              </label>
              <label className="inline-flex items-center gap-2 text-xs font-semibold text-mute">
                <input
                  type="checkbox"
                  checked={internal}
                  onChange={(event) => setInternal(event.target.checked)}
                  className="h-4 w-4"
                />
                <StickyNote className="h-3.5 w-3.5" /> Keep this internal
              </label>
            </div>
            <textarea
              id="ops-reply"
              value={reply}
              onChange={(event) => setReply(event.target.value)}
              rows={5}
              maxLength={8000}
              placeholder={
                internal
                  ? "What the team needs to know. The customer never sees this."
                  : "Answer plainly, say what you changed, and what the customer should do next."
              }
              className="w-full rounded-lg border border-rule bg-paper-bright px-3.5 py-3 text-[15px] text-ink outline-none transition placeholder:text-mute/50 focus:border-accent focus:ring-4 focus:ring-accent/15"
            />
            <div className="mt-4 sm:max-w-[240px]">
              <PrimaryButton type="submit" disabled={busy || reply.trim().length < 10}>
                <Send className="mr-2 h-4 w-4" />
                {busy ? "Saving…" : internal ? "Save note" : "Send reply"}
              </PrimaryButton>
            </div>
            {!internal ? (
              <p className="mt-3 flex items-center gap-2 text-xs text-mute">
                <Mail className="h-3.5 w-3.5" /> The reply is always saved to the portal. If the
                customer has an email on file, we email them too.
              </p>
            ) : null}
          </form>
        </div>

        <aside className="space-y-5">
          <section className="rounded-xl border border-rule/80 bg-white p-5 shadow-card">
            <h2 className="text-xs font-bold uppercase tracking-wider text-mute">Status</h2>
            <div className="mt-2">
              <SelectInput
                value={ticket.status}
                disabled={busy}
                onChange={(event) =>
                  void act(
                    { action: "status", status: event.target.value as TicketStatus },
                    "Status updated.",
                  )
                }
              >
                {STATUSES.map((value) => (
                  <option key={value} value={value}>
                    {DESK_STATUS_LABELS[value]}
                  </option>
                ))}
              </SelectInput>
            </div>

            <h2 className="mt-5 text-xs font-bold uppercase tracking-wider text-mute">Priority</h2>
            <div className="mt-2">
              <SelectInput
                value={ticket.priority}
                disabled={busy}
                onChange={(event) =>
                  void act(
                    { action: "priority", priority: event.target.value as TicketPriority },
                    "Priority updated.",
                  )
                }
              >
                {PRIORITIES.map((value) => (
                  <option key={value} value={value}>
                    {PRIORITY_LABELS[value]}
                  </option>
                ))}
              </SelectInput>
            </div>

            <h2 className="mt-5 text-xs font-bold uppercase tracking-wider text-mute">Assigned to</h2>
            <div className="mt-2 flex gap-2">
              <TextInput
                value={assignTo}
                onChange={(event) => setAssignTo(event.target.value)}
                placeholder="operator@example.com"
                aria-label="Assign to operator email"
              />
              <button
                type="button"
                disabled={busy}
                onClick={() => void act({ action: "assign", assign: assignTo }, "Assignment updated.")}
                className="h-11 shrink-0 rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40 disabled:opacity-50"
              >
                Save
              </button>
            </div>
          </section>

          <section className="rounded-xl border border-rule/80 bg-white p-5 shadow-card">
            <h2 className="text-xs font-bold uppercase tracking-wider text-mute">History</h2>
            <ol className="mt-3 space-y-2.5">
              {events.length === 0 ? (
                <li className="text-sm text-mute">No changes recorded yet.</li>
              ) : (
                events.map((event) => (
                  <li key={event.id} className="text-xs text-mute">
                    <span className="font-semibold text-ink">{event.kind}</span>
                    {event.from_value || event.to_value ? (
                      <>
                        {" "}
                        {event.from_value || "—"} → {event.to_value || "—"}
                      </>
                    ) : null}
                    <span className="block text-mute/80">
                      {event.actor_email || event.role} · {formatWhen(event.created_at)}
                    </span>
                  </li>
                ))
              )}
            </ol>
          </section>

          {ticket.app_version ? (
            <p className="text-xs text-mute">App version reported: {ticket.app_version}</p>
          ) : null}
        </aside>
      </div>
    </div>
  );
}
