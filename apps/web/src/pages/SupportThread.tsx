import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, RefreshCw, Send } from "lucide-react";
import { Alert, PrimaryButton } from "../components/ui";
import {
  STATUS_LABELS,
  announceThreadRead,
  fetchThread,
  formatWhen,
  runTicketAction,
  statusTone,
  type TicketDetail,
  type TicketMessage,
} from "../lib/support";
import { isSendKey, threadLimits } from "../lib/supportClient";

export default function SupportThread() {
  const { id = "" } = useParams();
  const [ticket, setTicket] = useState<TicketDetail | null>(null);
  const [messages, setMessages] = useState<TicketMessage[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reply, setReply] = useState("");
  const [sending, setSending] = useState(false);
  const [busy, setBusy] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const [truncated, setTruncated] = useState(false);
  const bottom = useRef<HTMLDivElement | null>(null);
  const composer = useRef<HTMLTextAreaElement | null>(null);
  const heading = useRef<HTMLHeadingElement | null>(null);
  const focusedOnce = useRef(false);
  const announced = useRef(false);
  const inFlight = useRef(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const data = await fetchThread(id, "org");
      setTicket(data.ticket);
      // The server already hides internal notes in this scope; drop them again
      // here so a customer screen can never render one if that ever regresses.
      setMessages(data.messages.filter((message) => !message.internal));
      setTruncated(data.messages_truncated === true);
      // Reading the thread clears the firm's badge; say so once, not on every poll.
      if (!announced.current) {
        announced.current = true;
        announceThreadRead();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load this request");
    } finally {
      setLoading(false);
    }
  }, [id]);

  // A different id in the same route must not show the previous thread.
  useEffect(() => {
    setLoading(true);
    setTicket(null);
    setMessages([]);
    setTruncated(false);
    announced.current = false;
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

  // Land the keyboard on the thread that was just opened, not at the top of the page.
  // `preventScroll` keeps the newest message in view while the heading takes focus.
  useEffect(() => {
    if (loading || !ticket || focusedOnce.current) return;
    focusedOnce.current = true;
    heading.current?.focus({ preventScroll: true });
  }, [loading, ticket]);

  async function send(event: React.FormEvent) {
    event.preventDefault();
    if (inFlight.current) return;
    setSendError(null);
    const text = reply.trim();
    if (text.length < 10) {
      setSendError("Write at least 10 characters so the request is clear.");
      composer.current?.focus();
      return;
    }
    inFlight.current = true;
    setSending(true);
    try {
      await runTicketAction(id, "org", { action: "reply", body: text });
      // Only clear once the server has the message.
      setReply("");
      await load();
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Could not send the reply");
    } finally {
      inFlight.current = false;
      setSending(false);
      composer.current?.focus();
    }
  }

  async function act(action: "close" | "reopen") {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setSendError(null);
    try {
      await runTicketAction(id, "org", { action });
      await load();
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Could not update the request");
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  if (loading) {
    return <div className="h-64 animate-pulse rounded-xl bg-rule/40" />;
  }

  if (!ticket) {
    return (
      <div>
        <Link to="/app/support" className="inline-flex items-center gap-2 text-sm text-mute hover:text-ink">
          <ArrowLeft className="h-4 w-4" /> All requests
        </Link>
        <div className="mt-6" role="alert">
          <Alert variant="error">{error ?? "This request is not available."}</Alert>
        </div>
        {error ? (
          <button
            type="button"
            onClick={() => {
              setLoading(true);
              void load();
            }}
            className="mt-3 inline-flex h-9 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40"
          >
            Try again
          </button>
        ) : null}
      </div>
    );
  }

  const closed = ticket.status === "closed" || ticket.status === "resolved";
  const limits = threadLimits(messages.length, truncated);
  const tooShort = reply.trim().length > 0 && reply.trim().length < 10;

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
            <h1
              ref={heading}
              tabIndex={-1}
              className="break-words font-display text-3xl tracking-tight text-ink outline-none"
            >
              {ticket.subject}
            </h1>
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
            disabled={busy}
            className="inline-flex h-10 items-center gap-2 rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw className="h-4 w-4" /> Refresh
          </button>
          {closed ? (
            <button
              type="button"
              onClick={() => void act("reopen")}
              disabled={busy}
              className="inline-flex h-10 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy ? "Working…" : "Reopen"}
            </button>
          ) : (
            <button
              type="button"
              onClick={() => void act("close")}
              disabled={busy}
              className="inline-flex h-10 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {busy ? "Working…" : "Close request"}
            </button>
          )}
        </div>
      </header>

      {/* A refresh that fails while the thread is on screen used to fail silently. */}
      {error ? (
        <div className="mb-5" role="alert">
          <Alert variant="error">{error}</Alert>
        </div>
      ) : null}

      <ol className="space-y-4" aria-label="Conversation">
        {messages.length === 0 ? (
          <li className="rounded-xl border border-rule/80 bg-white px-5 py-10 text-center text-sm text-mute shadow-card">
            No messages yet.
          </li>
        ) : null}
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
              <p className="whitespace-pre-wrap break-words text-[15px] text-ink">
                {message.body}
              </p>
            </li>
          );
        })}
      </ol>
      <div ref={bottom} />

      {limits.atLimit ? (
        <p className="mt-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          This conversation is very long: the newest {limits.shown} messages are shown, so
          the earliest ones are not. Anything you send is still saved for support.
        </p>
      ) : null}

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
          ref={composer}
          value={reply}
          onChange={(event) => setReply(event.target.value)}
          onKeyDown={(event) => {
            if (!isSendKey(event)) return;
            event.preventDefault();
            if (sending) return;
            event.currentTarget.form?.requestSubmit();
          }}
          rows={4}
          maxLength={8000}
          placeholder="Add anything that helps: the client, the period, the file name."
          className="w-full rounded-lg border border-rule bg-paper-bright px-3.5 py-3 text-[15px] text-ink outline-none transition placeholder:text-mute/50 focus:border-accent focus:ring-4 focus:ring-accent/15"
        />
        <p className="mt-1.5 text-xs text-mute">
          Enter sends. Shift+Enter starts a new line.
          {tooShort ? " A message needs at least 10 characters." : ""}
        </p>
        {sendError ? (
          <div className="mt-3" role="alert">
            <Alert variant="error">{sendError}</Alert>
          </div>
        ) : null}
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
