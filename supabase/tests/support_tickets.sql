-- Run in a disposable database after all migrations; fixtures are rolled back.
-- Support tickets are service-role only: the browser must not be able to read
-- another firm's thread even if it guesses a ticket id.
--
-- This file needs a live Postgres (Supabase local or Docker). It has NOT been
-- executed on the machine that wrote it — there is no psql or docker there — so
-- it is checked by reading only. Every "expected failure" below is wrapped in a
-- block with an EXCEPTION handler on purpose: without one, the constraint doing
-- its job would abort the whole run and look like a broken test.
begin;

-- Two signed-in customers. The auth trigger (20260903100000_auth_schema.sql)
-- creates an organisation and a profile for each, which is what the tickets
-- need for org_id and created_by.
insert into auth.users (id, email) values
  ('00000000-0000-4000-8000-0000000000b1', 'ticket-firm@example.test'),
  ('00000000-0000-4000-8000-0000000000b2', 'other-firm@example.test');

do $$
declare
  protected_table text;
begin
  foreach protected_table in array array[
    'public.support_tickets',
    'public.support_ticket_messages',
    'public.support_ticket_events',
    'public.support_email_outbox',
    'public.support_ticket_inbox'
  ] loop
    if has_table_privilege('authenticated', protected_table, 'SELECT')
      or has_table_privilege('authenticated', protected_table, 'INSERT')
      or has_table_privilege('authenticated', protected_table, 'UPDATE')
      or has_table_privilege('authenticated', protected_table, 'DELETE')
      or has_table_privilege('anon', protected_table, 'SELECT')
      or has_table_privilege('anon', protected_table, 'INSERT') then
      raise exception 'Support data is reachable by a customer role: %', protected_table;
    end if;
    if not has_table_privilege('service_role', protected_table, 'SELECT') then
      raise exception 'The service role cannot read %', protected_table;
    end if;
  end loop;

  -- The id sequences are reachable on their own, so they are checked on their own.
  if has_sequence_privilege('authenticated', 'public.support_ticket_events_id_seq', 'USAGE')
    or has_sequence_privilege('anon', 'public.support_ticket_events_id_seq', 'USAGE')
    or has_sequence_privilege('authenticated', 'public.support_email_outbox_id_seq', 'USAGE')
    or has_sequence_privilege('anon', 'public.support_email_outbox_id_seq', 'USAGE')
    or not has_sequence_privilege('service_role', 'public.support_ticket_events_id_seq', 'USAGE')
    or not has_sequence_privilege('service_role', 'public.support_email_outbox_id_seq', 'USAGE') then
    raise exception 'Support id sequences are not service-role only';
  end if;
end;
$$;

set local role service_role;

do $$
declare
  firm uuid;
  other_firm uuid;
  ticket uuid := '00000000-0000-4000-8000-0000000000a1';
  other_ticket uuid := '00000000-0000-4000-8000-0000000000a2';
  legacy_ticket uuid := '00000000-0000-4000-8000-0000000000a3';
  request uuid := '00000000-0000-4000-8000-0000000000c1';
