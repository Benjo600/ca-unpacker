import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, RefreshCw, Send } from "lucide-react";
import { Alert, PrimaryButton } from "../components/ui";
import {
  STATUS_LABELS,
  fetchThread,
  formatWhen,
  runTicketAction,
  statusTone,
  type TicketDetail,
  type TicketMessage,
} from "../lib/support";

export default function SupportThread() {
  const { id = "" } = useParams();
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [messages, setMessages] = useState<TicketMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reply, setReply] = useState("");
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const bottom = useRef<HTMLDivElement | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await fetchThread(id, "org");
      setTicket(data.ticket);
      setMessages(data.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this request");
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => {
      void load();
    }, 30_000);
    return () => window.clearInterval(timer);
  }, [load]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [messages.length]);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    setSendError(null);
    setSending(true);
    try {
      await runTicketAction(id, "org", { action: "reply", body: reply });
      setReply("");
      await load();
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Could not send the reply");
    } finally {
      setSending(false);
    }
  }

  async function act(action: "close" | "reopen") {
    setSendError(null);
    try {
      await runTicketAction(id, "org", { action });
      await load();
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Could not update the request");
    }
  }

  if (loading) {
    return <div className="h-64 animate-pulse rounded-xl bg-rule/40" />;
  }

  if (error || !ticket) {
    return (
      <div>
        <Link to="/app/support" className="inline-flex items-center gap-2 text-sm text-mute hover:text-ink">
          <ArrowLeft className="h-4 w-4" /> All requests
        </Link>
        <div className="mt-6">
          <Alert variant="error">{error ?? "This request is not available."}</Alert>
        </div>
      </div>
    );
  }

  const closed = ticket.status === "closed" || ticket.status === "resolved";

  return (
    <div>
      <Link
        to="/app/support"
        className="inline-flex items-center gap-2 text-sm text-mute no-underline hover:text-ink"
      >
        <ArrowLeft className="h-4 w-4" /> All requests
      </Link>

      <header className="mt-4 mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="font-display text-3xl tracking-tight text-ink">{ticket.subject}</h1>
            <span
              className={`rounded-full border px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider ${statusTone(ticket.status)}`}
            >
              {STATUS_LABELS[ticket.status]}
            </span>
          </div>
          <p className="mt-1.5 text-xs text-mute">
            <span className="mono">{ticket.reference}</span> · opened{" "}
            {formatWhen(ticket.created_at)}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => void load()}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40"
          >
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
          {closed ? (
            <button
              type="button"
              onClick={() => void act("reopen")}
              className="inline-flex h-10 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40"
            >
              Reopen
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void act("close")}
              className="inline-flex h-10 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40"
            >
              Close request
            </button>
          )}
        </div>
      </header>

      <ol className="space-y-4">
        {messages.map((message) => {
          const mine = message.author_role === "customer";
          return (
            <li
              key={message.id}
              className={`rounded-xl border p-5 shadow-card ${
                mine ? "border-rule/80 bg-white" : "border-accent/25 bg-accent/5"
              }`}
            >
              <div className="mb-2 flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-ink">
                  {mine ? "You" : message.author_role === "agent" ? "CA Unpacker support" : "System"}
                </span>
                <span className="text-mute">{formatWhen(message.created_at)}</span>
              </div>
              <p className="whitespace-pre-wrap text-[15px] text-ink">{message.body}</p>
            </li>
          );
        })}
      </ol>
      <div ref={bottom} />

      {closed ? (
        <p className="mt-6 rounded-lg border border-rule bg-paper-bright px-4 py-3 text-sm text-mute">
          This request is {ticket.status === "closed" ? "closed" : "marked resolved"}. Reply below to
          reopen it, or open a new request.
        </p>
      ) : null}

      <form onSubmit={send} className="mt-6 rounded-xl border border-rule/80 bg-white p-5 shadow-card">
        <label htmlFor="reply" className="mb-2 block text-xs font-semibold uppercase tracking-wider text-mute">
          Add a message
        </label>
        <textarea
          id="reply"
          value={reply}
          onChange={(event) => setReply(event.target.value)}
          rows={4}
          maxLength={8000}
          placeholder="Add anything that helps: the client, the period, the file name."
          className="w-full rounded-lg border border-rule bg-paper-bright px-3.5 py-3 text-[15px] text-ink outline-none transition placeholder:text-mute/50 focus:border-accent focus:ring-4 focus:ring-accent/15"
        />
        {sendError ? <div className="mt-3"><Alert variant="error">{sendError}</Alert></div> : null}
        <div className="mt-4 sm:max-w-[220px]">
          <PrimaryButton type="submit" disabled={sending || reply.trim().length < 10}>
            <Send className="mr-2 h-4 w-4" />
            {sending ? "Sending…" : "Send reply"}
          </PrimaryButton>
        </div>
      </form>
    </div>
  );
}
