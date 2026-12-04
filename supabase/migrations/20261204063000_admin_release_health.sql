-- Operator-only aggregate; does not expose device names, IDs, or firm data.
create function public.admin_release_health()
returns jsonb
language sql stable security invoker
set search_path = ''
as $$
  with live as (
    select version from public.app_releases where status = 'published'
  ), deployments as (
    select case when length(app_version) <= 24
                     and btrim(app_version) ~ '^[0-9]+\.[0-9]+\.[0-9]+$'
                then btrim(app_version) else null end as version
    from public.devices
    where active and last_seen_at >= now() - interval '30 days' and last_seen_at <= now()
  ), counts as (
    select version, count(*) as devices from deployments group by version
  ), listing as (
    select version, devices from counts where version is not null
    order by devices desc, version asc limit 25
  )
  select jsonb_build_object(
    'as_of', now(), 'window_days', 30,
    'published_version', (select version from live),
    'recent_devices', coalesce((select sum(devices) from counts), 0),
    'published_devices', coalesce((select devices from counts join live using (version)), 0),
    'unknown_version_devices', coalesce((select devices from counts where version is null), 0),
    'versions_truncated', (select count(*) from counts where version is not null) > 25,
    'versions', coalesce((
      select jsonb_agg(jsonb_build_object('version', version, 'devices', devices)
                       order by devices desc, version asc) from listing
    ), '[]'::jsonb)
  );
$$;
revoke all on function public.admin_release_health() from public, anon, authenticated;
grant execute on function public.admin_release_health() to service_role;
