-- Optional and notification-only. Existing organizations keep their current access.
alter table public.organizations add column plan_paid_through date
  check (plan_paid_through between date '2000-01-01' and date '9999-12-31');

create table public.admin_plan_date_history (
  id uuid primary key default gen_random_uuid(),
  org_id uuid not null,
  previous_paid_through date,
  new_paid_through date,
  actor_id uuid not null,
  created_at timestamptz not null default now(),
  check (previous_paid_through is distinct from new_paid_through)
);
alter table public.admin_plan_date_history enable row level security;
revoke all on table public.admin_plan_date_history from public, anon, authenticated, service_role;
grant select, insert on table public.admin_plan_date_history to service_role;

create function public.admin_set_plan_paid_through(
  p_org_id uuid, p_paid_through date, p_expected_paid_through date, p_actor_id uuid
)
returns date
language plpgsql
set search_path = ''
as $$
declare
  old_date date;
begin
  if p_actor_id is null then
    raise exception 'Audit actor required' using errcode = '22004';
  end if;
  select o.plan_paid_through into old_date
    from public.organizations as o where o.id = p_org_id for update;
  if not found then
    raise exception 'Firm not found' using errcode = 'P0002';
  end if;
  if old_date is distinct from p_expected_paid_through then
    raise exception 'Paid-through date changed' using errcode = '40001';
  end if;
  if old_date is distinct from p_paid_through then
    update public.organizations set plan_paid_through = p_paid_through, updated_at = now()
      where id = p_org_id;
    insert into public.admin_plan_date_history (org_id, previous_paid_through, new_paid_through, actor_id)
      values (p_org_id, old_date, p_paid_through, p_actor_id);
  end if;
  return p_paid_through;
end;
$$;
revoke all on function public.admin_set_plan_paid_through(uuid, date, date, uuid)
  from public, anon, authenticated;
grant execute on function public.admin_set_plan_paid_through(uuid, date, date, uuid)
  to service_role;
