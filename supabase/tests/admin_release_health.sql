-- Run in a disposable database after all migrations. Fixtures roll back.
begin;

insert into auth.users (id, email)
  values ('00000000-0000-4000-8000-000000000012', 'release-fixture@example.test');

insert into public.devices (org_id, user_id, fingerprint_sha256, app_version, last_seen_at, active)
select (select org_id from public.profiles where id = '00000000-0000-4000-8000-000000000012'),
       '00000000-0000-4000-8000-000000000012',
       tag, version, now() - age, active
from (values
  ('a', '0.12.1', interval '1 day', true),
  ('b', '0.11.9', interval '8 days', true),
  ('c', 'not a version', interval '2 days', true),
  ('d', '0.12.1', interval '31 days', true),
  ('e', '0.12.1', interval '3 days', false),
  ('f', '0.12.1', interval '-1 day', true)
) as fixture(tag, version, age, active);

insert into public.app_releases (version, title, installer_url, installer_sha256, installer_size, status, created_by)
  values ('0.12.1', 'Adoption fixture', 'https://example.test/fixture.exe', repeat('0',64), 100, 'published', 'fixture@example.test');

do $$
begin
  if has_function_privilege('authenticated', 'public.admin_release_health()', 'EXECUTE')
    or has_function_privilege('anon', 'public.admin_release_health()', 'EXECUTE') then
    raise exception 'Release adoption query must only be callable by the service role';
  end if;
end;
$$;

set local role service_role;
do $$
declare result jsonb := public.admin_release_health();
begin
  if (result->>'recent_devices')::int <> 3 or (result->>'published_devices')::int <> 1
    or (result->>'unknown_version_devices')::int <> 1
    or result->>'published_version' <> '0.12.1'
    or jsonb_array_length(result->'versions') <> 2
    or (result->>'versions_truncated')::boolean then
    raise exception 'Unexpected version adoption counts: %', result;
  end if;
end;
$$;

rollback;
