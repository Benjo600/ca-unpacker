-- Isolated synthetic fixtures only; rolled back.
begin;
insert into public.organizations (id, name) values
 ('00000000-0000-4000-8000-000000000091', 'Synthetic firm one'),
 ('00000000-0000-4000-8000-000000000092', 'Synthetic firm two');
insert into auth.users (id, email) values
 ('00000000-0000-4000-8000-000000000093','one@example.invalid'),
 ('00000000-0000-4000-8000-000000000094','two@example.invalid'),
 ('00000000-0000-4000-8000-000000000095','ops@example.invalid');
insert into public.profiles (id, org_id, email) values
 ('00000000-0000-4000-8000-000000000093','00000000-0000-4000-8000-000000000091','one@example.invalid'),
 ('00000000-0000-4000-8000-000000000094','00000000-0000-4000-8000-000000000092','two@example.invalid')
on conflict (id) do update set org_id = excluded.org_id, email = excluded.email;
insert into public.admin_account_grants (user_id) values ('00000000-0000-4000-8000-000000000095');
insert into auth.sessions (id, user_id, created_at, updated_at, ip) values
 (gen_random_uuid(),'00000000-0000-4000-8000-000000000093',now()-interval '2 hours',now(),'192.0.2.30'),
 (gen_random_uuid(),'00000000-0000-4000-8000-000000000093',now()-interval '31 days',now(),'192.0.2.31'),
 (gen_random_uuid(),'00000000-0000-4000-8000-000000000094',now()-interval '1 hour',now(),'2001:db8::2');
do $$
declare
  rpc text := 'public.admin_firm_session_ips(uuid,uuid)';
begin
  if has_function_privilege('authenticated', rpc, 'EXECUTE')
    or has_function_privilege('anon', rpc, 'EXECUTE')
    or not has_function_privilege('service_role', rpc, 'EXECUTE')
    or has_table_privilege('authenticated','public.admin_session_ip_access','SELECT')
    or has_table_privilege('service_role','public.admin_session_ip_access','INSERT')
  then raise exception 'Unexpected access grants'; end if;
end;
$$;
set local role service_role;
do $$
declare
  f1 uuid := '00000000-0000-4000-8000-000000000091';
  f2 uuid := '00000000-0000-4000-8000-000000000092';
  actor uuid := '00000000-0000-4000-8000-000000000095';
  valid_rows text[];
begin
  select array_agg(ip_address) into valid_rows from public.admin_firm_session_ips(actor,f1);
  if valid_rows is distinct from array['192.0.2.30'] then
    raise exception 'Firm or 30-day filter failed';
  end if;
  select array_agg(ip_address) into valid_rows from public.admin_firm_session_ips(actor,f2);
  if valid_rows is distinct from array['2001:db8::2'] then
    raise exception 'IPv6 read failed';
  end if;
  begin
    perform public.admin_firm_session_ips('00000000-0000-4000-8000-000000000093',f1);
    raise exception 'An actor without the admin grant was accepted';
  exception when insufficient_privilege then null;
  end;
end;
$$;
reset role;
do $$
begin
  if (select count(*) from public.admin_session_ip_access) <> 2
    or (select count(distinct org_id) from public.admin_session_ip_access) <> 2
    or exists (select 1 from public.admin_session_ip_access a where to_jsonb(a)::text like '%192.0.2.30%')
  then raise exception 'Access audit did not record only the two authorized views'; end if;
end;
$$;
rollback;
