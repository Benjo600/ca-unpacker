-- Customer support tickets: one thread per request, owned by the firm.
--
-- A ticket belongs to an organisation, not to a person: any signed-in user of
-- that firm may read the thread and reply, which matches how billing, quotas
-- and devices already work. Internal notes exist on the same thread but are
-- never returned to a customer by the Edge Functions.
--
-- Every row here is written and read by the support-tickets / support-ticket
-- Edge Functions with the service role. There are deliberately NO policies and
-- NO grants for `anon` or `authenticated`: the browser cannot touch these
-- tables directly, so a missing function check cannot leak another firm's
-- ticket. `support_requests` (the desktop intake record) keeps its own
-- read-own policy and is untouched.
--
-- Created 7 Dec 2026.

create table public.support_tickets (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null references public.organizations(id) on delete cascade,
  -- A ticket outlives the person who opened it: the firm owns the thread.
  created_by uuid references public.profiles(id) on delete set null,
  -- The handle the customer quotes. `ticketReference` in
  -- supabase/functions/_shared/tickets.ts produces exactly this shape, so the
  -- format is enforced here rather than trusted to every caller.
  reference text not null unique check (reference ~ '^SR-[0-9A-F]{8}$'),
  -- The Edge Functions refuse outside 4..120; the floor is 1 here so a legacy
  -- desktop topic (which can be a word or two) still fits.
  subject text not null check (char_length(subject) between 1 and 120),
  category text not null default 'question'
    check (category in ('question', 'bug', 'billing', 'documents', 'account', 'other')),
  status text not null default 'open'
    check (status in ('open', 'waiting_on_customer', 'resolved', 'closed')),
  priority text not null default 'normal'
    check (priority in ('low', 'normal', 'high', 'urgent')),
  source text not null default 'web'
    check (source in ('web', 'desktop', 'email', 'operator')),
  app_version text not null default '',
  page_url text not null default '',
  legacy_request_id uuid references public.support_requests(id) on delete set null,
  assigned_email text not null default '',
  -- Every ticket starts with the customer's own words, so the desk always has
  -- something to read as unread; `isUnread` compares these to the cursors.
  last_customer_at timestamptz not null default now(),
  last_agent_at timestamptz,
  -- The firm side and the desk side each have one read cursor, because the
  -- conversation is shared by the whole firm rather than by one person.
  org_read_at timestamptz not null default now(),
  desk_read_at timestamptz,
  resolved_at timestamptz,
  closed_at timestamptz,
  created_at timestamptz not null default now(),
  -- Written by the Edge Functions on every mutation. Reading a thread moves a
  -- read cursor only and deliberately leaves this alone, so opening a ticket
  -- does not reorder the queue.
  updated_at timestamptz not null default now(),
  -- The forward half of the status/timestamp rule: a closed or resolved ticket
  -- must say when. The reverse is not enforced because a public desk reply
  -- moves a resolved ticket to `waiting_on_customer` and leaves the old
  -- timestamp behind (a quirk of support-ticket/index.ts, not of this table).
  constraint support_tickets_closed_at_required
    check (status <> 'closed' or closed_at is not null),
  constraint support_tickets_resolved_at_required
    check (status <> 'resolved' or resolved_at is not null)
);

create index support_tickets_org_idx on public.support_tickets (org_id, updated_at desc);
create index support_tickets_status_idx on public.support_tickets (status, updated_at desc);
-- The desk lists every firm's queue newest first with no status filter, which
-- neither index above can order, so it needs its own.
create index support_tickets_updated_idx on public.support_tickets (updated_at desc);
create index support_tickets_desk_idx on public.support_tickets (status, priority, updated_at desc);
-- One ticket per desktop request, enforced rather than assumed: the backfill
-- and `openTicketForRequest` both key on this column, and a duplicate would
-- fan the thread out into two tickets with one customer.
create unique index support_tickets_legacy_idx
  on public.support_tickets (legacy_request_id)
  where legacy_request_id is not null;

create table public.support_ticket_messages (
  id uuid primary key default gen_random_uuid(),
  ticket_id uuid not null references public.support_tickets(id) on delete cascade,
  author_role text not null check (author_role in ('customer', 'agent', 'system')),
  author_id uuid references public.profiles(id) on delete set null,
  author_email text not null default '',
  body text not null check (length(body) between 1 and 8000),
  internal boolean not null default false,
  via text not null default 'web' check (via in ('web', 'desktop', 'email', 'system')),
  created_at timestamptz not null default now(),
  -- A note is for the desk only; a customer turn is always a real reply.
  constraint support_ticket_messages_internal_role
    check (not internal or author_role in ('agent', 'system'))
);

