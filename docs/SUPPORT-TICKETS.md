# Support tickets — the web support desk

**Status:** built 7 Dec 2026; audited end to end on 13 Dec 2026 (migration, three
Edge Functions, customer screens, desk queue, desktop handoff) and merged to
`main`. **Not deployed**: no database, no Resend key, no cron yet. There is also
no click-through by Ben — see "What still needs Ben" at the end.

A customer support queue that lives on the web portal, for CA firms using CA
Unpacker. It replaces "tickets are stored, nobody answers them": every request
now has a thread, an owner, a status, and a reply that reaches the customer by
email.

## Who sees what

| Where | Who | What they get |
|---|---|---|
| `/app/support` | any signed-in user of a firm | that firm's tickets: new request, thread, reply, close/reopen |
| `/ops` | an operator (admin grant + live MFA) | every firm's queue: filter by status, priority, assignee; reply, internal note, reopen/close, status/priority/assign, full change history |

A ticket belongs to the **firm**, not the person who opened it, matching billing
and quotas. Anyone in the firm can read the thread and reply; the unread badge
counts per firm.

`/ops` is deliberately its own URL and shell rather than a tab inside `/admin`,
so it can be pointed at its own host later without moving a page. It still
authenticates the same operator account.

## The rules that matter

- **Status** — `open`, `waiting_on_customer`, `resolved`, `closed`.
  A customer reply re-opens the thread (`open`). A public desk reply hands it
  back (`waiting_on_customer`). Resolving and closing are explicit actions.
- **Unread** — one read cursor per side (`org_read_at`, `desk_read_at`) because
  the thread is shared by the whole firm. The rule lives in one place
  (`_shared/tickets.ts:isUnread`); the `support_ticket_inbox` view only supplies
  timestamps, so there is no second definition to drift.
- **Internal notes** are rows with `internal = true` on the same thread. The
  customer scope filters them out **server side**, so a browser cannot ask for
  them. A note can never be stored as a customer turn (database constraint) and
  is never emailed.
- **Privacy** — a ticket id from another firm returns `404`, not "forbidden", and
  the firm filter always comes from the caller's profile, never from the request.

## Data

| Table | Purpose |
|---|---|
| `support_tickets` | one row per request: firm, reference, subject, category, status, priority, source, assignee, read cursors |
| `support_ticket_messages` | the thread; `internal` marks a desk-only note, `via` records web/desktop/email |
| `support_ticket_events` | append-only history: created, status, priority, assignee, note, reopened, closed |
| `support_email_outbox` | every notification before it is sent, with attempts and the provider's error |
| `support_ticket_inbox` (view) | ticket + newest **public** message + firm name, for the queue in one query |

RLS is enabled and there are **no policies and no grants** for `anon` or
`authenticated` on any of them: reads and writes go through the Edge Functions
with the service role. A missing check in a function is therefore the only way
in, and the functions scope every query themselves.

The desktop assistant's requests (`support_requests`) are untouched and keep
their `SR-xxxxxxxx` reference. `support-request` now also opens a ticket for each
one, so desktop and web requests land in the same queue; the reference shown to
the customer is unchanged because it is derived from the same request id. The
migration backfills every request already filed, including the assistant
transcript as an internal note.

What that handoff promises, and what it does not:

- **One request, one ticket.** The function looks for a ticket with this
  `legacy_request_id` before inserting, so the second send of the same request
  (a doubled click, or a retry after a lost response) reuses the ticket instead
  of opening a duplicate. A resend of the same summary and conversation within
  ten minutes also reuses the `support_requests` row, so it returns the same
  reference and does not count against the limit twice.
- **No half-created ticket.** If the customer's message cannot be stored, the
  ticket row is deleted again (messages cascade) rather than left as an empty
  thread in the queue. The transcript note is clipped to fit the database's
  1–8000 body check **including** its label — before that, a long conversation
  made the note fail in silence and the desk never saw it.
- **Failure is recorded, not swallowed.** When the ticket cannot be opened at
  all, the request row is marked `support_requests.status = 'ticket_missing'`
  and the error is logged; the customer's own reference still works, and the next
  send of the same request opens the missing ticket. The desktop is not told to
  say "not sent" — the request *is* saved — but it is no longer silent to the
  operator.
- **The subject is not the web form's subject.** The desktop sends no topic, so
  the subject is the first sentence of the summary (falling back to the summary,
  then "Support request"), clamped to 120 characters. `tickets.ts` wants 4–120
  for the web form; the desktop path enforces the same shape in `buildSubject`,
  and the database enforces 1–120, so a short or overlong subject cannot be
  stored. The category is always `other` for a desktop request.

## Endpoints

| Function | Method | Purpose |
|---|---|---|
| `support-tickets` | `GET ?scope=org\|desk&status=&assigned=me\|none&q=&limit=` | the queue |
| `support-tickets` | `POST {subject, body, category, consent, page_url?, app_version?}` | file a request (10 per firm per day) |
| `support-ticket` | `GET ?id=&scope=` | one thread; marks it read for the caller's side |
| `support-ticket` | `POST {id, action, …}` | `reply`, `note`, `close`, `reopen`, `status`, `priority`, `assign` |
| `support-mail` | `POST` | drain the email backlog (cron, or an operator) |

