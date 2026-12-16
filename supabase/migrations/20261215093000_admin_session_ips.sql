-- Separate access audit: record who viewed which firm and when, never the IP values.
create table public.admin_session_ip_access (
  id uuid primary key default gen_random_uuid(),
  actor_id uuid not null,
  org_id uuid not null,
  viewed_at timestamptz not null default now()
);
alter table public.admin_session_ip_access enable row level security;
revoke all on public.admin_session_ip_access from public, anon, authenticated, service_role;

-- Called only by the MFA-protected Edge Function with the verified actor ID.
create function public.admin_firm_session_ips(p_actor_id uuid, p_org_id uuid)
returns table (account_email text, session_started_at timestamptz, ip_address text)
language plpgsql
security definer
set search_path = ''
as $$
begin
  if not exists (select 1 from public.admin_account_grants where user_id = p_actor_id) then
    raise exception 'Access denied' using errcode = '42501';
  end if;
  if not exists (select 1 from public.organizations where id = p_org_id) then
    return;
  end if;

  insert into public.admin_session_ip_access(actor_id, org_id)
  values (p_actor_id, p_org_id);

  return query
    select p.email::text, s.created_at, pg_catalog.host(s.ip::pg_catalog.inet)
      from auth.sessions s
      join public.profiles p on p.id = s.user_id
     where p.org_id = p_org_id
       and s.ip is not null
       and s.created_at >= now() - interval '30 days'
     order by s.created_at desc, s.id desc
     limit 20;
end;
$$;
revoke all on function public.admin_firm_session_ips(uuid, uuid) from public, anon, authenticated, service_role;
grant execute on function public.admin_firm_session_ips(uuid, uuid) to service_role;