create index support_ticket_messages_ticket_idx
  on public.support_ticket_messages (ticket_id, created_at);

create table public.support_ticket_events (
  id bigserial primary key,
  ticket_id uuid not null references public.support_tickets(id) on delete cascade,
  actor_email text not null default '',
  role text not null default 'agent' check (role in ('customer', 'agent', 'system')),
  kind text not null
    check (kind in ('created', 'status', 'priority', 'assignee', 'note', 'reopened', 'closed')),
  from_value text not null default '',
  to_value text not null default '',
  created_at timestamptz not null default now()
);

create index support_ticket_events_ticket_idx
  on public.support_ticket_events (ticket_id, created_at);

-- Outbound email lives in a table, not in a fire-and-forget fetch: a send that
-- fails (or has no provider key yet) stays here, visible, and is retried by the
-- next support call or by the support-mail function on a schedule.
create table public.support_email_outbox (
  id bigserial primary key,
  ticket_id uuid references public.support_tickets(id) on delete cascade,
  message_id uuid references public.support_ticket_messages(id) on delete cascade,
  kind text not null check (kind in ('new_ticket', 'customer_reply', 'agent_reply')),
  -- A row with no recipient would drain into nothing, so the documented rule
  -- ("no address writes nothing") is enforced here too.
  to_email text not null check (char_length(btrim(to_email)) > 0),
  subject text not null,
  body text not null,
  status text not null default 'pending'
    check (status in ('pending', 'sent', 'failed', 'skipped')),
  attempts integer not null default 0,
  last_error text not null default '',
  sent_at timestamptz,
  created_at timestamptz not null default now(),
  constraint support_email_outbox_sent_at_required
    check (status <> 'sent' or sent_at is not null)
);

create index support_email_outbox_pending_idx
  on public.support_email_outbox (status, created_at);

-- One row per ticket with the newest public message attached, so the inbox is a
-- single query. The unread decision is NOT computed here: the view passes the
-- raw timestamps through and tickets.ts applies the rule, so there is exactly
-- one definition of "unread" in the codebase.
create view public.support_ticket_inbox as
select
  t.*,
  o.name as org_name,
  newest.body as last_body,
  newest.created_at as last_message_at,
  newest.author_role as last_author_role
from public.support_tickets t
join public.organizations o on o.id = t.org_id
left join lateral (
  select m.body, m.created_at, m.author_role
  from public.support_ticket_messages m
  where m.ticket_id = t.id and m.internal = false
  order by m.created_at desc
  limit 1
) newest on true;

-- On PostgreSQL 15+ the view runs with the caller's rights, so a later
-- mistaken `grant select on support_ticket_inbox to authenticated` fails closed
-- (the tables have RLS and no policies) instead of handing that role every
-- firm's queue through the view owner. Guarded so an older server still runs
-- the rest of the migration.
do $$
begin
  if current_setting('server_version_num')::integer >= 150000 then
    execute 'alter view public.support_ticket_inbox set (security_invoker = on)';
  end if;
end;
$$;

revoke all on public.support_ticket_inbox from public, anon, authenticated;
grant select on public.support_ticket_inbox to service_role;

alter table public.support_tickets enable row level security;
alter table public.support_ticket_messages enable row level security;
alter table public.support_ticket_events enable row level security;
alter table public.support_email_outbox enable row level security;

revoke all on public.support_tickets from public, anon, authenticated;
revoke all on public.support_ticket_messages from public, anon, authenticated;
revoke all on public.support_ticket_events from public, anon, authenticated;
revoke all on public.support_email_outbox from public, anon, authenticated;
revoke all on sequence public.support_ticket_events_id_seq from public, anon, authenticated;
revoke all on sequence public.support_email_outbox_id_seq from public, anon, authenticated;

grant all on public.support_tickets to service_role;
grant all on public.support_ticket_messages to service_role;
grant all on public.support_ticket_events to service_role;
grant all on public.support_email_outbox to service_role;
grant all on sequence public.support_ticket_events_id_seq to service_role;
grant all on sequence public.support_email_outbox_id_seq to service_role;

