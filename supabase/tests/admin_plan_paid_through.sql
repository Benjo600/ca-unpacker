-- Run against an isolated database after migrations; fixtures are rolled back.
begin;
insert into public.organizations (id, name)
  values ('00000000-0000-4000-8000-000000000081', 'Expiry test firm'),
         ('00000000-0000-4000-8000-000000000082', 'Other firm');
do $$
declare
  rpc text := 'public.admin_set_plan_paid_through(uuid,date,date,uuid)';
begin
  if has_function_privilege('authenticated', rpc, 'EXECUTE')
    or has_function_privilege('anon', rpc, 'EXECUTE')
    or has_table_privilege('authenticated', 'public.admin_plan_date_history', 'SELECT')
    or has_table_privilege('service_role', 'public.admin_plan_date_history', 'UPDATE')
    or not has_function_privilege('service_role', rpc, 'EXECUTE') then
    raise exception 'Unexpected plan date grants';
  end if;
end;
$$;
set local role service_role;
do $$
declare
  firm uuid := '00000000-0000-4000-8000-000000000081';
  other_firm uuid := '00000000-0000-4000-8000-000000000082';
  actor uuid := '00000000-0000-4000-8000-000000000083';
begin
  perform public.admin_set_plan_paid_through(firm, date '2026-12-31', null, actor);
  perform public.admin_set_plan_paid_through(firm, date '2026-12-31', date '2026-12-31', actor);
  begin
    perform public.admin_set_plan_paid_through(firm, date '2027-01-31', null, actor);
    raise exception 'Stale date update was accepted';
  exception when serialization_failure then
    null;
  end;
  if (select plan_paid_through from public.organizations where id = firm) is distinct from date '2026-12-31'
    or (select plan_paid_through from public.organizations where id = other_firm) is not null
    or not exists (select 1 from public.admin_plan_date_history
      where org_id = firm and actor_id = actor and previous_paid_through is null
        and new_paid_through = date '2026-12-31') then
    raise exception 'Plan date change was not isolated and audited';
  end if;
  perform public.admin_set_plan_paid_through(firm, null, date '2026-12-31', actor);
  if (select plan_paid_through from public.organizations where id = firm) is not null
    or (select count(*) from public.admin_plan_date_history where org_id = firm) <> 2 then
    raise exception 'Plan date clear failed or audit history was duplicated';
  end if;
end;
$$;
rollback;
