# Support tickets — the web support desk

**Status:** built 7 Dec 2026, on branch `feat/support-tickets`. Not deployed, not
merged, not clicked through by Ben yet.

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

## Endpoints

| Function | Method | Purpose |
|---|---|---|
| `support-tickets` | `GET ?scope=org\|desk&status=&assigned=me\|none&q=&limit=` | the queue |
| `support-tickets` | `POST {subject, body, category, consent, page_url?, app_version?}` | file a request (10 per firm per day) |
| `support-ticket` | `GET ?id=&scope=` | one thread; marks it read for the caller's side |
| `support-ticket` | `POST {id, action, …}` | `reply`, `note`, `close`, `reopen`, `status`, `priority`, `assign` |
| `support-mail` | `POST` | drain the email backlog (cron, or an operator) |

Limits: subject 4–120 characters, message 10–8000, control characters refused,
60 customer messages per firm per day.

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

- `apps/web/tests/support-tickets.test.mjs` — 26 tests: reference format, message
  and subject limits, status rules, unread rule, inbox row, counts, the email
  renderer/queue/retry paths (including "no key = nothing lost"), the four reply
  delivery states over the real reply path (`sent`, `failed`, `not_configured`,
  `no_address`, including "no address writes nothing"), consent as the actual
  tick, plain customer error text, an explicit desk reopen recorded as
  `reopened`, and the endpoints: firm scoping, another
  firm's ticket is `404`, desk scope and desk actions refused for a customer, a
  reply stored as a customer turn and re-opening the thread, a note kept
  internal and never emailed.
- `supabase/tests/support_tickets.sql` — grants revoked for customer roles,
  defaults, unique reference, the internal-note constraint, empty body refused,
  the inbox view picking the newest public message. Needs a database (Docker) to
  run; it was not executed on this machine.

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