begin
  select org_id into firm from public.profiles
    where id = '00000000-0000-4000-8000-0000000000b1';
  select org_id into other_firm from public.profiles
    where id = '00000000-0000-4000-8000-0000000000b2';
  if firm is null or other_firm is null or firm = other_firm then
    raise exception 'The fixtures did not get two separate firms';
  end if;

  insert into public.support_tickets (id, org_id, reference, subject)
    values (ticket, firm, 'SR-000000A1', 'Invoice not read');

  -- Defaults: a new ticket starts open, normal, from the web, and unread by the
  -- desk because the firm has not been answered yet.
  if (select status from public.support_tickets where id = ticket) <> 'open'
    or (select priority from public.support_tickets where id = ticket) <> 'normal'
    or (select source from public.support_tickets where id = ticket) <> 'web'
    or (select last_customer_at from public.support_tickets where id = ticket) is null
    or (select desk_read_at from public.support_tickets where id = ticket) is not null then
    raise exception 'A new ticket did not start open, normal, web and unread by the desk';
  end if;

  -- The reference is the handle a customer quotes, so it must be unique.
  begin
    insert into public.support_tickets (org_id, reference, subject)
      values (firm, 'SR-000000A1', 'Duplicate reference');
    raise exception 'A duplicate reference was accepted';
  exception when unique_violation then
    null;
  end;

  -- ...and it must be the exact shape `ticketReference` produces: SR- and 8
  -- hex digits in upper case. A lowercase or short reference is a lookup that
  -- silently fails for the customer.
  begin
    insert into public.support_tickets (org_id, reference, subject)
      values (firm, 'SR-000000a1', 'Lowercase reference');
    raise exception 'A reference outside the SR-XXXXXXXX form was accepted';
  exception when check_violation then
    null;
  end;

  begin
    insert into public.support_tickets (org_id, reference, subject)
      values (firm, 'SR-000000A2', repeat('x', 121));
    raise exception 'A subject longer than the 120 the functions allow was accepted';
  exception when check_violation then
    null;
  end;

  -- A status that says "closed" or "resolved" must carry the time it happened.
  begin
    insert into public.support_tickets (org_id, reference, subject, status)
      values (firm, 'SR-000000A4', 'Closed without a time', 'closed');
    raise exception 'A closed ticket without closed_at was accepted';
  exception when check_violation then
    null;
  end;

  begin
    insert into public.support_tickets (org_id, reference, subject, status)
      values (firm, 'SR-000000A5', 'Resolved without a time', 'resolved');
    raise exception 'A resolved ticket without resolved_at was accepted';
  exception when check_violation then
    null;
  end;

  -- A note is for the desk only; it cannot be recorded as a customer turn.
  begin
    insert into public.support_ticket_messages (ticket_id, author_role, body, internal)
      values (ticket, 'customer', 'A secret note claiming to be the customer', true);
    raise exception 'An internal message was stored as a customer turn';
  exception when check_violation then
    null;
  end;

  begin
    insert into public.support_ticket_messages (ticket_id, author_role, body)
      values (ticket, 'customer', '');
    raise exception 'An empty message was accepted';
  exception when check_violation then
    null;
  end;

  begin
    insert into public.support_ticket_messages (ticket_id, author_role, body)
      values (ticket, 'customer', repeat('x', 8001));
    raise exception 'A message longer than the 8000 the functions allow was accepted';
  exception when check_violation then
    null;
  end;

  -- A note is allowed for an agent, and the customer's own reply stays public.
  insert into public.support_ticket_messages (ticket_id, author_role, body, internal)
    values (ticket, 'agent', 'Internal: check the August dump.', true),
           (ticket, 'customer', 'Any news on this?', false);

  -- The inbox view shows the newest *public* message and never the note.
  if (select last_body from public.support_ticket_inbox where id = ticket)
    <> 'Any news on this?' then
    raise exception 'The inbox preview did not pick the newest public message';
  end if;

  if (select count(*) from public.support_ticket_messages
      where ticket_id = ticket and internal) <> 1 then
    raise exception 'Internal notes were not stored';
  end if;

  -- The view is one query for the whole desk, so it carries every firm's tickets
  -- and the firm name. Scoping is the Edge Functions' job (docs/SUPPORT-TICKETS.md),
  -- which is why this view must never be readable by a customer role.
  insert into public.support_tickets (id, org_id, reference, subject)
    values (other_ticket, other_firm, 'SR-000000B2', 'Another firm''s ticket');

  if (select count(*) from public.support_ticket_inbox
      where id in (ticket, other_ticket)) <> 2 then
    raise exception 'The inbox view lost a ticket from another firm';
  end if;

  if (select org_name from public.support_ticket_inbox where id = ticket) is null then
    raise exception 'The inbox view lost the firm name';
  end if;

  -- The email queue: a blank recipient would drain into nothing, and a "sent"
  -- row must say when it was sent.
  begin
    insert into public.support_email_outbox (ticket_id, kind, to_email, subject, body)
      values (ticket, 'new_ticket', '   ', 'Subject', 'Body');
    raise exception 'An outbox row with no recipient was accepted';
  exception when check_violation then
    null;
  end;

  begin
    insert into public.support_email_outbox (ticket_id, kind, to_email, subject, body, status)
      values (ticket, 'new_ticket', 'desk@example.test', 'Subject', 'Body', 'sent');
    raise exception 'A sent outbox row without sent_at was accepted';
  exception when check_violation then
    null;
  end;

  insert into public.support_email_outbox (ticket_id, kind, to_email, subject, body)
    values (ticket, 'new_ticket', 'desk@example.test', 'New request', 'Body');
  if not exists (
    select 1 from public.support_email_outbox
    where ticket_id = ticket and status = 'pending' and sent_at is null and attempts = 0
  ) then
    raise exception 'A pending notification was not stored for the drain query';
  end if;

  -- One desktop request backs one ticket: the partial unique index is what makes
  -- the backfill's messages join safe (it cannot fan out into two threads).
  insert into public.support_requests (id, user_id, email, topic, summary, transcript, day)
    values (request, '00000000-0000-4000-8000-0000000000b1', 'ticket-firm@example.test',
            'Invoice totals',
            'The August invoice totals do not match the bank statement.',
            '[{"role":"user","text":"the totals are wrong"}]'::jsonb,
            '2026-12-07');

  -- The fixture request id starts with 00000000, so the reference the customer
  -- was shown when they filed it is SR-00000000: SR- plus the first 8 hex digits
  -- of the REQUEST id, upper-cased (ticketReference in _shared/tickets.ts).
  insert into public.support_tickets (
    id, org_id, created_by, reference, subject, source, legacy_request_id
  )
    values (legacy_ticket, firm, '00000000-0000-4000-8000-0000000000b1',
            'SR-00000000', 'Invoice totals', 'desktop', request);

  begin
    insert into public.support_tickets (org_id, reference, subject, legacy_request_id)
      values (firm, 'SR-000000A6', 'A second ticket for one request', request);
    raise exception 'Two tickets were allowed to own one desktop request';
  exception when unique_violation then
    null;
  end;

  -- Regression for the reference the customer was never given: every migrated
  -- ticket (including anything already backfilled in this database) must show
  -- the reference derived from its request id. Vacuous on a fresh database,
  -- decisive on a copy of production.
  if exists (
    select 1
    from public.support_tickets t
    join public.support_requests r on r.id = t.legacy_request_id
    where t.reference <> 'SR-' || upper(substr(replace(r.id::text, '-', ''), 1, 8))
  ) then
    raise exception 'A migrated ticket shows a reference its customer never saw';
  end if;
end;
$$;

rollback;
