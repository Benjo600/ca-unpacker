-- Synthetic fixtures only. Run on a disposable test database after migrations.
begin;

insert into auth.users(id, email) values
 ('00000000-0000-4000-8000-000000000091', 'quota-test@example.test'),
 ('00000000-0000-4000-8000-000000000092', 'other-test@example.test');

do $$
declare
  rpc text := 'public.record_org_usage(uuid,integer,uuid,text)';
  actor uuid := '00000000-0000-4000-8000-000000000091';
  other_actor uuid := '00000000-0000-4000-8000-000000000092';
  event uuid := '00000000-0000-4000-8000-000000000093';
  committed_last_month uuid := '00000000-0000-4000-8000-000000000094';
  unseen_last_month uuid := '00000000-0000-4000-8000-000000000095';
  utc_now timestamp := statement_timestamp() at time zone 'UTC';
  this_month text := to_char(utc_now, 'YYYY-MM');
  last_month text := to_char(date_trunc('month', utc_now) - interval '1 month', 'YYYY-MM');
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

  -- Recreate a committed prior-month receipt and use a different, unseen
  -- event for that month. No database clock changes or backdated RPC writes.
  select org_id into workspace from public.profiles where id = actor;
  insert into public.usage_monthly (org_id, month, files_processed)
    values (workspace, last_month, 5);
  insert into public.usage_receipts (user_id, operation_id, org_id, month, files_processed)
    values (actor, committed_last_month, workspace, last_month, 5);

  select * into answer from public.record_org_usage(actor, 5, committed_last_month, last_month);
  if answer.outcome is distinct from 'ok' or answer.files_used is distinct from 0 then
    raise exception 'An already committed prior-month retry did not return the current balance';
  end if;
  select * into answer from public.record_org_usage(actor, 3, unseen_last_month, last_month);
  if answer.outcome is distinct from 'month_changed' or answer.files_used is distinct from 0 then
    raise exception 'An unrecorded prior-month batch was not held';
  end if;
  if (select files_processed from public.usage_monthly where org_id = workspace and month = last_month)
      is distinct from 5
    or exists (select 1 from public.usage_monthly where org_id = workspace and month = this_month)
    or (select count(*) from public.usage_receipts where user_id = actor) <> 1
    or not exists (select 1 from public.usage_receipts
      where user_id = actor and operation_id = committed_last_month and month = last_month
        and org_id = workspace and files_processed = 5) then
    raise exception 'A prior-month retry moved, changed, or created a charge';
  end if;

  select * into answer from public.record_org_usage(actor, 60, event, this_month);
  if answer.outcome <> 'ok' or answer.files_used <> 60 then
    raise exception 'Usage was not recorded';
  end if;
  select * into answer from public.record_org_usage(actor, 60, event, this_month);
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

  update public.organizations set plan = 'suspended' where id = workspace;
  select * into answer from public.record_org_usage(actor, 1);
  if answer.outcome <> 'suspended' then raise exception 'Suspended account wrote usage'; end if;
end;
$$;

rollback;
