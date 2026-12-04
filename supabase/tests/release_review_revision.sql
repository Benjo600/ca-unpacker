begin;
do $$
declare
  old_id uuid;
  new_id uuid;
  stale uuid;
  token uuid;
begin
  if has_function_privilege('authenticated', 'public.admin_publish_release(uuid,text,uuid)', 'execute') then
    raise exception 'Publication RPC exposed to authenticated clients';
  end if;
  insert into public.app_releases(version,title,installer_url,installer_sha256,installer_size,created_by)
  values ('9.0.0','New release','https://example.test/setup.exe',repeat('a',64),100,'test@example.test')
  returning id, revision into new_id, stale;
  update public.app_releases set release_notes = 'Changed after review' where id = new_id returning revision into token;
  begin
    perform public.admin_publish_release(new_id,'test@example.test',stale);
    raise exception 'Stale approval succeeded';
  exception when serialization_failure then null;
  end;
  perform public.admin_publish_release(new_id,'test@example.test',token);
  insert into public.app_releases(version,title,installer_url,installer_sha256,installer_size,created_by)
  values ('8.0.0','Older release','https://example.test/setup.exe',repeat('b',64),100,'test@example.test')
  returning id, revision into old_id, token;
  begin
    perform public.admin_publish_release(old_id,'test@example.test',token);
    raise exception 'Downgrade succeeded';
  exception when sqlstate 'P0003' then null;
  end;
  if not exists (select from public.app_releases where id = new_id and status = 'published') then
    raise exception 'The newer release was withdrawn';
  end if;
end;
$$;
rollback;
