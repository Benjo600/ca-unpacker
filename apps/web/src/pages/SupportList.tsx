import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ChevronRight, MessageSquarePlus, Search } from "lucide-react";
import { Alert, FieldLabel, PrimaryButton, SelectInput, TextInput } from "../components/ui";
import {
  CATEGORY_LABELS,
  STATUS_LABELS,
  createTicket,
  formatWhen,
  listTickets,
  statusTone,
  type TicketCategory,
  type TicketCounts,
  type TicketListItem,
  type TicketStatus,
} from "../lib/support";
import { useDebouncedValue } from "../lib/useDebouncedValue";

const FILTERS: Array<{ value: TicketStatus | ""; label: string }> = [
  { value: "", label: "All" },
  { value: "open", label: "Open" },
  { value: "waiting_on_customer", label: "Waiting on me" },
  { value: "resolved", label: "Resolved" },
  { value: "closed", label: "Closed" },
];

const CATEGORIES = Object.keys(CATEGORY_LABELS) as TicketCategory[];

export default function SupportList() {
  const navigate = useNavigate();
  const [tickets, setTickets] = useState<TicketListItem[]>([]);
  const [counts, setCounts] = useState<TicketCounts | null>(null);
  const [status, setStatus] = useState<TicketStatus | "">("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [composing, setComposing] = useState(false);
  const [subject, setSubject] = useState("");
  const [category, setCategory] = useState<TicketCategory>("question");
  const [body, setBody] = useState("");
  const [consent, setConsent] = useState(false);
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);
  const debouncedQuery = useDebouncedValue(query, 300);

  // A slow reply to an old search must never overwrite the current one.
  const requestSeq = useRef(0);
  // A double click or a second Enter can arrive before React re-renders.
  const sendingRef = useRef(false);

  const load = useCallback(async () => {
    const seq = ++requestSeq.current;
    setLoading(true);
    setError(null);
    try {
      const data = await listTickets({ scope: "org", status, q: debouncedQuery });
      if (seq !== requestSeq.current) return;
      setTickets(data.tickets);
      setCounts(data.counts);
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setError(err instanceof Error ? err.message : "Could not load your requests");
    } finally {
      if (seq === requestSeq.current) setLoading(false);
    }
  }, [status, debouncedQuery]);

  useEffect(() => {
    void load();
  }, [load]);

  const filtering = status !== "" || debouncedQuery.trim() !== "";
  const showEmpty = !loading && tickets.length === 0;

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (sendingRef.current) return;
    setSendError(null);
    if (!consent) {
      setSendError("Confirm that support may read this request.");
      return;
    }
    sendingRef.current = true;
    setSending(true);
    try {
      const result = await createTicket({ subject, body, category, consent });
      setSubject("");
      setBody("");
      setConsent(false);
      setComposing(false);
      navigate(`/app/support/${result.ticket.id}`);
    } catch (err) {
      setSendError(err instanceof Error ? err.message : "Could not send the request");
    } finally {
      sendingRef.current = false;
      setSending(false);
    }
  }

  return (
    <div>
      <header className="mb-8 flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-accent">
            Help
          </p>
          <h1 className="font-display mt-2 text-4xl tracking-tight text-ink">Support</h1>
          <p className="mt-2 max-w-xl text-sm text-mute">
            Ask us anything about the app, your plan, or a document that did not read.
            Anyone in your firm can see the reply.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setComposing((open) => !open)}
          aria-expanded={composing}
          className="inline-flex h-11 items-center gap-2 rounded-lg bg-ink px-4 text-sm font-semibold text-paper transition hover:bg-[#0f1c17]"
        >
          <MessageSquarePlus className="h-4 w-4" strokeWidth={2} />
          {composing ? "Close" : "New request"}
        </button>
      </header>

      {composing ? (
        <form
          onSubmit={handleSubmit}
          className="mb-8 rounded-xl border border-rule/80 bg-white p-6 shadow-card"
        >
          <h2 className="font-display text-2xl tracking-tight text-ink">New request</h2>
          <div className="mt-5 grid gap-5">
            <div>
              <FieldLabel htmlFor="ticket-subject">Subject</FieldLabel>
              <TextInput
                id="ticket-subject"
                value={subject}
                onChange={(event) => setSubject(event.target.value)}
                maxLength={120}
                minLength={4}
                required
                placeholder="Invoice from August was not read"
              />
            </div>
            <div>
              <FieldLabel htmlFor="ticket-category">What is this about?</FieldLabel>
              <SelectInput
                id="ticket-category"
                value={category}
                onChange={(event) => setCategory(event.target.value as TicketCategory)}
              >
                {CATEGORIES.map((value) => (
                  <option key={value} value={value}>
                    {CATEGORY_LABELS[value]}
                  </option>
                ))}
              </SelectInput>
            </div>
            <div>
              <FieldLabel htmlFor="ticket-body">What happened?</FieldLabel>
              <textarea
                id="ticket-body"
                value={body}
                onChange={(event) => setBody(event.target.value)}
                rows={6}
                maxLength={8000}
                minLength={10}
                required
                placeholder="Tell us what you expected, what the app did, and which client or period it was."
                className="w-full rounded-lg border border-rule bg-paper-bright px-3.5 py-3 text-[15px] text-ink outline-none transition placeholder:text-mute/50 focus:border-accent focus:ring-4 focus:ring-accent/15"
              />
            </div>
            <label className="flex items-start gap-3 text-sm text-ink">
              <input
                type="checkbox"
                checked={consent}
                onChange={(event) => setConsent(event.target.checked)}
                className="mt-1 h-4 w-4"
              />
              <span>
                Support may read this message and the details of my firm's account to
                answer it. Do not paste client figures you would not email.
              </span>
            </label>
            {sendError ? (
              <div role="alert">
                <Alert variant="error">{sendError}</Alert>
              </div>
            ) : null}
            <div className="sm:max-w-xs">
              <PrimaryButton type="submit" disabled={sending}>
                {sending ? "Sending…" : "Send request"}
              </PrimaryButton>
            </div>
          </div>
        </form>
      ) : null}

      <div className="mb-5 flex flex-wrap items-center gap-2">
        {FILTERS.map((filter) => (
          <button
            key={filter.value || "all"}
            type="button"
            onClick={() => setStatus(filter.value)}
            aria-pressed={status === filter.value}
            className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
              status === filter.value
                ? "border-ink bg-ink text-paper"
                : "border-rule bg-white text-mute hover:border-ink/40 hover:text-ink"
            }`}
          >
            {filter.label}
            {filter.value === "open" && counts ? ` (${counts.open})` : ""}
            {filter.value === "waiting_on_customer" && counts
              ? ` (${counts.waiting_on_customer})`
              : ""}
          </button>
        ))}
        <div className="relative ml-auto w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-mute/70" />
          <TextInput
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search subject or reference"
            className="pl-9"
            aria-label="Search requests"
          />
        </div>
      </div>

      {error ? (
        <div className="mb-5" role="alert">
          <Alert variant="error">{error}</Alert>
          <button
            type="button"
            onClick={() => void load()}
            className="mt-2 inline-flex h-9 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40"
          >
            Try again
          </button>
        </div>
      ) : null}

      {loading && tickets.length === 0 ? (
        <div className="h-40 animate-pulse rounded-xl bg-rule/40" />
      ) : showEmpty ? (
        <div className="rounded-xl border border-rule/80 bg-white px-6 py-16 text-center shadow-card">
          <p className="font-display text-xl text-ink">
            {filtering ? "Nothing matches this view" : "No requests yet"}
          </p>
          <p className="mt-2 text-sm text-mute">
            {filtering
              ? "Try another filter, or clear the search to see every request."
              : "When you send one, the reply appears here for anyone in your firm."}
          </p>
          {filtering ? (
            <button
              type="button"
              onClick={() => {
                setStatus("");
                setQuery("");
              }}
              className="mt-4 inline-flex h-9 items-center rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40"
            >
              Clear filters
            </button>
          ) : null}
        </div>
      ) : (
        <ul className="space-y-3" aria-busy={loading}>
          {tickets.map((ticket) => (
            <li key={ticket.id}>
              <Link
                to={`/app/support/${ticket.id}`}
                className="flex items-start gap-4 rounded-xl border border-rule/80 bg-white px-5 py-4 no-underline shadow-card transition hover:border-accent/40"
              >
                <span
                  aria-hidden
                  className={`mt-2 h-2 w-2 shrink-0 rounded-full ${
                    ticket.unread ? "bg-accent" : "bg-rule"
                  }`}
                />
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="break-words font-semibold text-ink">
                      {ticket.subject}
                    </span>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${statusTone(ticket.status)}`}
                    >
                      {STATUS_LABELS[ticket.status]}
                    </span>
                    {ticket.unread ? (
                      <span className="text-[10px] font-bold uppercase tracking-wider text-accent">
                        New reply
                      </span>
                    ) : null}
                  </span>
                  <span className="mt-1 block truncate text-sm text-mute">
                    {ticket.last_message || "No messages yet"}
                  </span>
                  <span className="mt-1.5 block text-xs text-mute">
                    <span className="mono">{ticket.reference}</span> · updated{" "}
                    {formatWhen(ticket.last_message_at ?? ticket.updated_at)}
                  </span>
                </span>
                <ChevronRight className="mt-2 h-4 w-4 shrink-0 text-mute/60" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