-- Bring the requests already filed from the desktop assistant into the queue so
-- nothing a customer sent is invisible.
--
-- The reference is derived from the REQUEST id with the same rule as
-- `ticketReference` in supabase/functions/_shared/tickets.ts, which is what the
-- customer was shown when they filed it (support-request/index.ts). Deriving it
-- from a fresh ticket id instead would hand every migrated request a number the
-- customer never saw, so their quoted SR- would search to nothing.
--
-- `support_tickets.org_id` is not null, so a request that cannot be attributed
-- to a firm cannot become a firm-owned ticket. The author's profile row is a
-- cascading foreign key from support_requests.user_id, so this drops nothing
-- today; the left join plus the explicit `org_id is not null` states that rule
-- instead of hiding it inside an inner join.
insert into public.support_tickets (
  id, org_id, created_by, reference, subject, category, status, source,
  legacy_request_id, last_customer_at, org_read_at, desk_read_at,
  created_at, updated_at
)
select
  gen_random_uuid(),
  p.org_id,
  r.user_id,
  'SR-' || upper(substr(replace(r.id::text, '-', ''), 1, 8)),
  -- The same preference order as `buildSubject`: the topic, else the request
  -- itself, else a plain fallback. A queue of identical "Support request" rows
  -- is no help to the desk.
  left(
    coalesce(
      nullif(btrim(regexp_replace(r.topic, '\s+', ' ', 'g')), ''),
      nullif(left(btrim(regexp_replace(r.summary, '\s+', ' ', 'g')), 120), ''),
      'Support request'
    ),
    120
  ),
  'other',
  'open',
  'desktop',
  r.id,
  r.created_at,
  r.created_at,
  null,
  r.created_at,
  r.created_at
from public.support_requests r
left join public.profiles p on p.id = r.user_id
where p.org_id is not null
  -- Re-running must not open a second ticket for a request that already has
  -- one, whether this migration or `openTicketForRequest` created it.
  and not exists (
    select 1 from public.support_tickets t where t.legacy_request_id = r.id
  )
on conflict (reference) do nothing;

-- The customer's own words become the first turn of the thread. author_email is
-- carried over so the desk can still reply by email if the profile is later
-- deleted (support-ticket falls back to this address).
insert into public.support_ticket_messages (
  ticket_id, author_role, author_id, author_email, body, internal, via, created_at
)
select
  t.id,
  'customer',
  t.created_by,
  r.email,
  left(r.summary, 8000),
  false,
  'desktop',
  r.created_at
from public.support_requests r
join public.support_tickets t on t.legacy_request_id = r.id
where coalesce(btrim(r.summary), '') <> ''
  -- Only for a thread that does not already carry the request as its first turn.
  and not exists (
    select 1 from public.support_ticket_messages m
    where m.ticket_id = t.id and m.author_role = 'customer'
  );

-- The assistant's side of that conversation is context for the desk, so it is
-- kept as an internal note rather than shown back to the customer as an agent.
-- A note is written only when there is transcript text to keep: a header with
-- nothing under it is noise in the thread, and the body check (1..8000) is then
-- satisfied by real content rather than by the header alone.
insert into public.support_ticket_messages (
  ticket_id, author_role, body, internal, via, created_at
)
select
  t.id,
  'system',
  left(
    'Assistant transcript when the request was filed:'
      || E'\n\n'
      || transcript.text,
    8000
  ),
  true,
  'system',
  r.created_at
from public.support_requests r
join public.support_tickets t on t.legacy_request_id = r.id
cross join lateral (
  select string_agg(
    case when item.value ->> 'role' = 'assistant' then 'Assistant: ' else 'Customer: ' end
      || coalesce(item.value ->> 'text', ''),
    E'\n'
  ) as text
  from jsonb_array_elements(
    case when jsonb_typeof(r.transcript) = 'array' then r.transcript else '[]'::jsonb end
  ) as item(value)
) transcript
where coalesce(regexp_replace(transcript.text, '\s+', '', 'g'), '') <> ''
  and not exists (
    select 1 from public.support_ticket_messages m
    where m.ticket_id = t.id and m.internal
  );

insert into public.support_ticket_events (ticket_id, actor_email, role, kind, to_value, created_at)
select t.id, r.email, 'system', 'created', 'desktop', t.created_at
from public.support_tickets t
join public.support_requests r on r.id = t.legacy_request_id
where not exists (
  select 1 from public.support_ticket_events e
  where e.ticket_id = t.id and e.kind = 'created'
);

