import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript";

const root = new URL("../../../", import.meta.url);

function load(file, require = (name) => { throw new Error(name); }, globals = {}) {
  const module = { exports: {} };
  const js = ts.transpileModule(fs.readFileSync(new URL(file, root), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  vm.runInNewContext(js, {
    exports: module.exports, module, require, Response, Request, Headers, URL, console, fetch,
    crypto: { randomUUID: () => "11111111-2222-4333-8444-555555555555" },
    ...globals,
  });
  return module.exports;
}

const shared = "supabase/functions/_shared/";
const tickets = load(shared + "tickets.ts");
const cors = load(shared + "cors.ts");
const mailer = load(shared + "mailer.ts", (name) => {
  if (name === "./tickets.ts") return tickets;
  throw new Error(name);
});
const validate = load(shared + "validate.ts", (name) => {
  if (name === "./cors.ts") return cors;
  throw new Error(name);
});

// --- a tiny in-memory stand-in for the Supabase client ---------------------

function fakeDb(tables = {}, inserts = [], updates = []) {
  const calls = [];
  function from(table) {
    const state = { table, filters: [], columns: null };
    calls.push(state);
    const rows = () => tables[table] ?? [];
    const builder = {
      select(columns) { state.columns = columns; return builder; },
      eq(column, value) { state.filters.push(["eq", column, value]); return builder; },
      neq(column, value) { state.filters.push(["neq", column, value]); return builder; },
      gte(column, value) { state.filters.push(["gte", column, value]); return builder; },
      in(column, value) { state.filters.push(["in", column, value]); return builder; },
      or(expression) { state.filters.push(["or", expression]); return builder; },
      order(column, options) { state.filters.push(["order", column, options]); return builder; },
      limit(count) { state.filters.push(["limit", count]); return builder; },
      insert(row) {
        inserts.push({ table, row });
        return {
          select: () => ({ single: async () => ({ data: { id: "msg-1" }, error: null }) }),
        };
      },
      update(row) {
        updates.push({ table, row, filters: [...state.filters] });
        return { eq: () => Promise.resolve({ data: null, error: null }) };
      },
      maybeSingle: async () => ({ data: rows()[0] ?? null, error: null }),
      single: async () => ({ data: rows()[0] ?? null, error: null }),
      then(onFulfilled, onRejected) {
        return Promise.resolve({ data: rows(), error: null }).then(onFulfilled, onRejected);
      },
    };
    return builder;
  }
  return { from, calls, inserts, updates };
}

function loadFunction(file, deps, globals = {}) {
  let handler = null;
  load(file, (name) => {
    if (name in deps) return deps[name];
    throw new Error(`unexpected import ${name}`);
  }, { Deno: { serve: (fn) => { handler = fn; }, env: { get: () => undefined } }, ...globals });
  return handler;
}

// --- the rules -------------------------------------------------------------

test("a ticket reference is the SR- form the customer already quotes", () => {
  assert.equal(
    tickets.ticketReference("a1b2c3d4-0000-4000-8000-000000000000"),
    "SR-A1B2C3D4",
  );
  assert.throws(() => tickets.ticketReference("not-a-uuid"));
  assert.throws(() => tickets.ticketReference(""));
});

test("a message is real text inside the limits, with its line breaks intact", () => {
  assert.equal(tickets.cleanBody("  First line\r\n\r\n\r\n\r\nSecond line  "), "First line\n\nSecond line");
  assert.throws(() => tickets.cleanBody("too short"), /at least 10/);
  assert.throws(() => tickets.cleanBody("x".repeat(8001)), /under 8000/);
  assert.throws(() => tickets.cleanBody("hello\u0007world, a message"), /cannot be stored/);
  assert.throws(() => tickets.cleanBody(42), /Write a message/);
});

test("a subject is one line inside its limits", () => {
  assert.equal(tickets.cleanSubject("Invoice\nfor August"), "Invoice for August");
  assert.throws(() => tickets.cleanSubject("abc"), /short subject/);
  assert.throws(() => tickets.cleanSubject("x".repeat(121)), /under 120/);
});

test("a customer reply reopens the thread and a desk reply hands it back", () => {
  for (const status of tickets.TICKET_STATUSES) {
    assert.equal(tickets.statusAfterCustomerReply(status), "open");
    assert.equal(tickets.statusAfterAgentReply(status), "waiting_on_customer");
  }
});

test("unread is decided per side from the two read cursors", () => {
  const base = {
    last_customer_at: "2026-12-07T10:00:00.000Z",
    last_agent_at: "2026-12-07T11:00:00.000Z",
    org_read_at: "2026-12-07T09:00:00.000Z",
    desk_read_at: null,
  };
  assert.equal(tickets.isUnread("org", base), true);
  assert.equal(tickets.isUnread("desk", base), true);
  assert.equal(tickets.isUnread("org", { ...base, org_read_at: "2026-12-07T11:30:00.000Z" }), false);
  assert.equal(tickets.isUnread("desk", { ...base, desk_read_at: "2026-12-07T10:30:00.000Z" }), false);
  assert.equal(tickets.isUnread("org", {}), false);
});

test("the inbox row prefers the newest public message it was handed", () => {
  const row = {
    id: "t1",
    org_id: "o1",
    reference: "SR-AAAAAAAA",
    subject: "Invoice not read",
    category: "documents",
    status: "waiting_on_customer",
    priority: "normal",
    source: "web",
    created_at: "2026-12-07T09:00:00.000Z",
    updated_at: "2026-12-07T11:00:00.000Z",
    last_customer_at: "2026-12-07T09:00:00.000Z",
    last_agent_at: "2026-12-07T11:00:00.000Z",
    org_read_at: "2026-12-07T09:00:00.000Z",
    desk_read_at: null,
    org_name: "Sharma & Co",
    last_body: "We have read the invoice.\n\nPlease rebuild.",
    last_message_at: "2026-12-07T11:00:00.000Z",
  };
  const item = tickets.ticketListItem(row, "org");
  assert.equal(item.org_name, "Sharma & Co");
  assert.equal(item.unread, true);
  assert.equal(item.last_message, "We have read the invoice. Please rebuild.");
  assert.equal(item.last_message_at, "2026-12-07T11:00:00.000Z");

  const fromMessages = tickets.ticketListItem({
    ...row,
    last_body: null,
    last_message_at: null,
    support_ticket_messages: [
      { body: "older", created_at: "2026-12-07T09:30:00.000Z" },
      { body: "newest", created_at: "2026-12-07T10:30:00.000Z" },
    ],
  }, "desk");
  assert.equal(fromMessages.last_message, "newest");
});

test("counts describe the queue, not the page", () => {
  const mk = (status, unread) => ({
    status,
    last_customer_at: unread ? "2026-12-07T10:00:00.000Z" : "2026-12-01T10:00:00.000Z",
    desk_read_at: "2026-12-07T09:00:00.000Z",
  });
  const counts = tickets.countTickets([
    mk("open", true),
    mk("open", false),
    mk("waiting_on_customer", true),
    mk("closed", false),
  ], "desk");
  assert.deepEqual({ ...counts }, { open: 2, waiting_on_customer: 1, unread: 2, total: 4 });
});

// --- email -----------------------------------------------------------------

const unconfigured = mailer.mailEnv(() => undefined);
const configured = mailer.mailEnv((name) => ({
  RESEND_API_KEY: "re_test",
  SUPPORT_EMAIL_FROM: "CA Unpacker <support@example.com>",
  SUPPORT_DESK_EMAIL: "desk@example.com",
  SUPPORT_WEB_URL: "https://portal.example.com/",
}[name]));

const ticketContext = {
  reference: "SR-A1B2C3D4",
  subject: "Invoice not read",
  orgName: "Sharma & Co",
  authorEmail: "ca@sharma.example",
  body: "The August invoice came back empty.",
};

test("no provider key means nothing is attempted or lost", async () => {
  assert.equal(mailer.mailConfigured(unconfigured), false);
  assert.equal(mailer.mailConfigured(configured), true);
  let fetched = 0;
  const db = fakeDb({ support_email_outbox: [] });
  const result = await mailer.deliverPending(db, unconfigured, async () => {
    fetched += 1;
    return new Response("{}");
  });
  assert.deepEqual(
    { ...result },
    { configured: false, sent: 0, failed: 0, remaining: 0 },
  );
  assert.equal(fetched, 0);
});

test("a notification is queued with the reference in the subject", async () => {
  const inserts = [];
  const db = fakeDb({}, inserts);
  const queued = await mailer.queueEmail(db, configured, {
    kind: "new_ticket",
    toEmail: "desk@example.com",
    ticketId: "t1",
    messageId: "m1",
    ticket: ticketContext,
  });
  assert.equal(queued, true);
  assert.equal(inserts.length, 1);
  assert.equal(inserts[0].table, "support_email_outbox");
  assert.match(inserts[0].row.subject, /\[SR-A1B2C3D4\] New support request/);
  assert.match(inserts[0].row.body, /Sharma & Co/);
  assert.equal(inserts[0].row.status, "pending");
  assert.equal(inserts[0].row.last_error, "");

  const skipped = await mailer.queueEmail(db, unconfigured, {
    kind: "new_ticket", toEmail: "", ticketId: "t1", messageId: "m1", ticket: ticketContext,
  });
  assert.equal(skipped, false);
  assert.equal(inserts.length, 1);
});

test("an agent reply email points the customer back at the thread", () => {
  const message = mailer.renderAgentReplyEmail(ticketContext, configured);
  assert.match(message.subject, /CA Unpacker support replied/);
  assert.match(message.body, /https:\/\/portal\.example\.com\/app\/support/);
});

test("a queued email is sent once and marked sent", async () => {
  const updates = [];
  const db = fakeDb({
    support_email_outbox: [{
      id: 1, to_email: "ca@sharma.example", subject: "Re: SR-A1B2C3D4",
      body: "Answer", attempts: 0,
    }],
  }, [], updates);
  let calledUrl = "";
  const result = await mailer.deliverPending(db, configured, async (url) => {
    calledUrl = url;
    return new Response("{}", { status: 200 });
  });
  assert.equal(calledUrl, "https://api.resend.com/emails");
  assert.equal(result.sent, 1);
  assert.equal(result.failed, 0);
  assert.equal(updates[0].row.status, "sent");
  assert.equal(updates[0].row.attempts, 1);
});

test("a refused send stays pending and records why", async () => {
  const updates = [];
  const db = fakeDb({
    support_email_outbox: [{
      id: 2, to_email: "ca@sharma.example", subject: "Re: SR-A1B2C3D4", body: "Answer", attempts: 0,
    }],
  }, [], updates);
  const result = await mailer.deliverPending(db, configured, async () =>
    new Response("domain not verified", { status: 403 }));
  assert.equal(result.failed, 1);
  assert.equal(updates[0].row.status, "pending");
  assert.match(updates[0].row.last_error, /403/);
});

// --- the endpoints ---------------------------------------------------------

const customer = { id: "user-1", email: "ca@sharma.example" };

function ticketsFunction({ admin = false, tables = {}, inserts = [], updates = [] } = {}) {
  const db = fakeDb(tables, inserts, updates);
  const handler = loadFunction("supabase/functions/support-tickets/index.ts", {
    "../_shared/auth.ts": {
      describeCaller: async () => ({ supabase: {}, user: customer, admin }),
      loadUserOrg: async () => ({ orgId: "org-A", plan: "pro", paidThrough: null }),
      serviceClient: () => db,
    },
    "../_shared/cors.ts": cors,
    "../_shared/validate.ts": validate,
    "../_shared/tickets.ts": tickets,
    "../_shared/mailer.ts": mailer,
  });
  return { handler, db };
}

test("a customer can only ever ask about their own firm", async () => {
  const { handler, db } = ticketsFunction();
  const endpoint = "https://example.invalid/functions/v1/support-tickets";

  const list = await handler(new Request(`${endpoint}?scope=org`));
  assert.equal(list.status, 200);
  const inbox = db.calls.filter((call) => call.table === "support_ticket_inbox");
  assert.ok(inbox.length >= 1);
  for (const call of inbox) {
    assert.deepEqual(
      call.filters.find((filter) => filter[0] === "eq" && filter[1] === "org_id"),
      ["eq", "org_id", "org-A"],
    );
  }

  const desk = await handler(new Request(`${endpoint}?scope=desk`));
  assert.equal(desk.status, 403);
});

test("a request without consent, or with a vague subject, is refused before it is stored", async () => {
  const { handler, db } = ticketsFunction();
  const endpoint = "https://example.invalid/functions/v1/support-tickets";
  const post = (body) => handler(new Request(endpoint, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  }));

  assert.equal((await post({ subject: "Invoice not read", body: "It came back empty.", category: "documents" })).status, 400);
  assert.equal((await post({ subject: "abc", body: "It came back empty.", category: "documents", consent: true })).status, 400);
  assert.equal(db.inserts.length, 0);

  const ok = await post({
    subject: "Invoice not read", body: "The August invoice came back empty.", category: "documents", consent: true,
  });
  assert.equal(ok.status, 201);
  const body = await ok.json();
  assert.match(body.reference, /^SR-[0-9A-F]{8}$/);
  assert.equal(db.inserts.filter((row) => row.table === "support_tickets").length, 1);
  assert.equal(db.inserts.filter((row) => row.table === "support_ticket_messages").length, 1);
});

function ticketFunction({ admin = false, ticketRow = null, tickets = {}, inserts = [] } = {}) {
  const db = fakeDb({ support_tickets: ticketRow ? [ticketRow] : [], ...tickets }, inserts);
  const handler = loadFunction("supabase/functions/support-ticket/index.ts", {
    "../_shared/auth.ts": {
      describeCaller: async () => ({ supabase: {}, user: customer, admin }),
      loadUserOrg: async () => ({ orgId: "org-A", plan: "pro", paidThrough: null }),
      serviceClient: () => db,
    },
    "../_shared/cors.ts": cors,
    "../_shared/validate.ts": validate,
    "../_shared/tickets.ts": ticketsModule,
    "../_shared/mailer.ts": mailer,
  });
  return { handler, db };
}

const ticketsModule = tickets;

const ownTicket = {
  id: "11111111-2222-4333-8444-555555555555",
  org_id: "org-A",
  reference: "SR-11111111",
  subject: "Invoice not read",
  status: "open",
  category: "documents",
  priority: "normal",
  source: "web",
  assigned_email: "",
  created_by: "user-1",
  created_at: "2026-12-07T09:00:00.000Z",
  updated_at: "2026-12-07T09:00:00.000Z",
  last_customer_at: "2026-12-07T09:00:00.000Z",
  last_agent_at: null,
  page_url: "",
  app_version: "",
  organizations: { name: "Sharma & Co" },
};

test("another firm's ticket is not readable, even with its id", async () => {
  const { handler } = ticketFunction({
    ticketRow: { ...ownTicket, org_id: "org-B" },
  });
  const response = await handler(new Request(
    `https://example.invalid/functions/v1/support-ticket?id=${ownTicket.id}&scope=org`,
  ));
  assert.equal(response.status, 404);
});

test("a customer cannot reach the desk actions", async () => {
  const { handler, db } = ticketFunction({ ticketRow: ownTicket });
  const endpoint = "https://example.invalid/functions/v1/support-ticket?scope=org";
  for (const body of [
    { id: ownTicket.id, action: "note", body: "internal only" },
    { id: ownTicket.id, action: "status", status: "closed" },
    { id: ownTicket.id, action: "priority", priority: "urgent" },
    { id: ownTicket.id, action: "assign", assign: "someone@example.com" },
  ]) {
    const response = await handler(new Request(endpoint, {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
    }));
    assert.equal(response.status, 403);
  }
  assert.equal(db.updates.length, 0);
});

test("a customer reply reopens the thread and is stored as a customer turn", async () => {
  const { handler, db } = ticketFunction({
    ticketRow: { ...ownTicket, status: "waiting_on_customer" },
  });
  const response = await handler(new Request(
    "https://example.invalid/functions/v1/support-ticket?scope=org",
    {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: ownTicket.id, action: "reply", body: "Any news on this?" }),
    },
  ));
  assert.equal(response.status, 200);
  const stored = db.inserts.find((row) => row.table === "support_ticket_messages");
  assert.equal(stored.row.author_role, "customer");
  assert.equal(stored.row.internal, false);
  const update = db.updates.find((row) => row.table === "support_tickets");
  assert.equal(update.row.status, "open");
  assert.ok(update.row.last_customer_at);
});

test("an operator reply is public, a note is internal, and notes are never emailed", async () => {
  const { handler, db } = ticketFunction({ admin: true, ticketRow: ownTicket });
  const endpoint = "https://example.invalid/functions/v1/support-ticket?scope=desk";

  await handler(new Request(endpoint, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ id: ownTicket.id, action: "note", body: "Check the August dump first." }),
  }));
  const note = db.inserts.find((row) => row.table === "support_ticket_messages");
  assert.equal(note.row.internal, true);
  assert.equal(note.row.author_role, "agent");
  assert.equal(db.inserts.filter((row) => row.table === "support_email_outbox").length, 0);

  await handler(new Request(endpoint, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ id: ownTicket.id, action: "reply", body: "We rebuilt your pack." }),
  }));
  const messages = db.inserts.filter((row) => row.table === "support_ticket_messages");
  assert.equal(messages[1].row.internal, false);
  const ticketUpdates = db.updates.filter((row) => row.table === "support_tickets");
  const replyUpdate = ticketUpdates[ticketUpdates.length - 1];
  assert.equal(replyUpdate.row.status, "waiting_on_customer");
  assert.ok(replyUpdate.row.last_agent_at);
});
