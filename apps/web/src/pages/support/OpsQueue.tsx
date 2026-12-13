import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw, Search } from "lucide-react";
import { Alert, TextInput } from "../../components/ui";
import {
  DESK_STATUS_LABELS,
  PRIORITY_LABELS,
  formatWhen,
  listTickets,
  priorityTone,
  statusTone,
  type TicketCounts,
  type TicketListItem,
  type TicketStatus,
} from "../../lib/support";
import { useDebouncedValue } from "../../lib/useDebouncedValue";

const TABS: Array<{ value: TicketStatus | ""; label: string }> = [
  { value: "", label: "Everything" },
  { value: "open", label: "Needs an answer" },
  { value: "waiting_on_customer", label: "Waiting on customer" },
  { value: "resolved", label: "Resolved" },
  { value: "closed", label: "Closed" },
];

/** The server caps a page at 100 rows; say so rather than look complete. */
const PAGE_LIMIT = 100;
/** How often the queue re-reads itself so a new request is not missed. */
const QUEUE_POLL_MS = 45_000;

export default function OpsQueue() {
  const [tickets, setTickets] = useState<TicketListItem[]>([]);
  const [counts, setCounts] = useState<TicketCounts | null>(null);
  const [status, setStatus] = useState<TicketStatus | "">("open");
  const [assigned, setAssigned] = useState<"me" | "none" | "">("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [checkedAt, setCheckedAt] = useState<number | null>(null);
  const debouncedQuery = useDebouncedValue(query, 300);
  // A slow answer to an old tab must never replace the current page.
  const requestSeq = useRef(0);

  const load = useCallback(async (silent = false) => {
    const seq = ++requestSeq.current;
    // A background check must not blank a queue the operator is reading.
    if (!silent) setLoading(true);
    setError(null);
    try {
      const data = await listTickets({
        scope: "desk",
        status,
        assigned,
        q: debouncedQuery,
        limit: PAGE_LIMIT,
      });
      if (seq !== requestSeq.current) return;
      setTickets(data.tickets);
      setCounts(data.counts);
      setCheckedAt(Date.now());
    } catch (err) {
      if (seq !== requestSeq.current) return;
      setError(err instanceof Error ? err.message : "Could not load the queue");
    } finally {
      if (seq === requestSeq.current && !silent) setLoading(false);
    }
  }, [status, assigned, debouncedQuery]);

  useEffect(() => {
    void load();
  }, [load]);

  // A queue that only changes when the page is reloaded is not a queue: a new
  // request would sit unseen on an operator's screen.
  useEffect(() => {
    const timer = window.setInterval(() => void load(true), QUEUE_POLL_MS);
    return () => window.clearInterval(timer);
  }, [load]);

  const moreThanAPage = counts !== null && counts.total > tickets.length && tickets.length >= PAGE_LIMIT;

  return (
    <div>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-[11px] font-bold uppercase tracking-[0.16em] text-accent">Support</p>
          <h1 className="font-display mt-1 text-3xl tracking-tight text-ink">Queue</h1>
        </div>
        {counts ? (
          <dl className="flex flex-wrap gap-6 text-sm">
            <div>
              <dt className="text-[10px] font-bold uppercase tracking-wider text-mute">Needs an answer</dt>
              <dd className="tabular-nums text-2xl font-semibold text-ink">{counts.open}</dd>
            </div>
            <div>
              <dt className="text-[10px] font-bold uppercase tracking-wider text-mute">Waiting</dt>
              <dd className="tabular-nums text-2xl font-semibold text-ink">
                {counts.waiting_on_customer}
              </dd>
            </div>
            <div>
              <dt className="text-[10px] font-bold uppercase tracking-wider text-mute">Unread</dt>
              <dd className="tabular-nums text-2xl font-semibold text-accent">{counts.unread}</dd>
            </div>
          </dl>
        ) : null}
      </header>

      <div className="mb-5 flex flex-wrap items-center gap-2">
        {TABS.map((tab) => (
          <button
            key={tab.value || "all"}
            type="button"
            onClick={() => setStatus(tab.value)}
            aria-pressed={status === tab.value}
            className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition ${
              status === tab.value
                ? "border-ink bg-ink text-paper"
                : "border-rule bg-white text-mute hover:border-ink/40 hover:text-ink"
            }`}
          >
            {tab.label}
          </button>
        ))}
        <div className="ml-2 flex gap-1">
          {[
            { value: "" as const, label: "Anyone" },
            { value: "me" as const, label: "Mine" },
            { value: "none" as const, label: "Unassigned" },
          ].map((option) => (
            <button
              key={option.value || "anyone"}
              type="button"
              onClick={() => setAssigned(option.value)}
              aria-pressed={assigned === option.value}
              className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                assigned === option.value
                  ? "bg-accent/15 text-accent"
                  : "text-mute hover:text-ink"
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
        <div className="relative ml-auto w-full max-w-xs">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-mute/70" />
          <TextInput
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search firm, subject or reference"
            className="pl-9"
            aria-label="Search the queue"
          />
        </div>
        <button
          type="button"
          onClick={() => void load()}
          disabled={loading}
          title="The queue checks itself every 45 seconds"
          className="inline-flex h-11 shrink-0 items-center gap-2 rounded-lg border border-rule bg-white px-3 text-sm font-semibold text-ink transition hover:border-ink/40 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          <span className="sr-only">Refresh the queue</span>
          <span aria-hidden className="hidden sm:inline">
            Refresh
          </span>
        </button>
      </div>
      <p className="-mt-2 mb-5 text-xs text-mute" aria-live="polite">
        {checkedAt
          ? `Checked at ${new Date(checkedAt).toLocaleTimeString(undefined, {
              hour: "2-digit",
              minute: "2-digit",
            })}. New requests appear here on their own.`
          : "Checking for requests…"}
      </p>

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

      <div className="overflow-hidden rounded-xl border border-rule/80 bg-white shadow-card">
        {loading && tickets.length === 0 ? (
          <div className="h-48 animate-pulse bg-rule/30" />
        ) : tickets.length === 0 ? (
          <p className="px-5 py-16 text-center text-sm text-mute">
            Nothing in this view. A quiet queue is the goal.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-left text-sm">
              <caption className="sr-only">
                Support queue, {tickets.length} {tickets.length === 1 ? "request" : "requests"}
              </caption>
              <thead>
                <tr className="border-b border-rule bg-paper-bright text-[10px] font-bold uppercase tracking-wider text-mute">
                  <th scope="col" className="px-5 py-3.5">
                    <span className="sr-only">Unread</span>
                  </th>
                  <th scope="col" className="px-3 py-3.5">Request</th>
                  <th scope="col" className="px-3 py-3.5">Firm</th>
                  <th scope="col" className="px-3 py-3.5">Priority</th>
                  <th scope="col" className="px-3 py-3.5">Status</th>
                  <th scope="col" className="px-3 py-3.5">Assigned</th>
                  <th scope="col" className="px-5 py-3.5">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule/80">
                {tickets.map((ticket) => (
                  <tr key={ticket.id} className="transition hover:bg-paper-bright/80">
                    <td className="px-5 py-4">
                      <span
                        aria-hidden
                        className={`block h-2 w-2 rounded-full ${
                          ticket.unread ? "bg-accent" : "bg-rule"
                        }`}
                      />
                      {ticket.unread ? <span className="sr-only">Unread</span> : null}
                    </td>
                    <td className="max-w-[26rem] px-3 py-4">
                      <Link
                        to={`/ops/${ticket.id}`}
                        className="break-words font-semibold text-ink no-underline hover:text-accent"
                      >
                        {ticket.subject}
                      </Link>
                      <span className="mt-0.5 block truncate text-xs text-mute">
                        <span className="mono">{ticket.reference}</span> · {ticket.last_message}
                      </span>
                    </td>
                    <td className="px-3 py-4 break-words text-mute">{ticket.org_name || "-"}</td>
                    <td className="px-3 py-4">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${priorityTone(ticket.priority)}`}
                      >
                        {PRIORITY_LABELS[ticket.priority]}
                      </span>
                    </td>
                    <td className="px-3 py-4">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${statusTone(ticket.status)}`}
                      >
                        {DESK_STATUS_LABELS[ticket.status]}
                      </span>
                    </td>
                    <td className="px-3 py-4 break-all text-xs text-mute">
                      {ticket.assigned_email || "Unassigned"}
                    </td>
                    <td className="px-5 py-4 text-xs text-mute">
                      {formatWhen(ticket.last_message_at ?? ticket.updated_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {moreThanAPage ? (
        <p className="mt-3 text-xs text-mute">
          Showing the {PAGE_LIMIT} most recently updated requests. Narrow the view with a
          tab or a search to see the rest.
        </p>
      ) : null}
    </div>
  );
}
