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
  created_by uuid references public.profiles(id) on delete set null,
  reference text not null unique,
  subject text not null,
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
  last_customer_at timestamptz,
  last_agent_at timestamptz,
  -- The firm side and the desk side each have one read cursor, because the
  -- conversation is shared by the whole firm rather than by one person.
  org_read_at timestamptz not null default now(),
  desk_read_at timestamptz,
  resolved_at timestamptz,
  closed_at timestamptz,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index support_tickets_org_idx on public.support_tickets (org_id, updated_at desc);
create index support_tickets_status_idx on public.support_tickets (status, updated_at desc);
create index support_tickets_desk_idx on public.support_tickets (status, priority, updated_at desc);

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
  to_email text not null,
  subject text not null,
  body text not null,
  status text not null default 'pending'
    check (status in ('pending', 'sent', 'failed', 'skipped')),
  attempts integer not null default 0,
  last_error text not null default '',
  sent_at timestamptz,
  created_at timestamptz not null default now()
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
-- nothing a customer sent is invisible. The reference keeps the SR- form the
-- customer was shown when they filed it.
with legacy as (
  select
    r.id as request_id,
    r.user_id,
    r.topic,
    r.summary,
    r.transcript,
    r.created_at,
    gen_random_uuid() as ticket_id,
    p.org_id
  from public.support_requests r
  join public.profiles p on p.id = r.user_id
)
insert into public.support_tickets (
  id, org_id, created_by, reference, subject, category, status, source,
  legacy_request_id, last_customer_at, org_read_at, desk_read_at,
  created_at, updated_at
)
select
  ticket_id,
  org_id,
  user_id,
  'SR-' || upper(substr(replace(ticket_id::text, '-', ''), 1, 8)),
  left(coalesce(nullif(btrim(topic), ''), 'Support request'), 120),
  'other',
  'open',
  'desktop',
  request_id,
  created_at,
  created_at,
  null,
  created_at,
  created_at
from legacy
on conflict (reference) do nothing;

-- The customer's own words become the first turn of the thread.
insert into public.support_ticket_messages (
  ticket_id, author_role, author_id, body, internal, via, created_at
)
select
  t.id,
  'customer',
  t.created_by,
  left(r.summary, 8000),
  false,
  'desktop',
  r.created_at
from public.support_requests r
join public.support_tickets t on t.legacy_request_id = r.id
where btrim(r.summary) <> '';

-- The assistant's side of that conversation is context for the desk, so it is
-- kept as an internal note rather than shown back to the customer as an agent.
insert into public.support_ticket_messages (
  ticket_id, author_role, body, internal, via, created_at
)
select
  t.id,
  'system',
  left(
    'Assistant transcript when the request was filed:'
      || E'\n\n'
      || coalesce(
        (
          select string_agg(
            case when item.value ->> 'role' = 'assistant' then 'Assistant: ' else 'Customer: ' end
              || coalesce(item.value ->> 'text', ''),
            E'\n'
          )
          from jsonb_array_elements(r.transcript) as item(value)
        ),
        ''
      ),
    8000
  ),
  true,
  'system',
  r.created_at
from public.support_requests r
join public.support_tickets t on t.legacy_request_id = r.id
where jsonb_typeof(r.transcript) = 'array'
  and jsonb_array_length(r.transcript) > 0;

insert into public.support_ticket_events (ticket_id, role, kind, to_value, created_at)
select t.id, 'system', 'created', 'desktop', t.created_at
from public.support_tickets t
where t.legacy_request_id is not null;