A thread read returns the **newest** 500 messages, oldest-first, plus
`messages_truncated: true` when older turns were left out (the screens say so).
Desk history is the newest 200 changes. The reply endpoint reports the real
email outcome as `email.state` (`sent`, `queued`, `not_configured`,
`no_address`, `failed`) and every action returns the same shape.

Limits: subject 4–120 characters, message 10–8000, control characters refused,
60 customer messages per firm per day. These are the **web form's** rules
(`_shared/tickets.ts`). The desktop intake is looser: 5 requests per user per
Indian calendar day (it used to be the UTC day, whose 05:30 IST boundary allowed
ten in one Indian day and blocked a customer from 00:30), summary 10–1500, and a
subject derived from the summary rather than typed (see the handoff notes above).

## Email

Provider: **Resend** (one JSON POST, no SDK). Secrets:

```
RESEND_API_KEY        # provider key
SUPPORT_EMAIL_FROM    # e.g. "CA Unpacker Support <support@yourdomain>"
SUPPORT_DESK_EMAIL    # where new requests and customer replies go
SUPPORT_WEB_URL       # e.g. https://portal.yourdomain  (links in the email)
SUPPORT_MAIL_SECRET   # bearer for the support-mail cron call
```

- New request → desk. Customer reply → desk. Public desk reply → the customer
  who opened the ticket.
- Nothing is sent from the request handler itself: the notification is a row in
  `support_email_outbox` first, then the send is attempted (best effort, max 5
  tries, error recorded).
- The reply response carries `email.state`, which is what the desk shows. The
  states are `sent`, `queued`, `not_configured`, `no_address` and `failed`; a
  failed send also carries a short `reason`. `email_queued` is kept for older
  callers and is true only for `sent`/`queued`.
- **No customer address**: nothing is written to the outbox and the desk is told
  "no email was sent". A blank outbox row would drain into nothing and is never
  created.
- **No key set**: the row stays `pending` with `last_error = not_configured` and
  attempts are *not* burned, so the backlog drains as soon as the key exists.
  The reply is reported as `not_configured`, not `queued`: the customer was not
  emailed now.
- A reply is always stored on the thread and visible on the portal whatever
  happens to the email. Email is a notification, not the message.
- `support-mail` flushes the backlog on a schedule. Suggested cron: every 5
  minutes, `Authorization: Bearer $SUPPORT_MAIL_SECRET`.

Inbound email is **not** wired: a reply by email does not reach the thread. The
email tells the customer to reply in the portal.

## Tests

- `apps/web/tests/support-tickets.test.mjs` — 46 tests: reference format, message
  and subject limits, status rules, unread rule, inbox row, counts, the email
  renderer/queue/retry paths (including "no key = nothing lost", a send that
  throws and a two-drain race), the five reply delivery states over the real
  reply path (`sent`, `queued`, `failed`, `not_configured`, `no_address`,
  including "no address writes nothing"), consent as the actual tick, plain
  customer error text, an explicit desk reopen recorded as `reopened`, the
  newest-turn thread read and its truncation flag, the constant-size daily
  reply count, and the endpoints: firm scoping, another firm's ticket is `404`,
  desk scope and desk actions refused for a customer, a reply stored as a
  customer turn and re-opening the thread, a note kept internal and never
  emailed, and one retry on a reference collision.
- `apps/web/tests/support-ui.test.mjs` — 7 tests: the truncation rule, Enter vs
  Shift+Enter vs an IME, a dropped connection read as one sentence, history in
  words, delivery honesty, and two source guards (the customer screen filters
  internal turns and never asks for desk scope; the desk screen posts the fields
  the backend reads).
- `supabase/tests/support_tickets.sql` — grants revoked for customer roles,
  defaults, the reference format, subject and body limits, the internal-note
  constraint, status/timestamp consistency, the outbox recipient and `sent_at`
  rules, the one-ticket-per-request index, a two-firm view check, the inbox view
  picking the newest public message, and a reference-derived-from-request-id
  invariant for the backfill. Needs a database (Docker) to run; it was not
  executed on this machine.
- `apps/engine/tests/test_support_remote.py` — 14 tests, including each refusal
  reason (daily limit, server error, signed out) reaching the customer as itself.
- `apps/ui/tests/support-bot.test.js` — the escalation card: an unticked box
  sends nothing, a refusal re-enables Send, a hung send times out, and a
  reference is shown only when the server gave one.

## What still needs Ben

1. **Deploy** the migration (`supabase db push`) and the three functions
   (`support-tickets`, `support-ticket`, `support-mail`).
2. **Resend**: create the account, verify the sending domain, set the four
   `SUPPORT_*`/`RESEND_*` secrets, then call `support-mail` once to drain the
   backlog.
3. **Cron** for `support-mail` (5 minutes) with `SUPPORT_MAIL_SECRET`.
4. **Click-through**: the two customer screens are confirmable only on your PC —
   open a request from a test firm, answer it as an operator in `/ops`, check the
   customer's unread badge and the email.
5. Decide whether `/ops` should keep its own shell or fold into `/admin`.
