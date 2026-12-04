-- Intentionally no automatic grants and no email-based fallback.
create table public.admin_account_grants (
  user_id uuid primary key references auth.users(id) on delete cascade,
  granted_at timestamptz not null default now()
);
alter table public.admin_account_grants enable row level security;
revoke all on public.admin_account_grants from public, anon, authenticated, service_role;
grant select on public.admin_account_grants to service_role;
