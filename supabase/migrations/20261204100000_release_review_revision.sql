-- Older clients intentionally cannot publish after this migration.
alter table public.app_releases add column revision uuid not null default gen_random_uuid();
create function public.rotate_release_revision() returns trigger
language plpgsql set search_path = pg_catalog as $$
begin
  new.revision := gen_random_uuid();
  return new;
end;
$$;
revoke all on function public.rotate_release_revision() from public, anon, authenticated;
create trigger rotate_release_revision before update on public.app_releases
  for each row execute function public.rotate_release_revision();
drop function public.admin_publish_release(uuid, text);
create or replace function public.admin_publish_release(
  p_id uuid,
  p_actor text,
  p_revision uuid
) returns void
language plpgsql
security definer
set search_path = public
as $$
declare
  reviewed public.app_releases%rowtype;
  build_version numeric[];
  v_other record;
begin
  perform pg_advisory_xact_lock(204372739, 1);
  select * into reviewed from public.app_releases where id = p_id for update;
  if not found then
    raise exception 'Release not found' using errcode = 'P0002';
  end if;
  if reviewed.status <> 'draft' then
    raise exception 'Only draft releases can be published' using errcode = 'P0001';
  end if;

  if reviewed.revision is distinct from p_revision then
    raise exception 'The draft changed since it was reviewed' using errcode = '40001';
  end if;
  if reviewed.version !~ '^[0-9]{1,9}[.][0-9]{1,9}[.][0-9]{1,9}$'
    or (reviewed.minimum_supported_version is not null and
      reviewed.minimum_supported_version !~ '^[0-9]{1,9}[.][0-9]{1,9}[.][0-9]{1,9}$') then
    raise exception 'Invalid version' using errcode = '22023';
  end if;
  build_version := string_to_array(reviewed.version, '.')::numeric[];
  if reviewed.minimum_supported_version is not null and
    string_to_array(reviewed.minimum_supported_version, '.')::numeric[] > build_version then
    raise exception 'Minimum supported version cannot exceed the installer version' using errcode = '22023';
  end if;
  if exists (
    select 1 from public.app_releases
    where id <> p_id and (status = 'published' or published_at is not null)
      and string_to_array(version, '.')::numeric[] >= build_version
  ) then
    raise exception 'Publish a version newer than every previously published release' using errcode = 'P0003';
  end if;

  for v_other in
    select id, version from public.app_releases
    where status = 'published' and id <> p_id
    for update
  loop
    update public.app_releases set
      status = 'withdrawn',
      withdrawn_by = coalesce(nullif(btrim(p_actor), ''), 'unknown'),
      withdrawn_at = now(),
      updated_at = now()
    where id = v_other.id;
    perform public.admin_audit(
      p_actor, 'release_auto_withdrawn', v_other.id::text,
      jsonb_build_object('version', v_other.version, 'reason', 'newer release published')
    );
  end loop;

  update public.app_releases set
    status = 'published',
    published_by = coalesce(nullif(btrim(p_actor), ''), 'unknown'),
    published_at = now(),
    updated_at = now()
  where id = p_id;

  perform public.admin_audit(
    p_actor, 'release_published', p_id::text,
    (select jsonb_build_object('version', version, 'mandatory', mandatory, 'reviewed_revision', p_revision, 'installer_sha256', installer_sha256) from public.app_releases where id = p_id)
  );
end;
$$;

revoke all on function public.admin_publish_release(uuid, text, uuid) from public, anon, authenticated;
grant execute on function public.admin_publish_release(uuid, text, uuid) to service_role;
