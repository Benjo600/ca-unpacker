-- Synthetic fixtures only. Run on a disposable test database after migrations.
begin;

insert into auth.users(id, email) values
 ('00000000-0000-4000-8000-000000000091', 'quota-test@example.test'),
 ('00000000-0000-4000-8000-000000000092', 'other-test@example.test');

do $$
declare
  rpc text := 'public.record_org_usage(uuid,integer,uuid)';
  actor uuid := '00000000-0000-4000-8000-000000000091';
  other_actor uuid := '00000000-0000-4000-8000-000000000092';
  event uuid := '00000000-0000-4000-8000-000000000093';
  workspace uuid;
  answer record;
begin
  if has_function_privilege('anon', rpc, 'execute')
    or has_function_privilege('authenticated', rpc, 'execute')
    or not has_function_privilege('service_role', rpc, 'execute')
    or has_table_privilege('authenticated', 'public.devices', 'insert')
    or has_table_privilege('authenticated', 'public.usage_receipts', 'select') then
    raise exception 'Usage or device privileges are not isolated';
  end if;

  select * into answer from public.record_org_usage(actor, 60, event);
  if answer.outcome <> 'ok' or answer.files_used <> 60 then
    raise exception 'Usage was not recorded';
  end if;
  select * into answer from public.record_org_usage(actor, 60, event);
  if answer.outcome <> 'ok' or answer.files_used <> 60 then
    raise exception 'Duplicate usage was counted';
  end if;
  select * into answer from public.record_org_usage(actor, 25, event);
  if answer.outcome <> 'operation_conflict' then raise exception 'Inconsistent retry was accepted'; end if;
  select * into answer from public.record_org_usage(actor, 50);
  if answer.outcome <> 'quota_exceeded' or answer.files_used <> 60 then
    raise exception 'Plan limit was missed';
  end if;
  select * into answer from public.record_org_usage(other_actor, 50, event);
  if answer.outcome <> 'ok' or answer.files_used <> 50 then
    raise exception 'Independent organizations shared usage';
  end if;

  select org_id into workspace from public.profiles where id = actor;
  update public.organizations set plan = 'suspended' where id = workspace;
  select * into answer from public.record_org_usage(actor, 1);
  if answer.outcome <> 'suspended' then raise exception 'Suspended account wrote usage'; end if;
end;
$$;

rollback;
