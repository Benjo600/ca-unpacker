-- Keep existing callers compatible while preventing delayed batches from being billed in a different UTC month.
drop function public.record_org_usage(uuid, integer, uuid);
create function public.record_org_usage(
  actor uuid, delta integer, operation_id uuid default null, expected_month text default null
) returns table(outcome text, files_used integer, file_limit integer, plan text)
language plpgsql security invoker set search_path = ''
as $$
declare
  org uuid;
  current_plan public.plan_type;
  period_month text := to_char(statement_timestamp() at time zone 'UTC', 'YYYY-MM');
  used integer;
  lim integer;
  receipt public.usage_receipts%rowtype;
begin
  if delta is null or delta not between 1 and 400 then
    raise exception 'Invalid usage count' using errcode = '22023';
  end if;

  -- Derive the organization from the authenticated subject supplied by the
  -- service, then serialize against other devices and plan changes.
  select p.org_id into org from public.profiles p where p.id = actor for share;
  if not found then
    return query select 'not_found'::text, 0, null::integer, null::text;
    return;
  end if;
  select o.plan into current_plan from public.organizations o where o.id = org for update;
  if not found then
    return query select 'not_found'::text, 0, null::integer, null::text;
    return;
  end if;
  if current_plan = 'suspended' then
    return query select 'suspended'::text, 0, 0, current_plan::text;
    return;
  end if;
  lim := case current_plan when 'starter' then 100 else null end;

  select m.files_processed into used
  from public.usage_monthly m where m.org_id = org and m.month = period_month;
  used := coalesce(used, 0);

  if operation_id is not null then
    select r.* into receipt from public.usage_receipts r
      where r.user_id = actor and r.operation_id = record_org_usage.operation_id;
    if found then
      if receipt.org_id <> org or receipt.files_processed <> delta then
        return query select 'operation_conflict'::text, used, lim, current_plan::text;
      else
        return query select 'ok'::text, used, lim, current_plan::text;
      end if;
      return;
    end if;
  end if;
  if expected_month is not null and expected_month <> period_month then
    return query select 'month_changed'::text, used, lim, current_plan::text;
    return;
  end if;
  if (lim is not null and used::bigint + delta > lim)
    or used::bigint + delta > 2147483647 then
    return query select 'quota_exceeded'::text, used, lim, current_plan::text;
    return;
  end if;

  insert into public.usage_monthly as m (org_id, month, files_processed, updated_at)
    values (org, period_month, delta, statement_timestamp())
    on conflict (org_id, month) do update
    set files_processed = m.files_processed + excluded.files_processed,
        updated_at = excluded.updated_at
    returning m.files_processed into used;
  if operation_id is not null then
    insert into public.usage_receipts (user_id, operation_id, org_id, month, files_processed)
      values (actor, operation_id, org, period_month, delta);
  end if;
  return query select 'ok'::text, used, lim, current_plan::text;
end;
$$;

revoke all on function public.record_org_usage(uuid, integer, uuid, text) from public, anon, authenticated;
grant execute on function public.record_org_usage(uuid, integer, uuid, text) to service_role;
