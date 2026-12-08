import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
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

export default function OpsQueue() {
  const [tickets, setTickets] = useState<TicketListItem[]>([]);
  const [counts, setCounts] = useState<TicketCounts | null>(null);
  const [status, setStatus] = useState<TicketStatus | "">("open");
  const [assigned, setAssigned] = useState<"me" | "none" | "">("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const debouncedQuery = useDebouncedValue(query, 300);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listTickets({ scope: "desk", status, assigned, q: debouncedQuery, limit: 100 });
      setTickets(data.tickets);
      setCounts(data.counts);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load the queue");
    } finally {
      setLoading(false);
    }
  }, [status, assigned, debouncedQuery]);

  useEffect(() => {
    void load();
  }, [load]);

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
      </div>

      {error ? <Alert variant="error">{error}</Alert> : null}

      <div className="overflow-hidden rounded-xl border border-rule/80 bg-white shadow-card">
        {loading ? (
          <div className="h-48 animate-pulse bg-rule/30" />
        ) : tickets.length === 0 ? (
          <p className="px-5 py-16 text-center text-sm text-mute">
            Nothing in this view. A quiet queue is the goal.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[980px] text-left text-sm">
              <thead>
                <tr className="border-b border-rule bg-paper-bright text-[10px] font-bold uppercase tracking-wider text-mute">
                  <th className="px-5 py-3.5" />
                  <th className="px-3 py-3.5">Request</th>
                  <th className="px-3 py-3.5">Firm</th>
                  <th className="px-3 py-3.5">Priority</th>
                  <th className="px-3 py-3.5">Status</th>
                  <th className="px-3 py-3.5">Assigned</th>
                  <th className="px-5 py-3.5">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule/80">
                {tickets.map((ticket) => (
                  <tr key={ticket.id} className="transition hover:bg-paper-bright/80">
                    <td className="px-5 py-4">
                      <span
                        aria-label={ticket.unread ? "Unread" : "Read"}
                        className={`block h-2 w-2 rounded-full ${
                          ticket.unread ? "bg-accent" : "bg-rule"
                        }`}
                      />
                    </td>
                    <td className="px-3 py-4">
                      <Link
                        to={`/ops/${ticket.id}`}
                        className="font-semibold text-ink no-underline hover:text-accent"
                      >
                        {ticket.subject}
                      </Link>
                      <span className="mt-0.5 block truncate text-xs text-mute">
                        <span className="mono">{ticket.reference}</span> · {ticket.last_message}
                      </span>
                    </td>
                    <td className="px-3 py-4 text-mute">{ticket.org_name || "-"}</td>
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
                    <td className="px-3 py-4 text-xs text-mute">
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
    </div>
  );
}
