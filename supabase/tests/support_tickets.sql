-- Run against an isolated database after migrations; fixtures are rolled back.
-- Support tickets are service-role only: the browser must not be able to read
-- another firm's thread even if it guesses a ticket id.
begin;

insert into public.organizations (id, name)
  values ('00000000-0000-4000-8000-000000000091', 'Ticket test firm'),
         ('00000000-0000-4000-8000-000000000092', 'Other ticket firm');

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
      or has_table_privilege('anon', protected_table, 'SELECT') then
      raise exception 'Support data is readable by a customer role: %', protected_table;
    end if;
    if not has_table_privilege('service_role', protected_table, 'SELECT') then
      raise exception 'The service role cannot read %', protected_table;
    end if;
  end loop;
end;
$$;

set local role service_role;

do $$
declare
  firm uuid := '00000000-0000-4000-8000-000000000091';
  ticket uuid := '00000000-0000-4000-8000-0000000000a1';
begin
  insert into public.support_tickets (id, org_id, reference, subject)
    values (ticket, firm, 'SR-000000A1', 'Invoice not read');

  if (select status from public.support_tickets where id = ticket) <> 'open'
    or (select priority from public.support_tickets where id = ticket) <> 'normal' then
    raise exception 'A new ticket did not start open and normal';
  end if;

  -- The reference is the handle a customer quotes, so it must be unique.
  begin
    insert into public.support_tickets (org_id, reference, subject)
      values (firm, 'SR-000000A1', 'Duplicate reference');
    raise exception 'A duplicate reference was accepted';
  end;

  -- A note is for the desk only; it cannot be recorded as a customer turn.
  begin
    insert into public.support_ticket_messages (ticket_id, author_role, body, internal)
      values (ticket, 'customer', 'A secret note claiming to be the customer', true);
    raise exception 'An internal message was stored as a customer turn';
  end;

  begin
    insert into public.support_ticket_messages (ticket_id, author_role, body)
      values (ticket, 'customer', '');
    raise exception 'An empty message was accepted';
  end;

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
end;
$$;

rollback;
