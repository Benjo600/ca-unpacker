-- This table is accessible only through the service role. Admin edge functions
-- authenticate the actor before accessing it; customers cannot read or write it.
create table public.admin_plan_history (
  id uuid primary key default gen_random_uuid(),
  -- Keep the audit identifier even if a firm is deleted later.
  org_id uuid not null,
  previous_plan public.plan_type not null,
  new_plan public.plan_type not null,
  actor_id uuid not null,
  actor_email text not null,
  created_at timestamptz not null default now(),
  check (previous_plan <> new_plan)
);

create index admin_plan_history_org_time_idx
  on public.admin_plan_history (org_id, created_at desc, id desc);
create index devices_org_last_seen_idx
  on public.devices (org_id, last_seen_at desc, id desc);

alter table public.admin_plan_history enable row level security;
revoke all on table public.admin_plan_history from public, anon, authenticated, service_role;
grant select, insert on table public.admin_plan_history to service_role;

-- The row lock serializes plan updates. The plan and audit record either both
-- commit or both roll back. This is SECURITY INVOKER, not an escalation path.
create function public.admin_change_org_plan(
  p_org_id uuid,
  p_plan public.plan_type,
  p_actor_id uuid,
  p_actor_email text,
  p_expected_plan public.plan_type default null
)
returns public.plan_type
language plpgsql
set search_path = ''
as $$
declare
  old_plan public.plan_type;
begin
  if p_plan is null or p_actor_id is null or nullif(btrim(p_actor_email), '') is null then
    raise exception 'Plan and audit actor are required' using errcode = '22004';
  end if;
  select o.plan into old_plan from public.organizations as o
    where o.id = p_org_id for update;
  if not found then
    raise exception 'Firm not found' using errcode = 'P0002';
  end if;
  if p_expected_plan is not null and old_plan <> p_expected_plan then
    raise exception 'Plan changed since the page loaded' using errcode = '40001';
  end if;
  if old_plan <> p_plan then
    update public.organizations set plan = p_plan, updated_at = now()
      where id = p_org_id;
    insert into public.admin_plan_history (org_id, previous_plan, new_plan, actor_id, actor_email)
      values (p_org_id, old_plan, p_plan, p_actor_id, p_actor_email);
  end if;
  return p_plan;
end;
$$;

revoke all on function public.admin_change_org_plan(uuid, public.plan_type, uuid, text, public.plan_type)
  from public, anon, authenticated;
grant execute on function public.admin_change_org_plan(uuid, public.plan_type, uuid, text, public.plan_type)
  to service_role;
