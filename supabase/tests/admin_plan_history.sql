-- Run against a fresh local/test database after migrations. Rolls back fixtures.
begin;

insert into public.organizations (id, name)
  values ('00000000-0000-4000-8000-000000000001', 'Test firm'),
         ('00000000-0000-4000-8000-000000000002', 'Other firm');

do $$
declare
  rpc text := 'public.admin_change_org_plan(uuid,public.plan_type,uuid,text,public.plan_type)';
begin
  if has_function_privilege('authenticated', rpc, 'EXECUTE')
    or has_function_privilege('anon', rpc, 'EXECUTE') then
    raise exception 'Non-service role can execute admin plan change';
  end if;
  if has_table_privilege('authenticated', 'public.admin_plan_history', 'SELECT')
    or has_table_privilege('anon', 'public.admin_plan_history', 'INSERT')
    or has_table_privilege('service_role', 'public.admin_plan_history', 'UPDATE')
    or not has_function_privilege('service_role', rpc, 'EXECUTE') then
    raise exception 'Plan history grants are unsafe';
  end if;
end;
$$;

set local role service_role;
do $$
declare
  firm uuid := '00000000-0000-4000-8000-000000000001';
  other_firm uuid := '00000000-0000-4000-8000-000000000002';
  actor uuid := '00000000-0000-4000-8000-000000000003';
begin
  perform public.admin_change_org_plan(firm, 'pro', actor, 'ops@example.test', 'starter');
  if not exists (select 1 from public.admin_plan_history
    where org_id = firm and previous_plan = 'starter' and new_plan = 'pro'
      and actor_id = actor and actor_email = 'ops@example.test') then
    raise exception 'Plan change was not audited';
  end if;
  perform public.admin_change_org_plan(firm, 'pro', actor, 'ops@example.test', 'pro');
  begin
    perform public.admin_change_org_plan(firm, 'suspended', actor, 'ops@example.test', 'starter');
    raise exception 'Stale plan update was accepted';
  exception when serialization_failure then
    null;
  end;
  begin
    perform public.admin_change_org_plan(firm, 'suspended', actor, '', 'pro');
    raise exception 'Unaudited plan change was accepted';
  exception when null_value_not_allowed then
    null;
  end;
  if (select plan from public.organizations where id = firm) <> 'pro'
    or (select plan from public.organizations where id = other_firm) <> 'starter'
    or (select count(*) from public.admin_plan_history where org_id = firm) <> 1 then
    raise exception 'Plan change was not isolated or history was duplicated';
  end if;
end;
$$;

rollback;
