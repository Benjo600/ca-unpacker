-- Support chat backend: real tickets from the in-app assistant, and usage
-- limits for the optional AI helper. Created 4 Dec 2026.
--
-- Both tables are written only by the support-bot / support-request Edge
-- Functions with the service role, so there are no insert policies for the
-- anon key. A customer may read back their own tickets so the app can confirm
-- what was sent; admins reach everything with the service role. Nothing else
-- is selectable.

create table public.support_requests (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  email text not null default '',
  topic text not null default '',
  summary text not null,
  transcript jsonb not null default '[]'::jsonb,
  day text not null,
  status text not null default 'open',
  created_at timestamptz not null default now()
);

create index support_requests_user_day_idx on public.support_requests (user_id, day);
create index support_requests_status_idx on public.support_requests (status, created_at);

create table public.support_bot_log (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references public.profiles(id) on delete cascade,
  org_id uuid not null references public.organizations(id) on delete cascade,
  month text not null,
  day text not null,
  question_chars integer not null default 0,
  answered_by text not null default '',
  created_at timestamptz not null default now()
);

create index support_bot_log_user_day_idx on public.support_bot_log (user_id, day);
create index support_bot_log_org_day_idx on public.support_bot_log (org_id, day);
create index support_bot_log_user_month_idx on public.support_bot_log (user_id, month);
create index support_bot_log_org_month_idx on public.support_bot_log (org_id, month);

alter table public.support_requests enable row level security;
alter table public.support_bot_log enable row level security;

create policy "support_requests_select_own" on public.support_requests
  for select using (user_id = auth.uid());

create policy "support_bot_log_select_own" on public.support_bot_log
  for select using (user_id = auth.uid());
