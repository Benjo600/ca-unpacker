import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
import test from "node:test";
import ts from "typescript-legacy";

const root = new URL("../../../", import.meta.url);

function load(file, require = (name) => { throw new Error(name); }, globals = {}) {
  const module = { exports: {} };
  const js = ts.transpileModule(fs.readFileSync(new URL(file, root), "utf8"), {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
  }).outputText;
  vm.runInNewContext(js, {
    exports: module.exports, module, require, Response, Request, Headers, URL, TextDecoder, TextEncoder, console, fetch,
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
const supportClient = load("apps/web/src/lib/supportClient.ts");

// --- a tiny in-memory stand-in for the Supabase client ---------------------

/**
 * `options` lets a test model the parts of PostgREST that matter here:
 *   updatedRows(table)  the rows an UPDATE reports back (a conditional claim
 *                       that changed nothing returns [])
 *   insertError(table)  an insert that the database refuses
 *   selectError(table)  a read that fails
 *   deletes             a list the deletes are recorded into
 */
function fakeDb(tables = {}, inserts = [], updates = [], options = {}) {
  const calls = [];
  const deletes = options.deletes ?? [];
  function from(table) {
    const state = { table, filters: [], columns: null, selectOptions: null, mode: "select" };
    calls.push(state);
    const rows = () => tables[table] ?? [];
    const matches = (row) => state.filters.every(([kind, column, value]) => {
      if (kind !== "eq") return true;
      return String(row?.[column] ?? "") === String(value ?? "");
    });
    const dataOf = () => {
      if (state.mode !== "update") return rows();
      const source = options.updatedRows ? options.updatedRows(table) : rows();
      return source.filter(matches);
    };
    const selectError = () => (state.mode === "select" && options.selectError
      ? options.selectError(table)
      : null);
    const result = () => {
      const error = selectError();
      if (error) return { data: null, error, count: null };
      const data = state.selectOptions?.head ? null : dataOf();
      return { data, error, count: dataOf().length };
    };
    const first = () => {
      const error = selectError();
      if (error) return { data: null, error, count: null };
      const found = rows().filter(matches);
      return { data: found[0] ?? null, error: null, count: found.length };
    };
    const builder = {
      select(columns, selectOptions) {
        state.columns = columns;
        if (selectOptions) state.selectOptions = selectOptions;
        return builder;
      },
      eq(column, value) { state.filters.push(["eq", column, value]); return builder; },
      ilike(column, value) { state.filters.push(["ilike", column, value]); return builder; },
      neq(column, value) { state.filters.push(["neq", column, value]); return builder; },
      gte(column, value) { state.filters.push(["gte", column, value]); return builder; },
      in(column, value) { state.filters.push(["in", column, value]); return builder; },
      or(expression) { state.filters.push(["or", expression]); return builder; },
      order(column, orderOptions) { state.filters.push(["order", column, orderOptions]); return builder; },
      limit(count) { state.filters.push(["limit", count]); return builder; },
      insert(row) {
        const error = options.insertError ? options.insertError(table) : null;
        if (!error) {
          inserts.push({ table, row });
          // The row really exists afterwards: the next read or conditional
          // update must be able to find it, the way a real insert behaves.
          const stored = {
            id: "msg-1",
            attempts: 0,
            ...row,
            created_at: row.created_at ?? new Date().toISOString(),
          };
          (tables[table] ??= []).push(stored);
        }
        const single = async () => ({ data: error ? null : { id: "msg-1" }, error });
        return {
          select: () => ({ single, maybeSingle: single }),
          single,
          maybeSingle: single,
          then(onFulfilled, onRejected) {
            return Promise.resolve({ data: null, error, count: null }).then(onFulfilled, onRejected);
          },
        };
      },
      update(row) {
        state.mode = "update";
        updates.push({ table, row, filters: state.filters });
        return chain;
      },
      delete() {
        state.mode = "delete";
        deletes.push({ table, filters: state.filters });
        return chain;
      },
      maybeSingle: async () => first(),
      single: async () => first(),
      then(onFulfilled, onRejected) {
        return Promise.resolve(result()).then(onFulfilled, onRejected);
      },
    };
    // UPDATE and DELETE accept further filters and `.select()`; the claim used
    // by the mailer needs both.
    const chain = {
      eq(column, value) { state.filters.push(["eq", column, value]); return chain; },
      select() { return chain; },
      maybeSingle: async () => result(),
      single: async () => result(),
      then(onFulfilled, onRejected) {
        return Promise.resolve(result()).then(onFulfilled, onRejected);
      },
    };
    return builder;
  }
  return { from, calls, inserts, updates, deletes };
}

function loadFunction(file, deps, globals = {}, env = () => undefined) {
  let handler = null;
  load(file, (name) => {
    if (name in deps) return deps[name];
    throw new Error(`unexpected import ${name}`);
  }, { Deno: { serve: (fn) => { handler = fn; }, env: { get: env } }, ...globals });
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
      body: "Answer", attempts: 0, status: "pending",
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
  // The attempt now starts by claiming the row, so the last write is the one
  // that records the outcome.
  const recorded = updates.at(-1);
  assert.equal(recorded.row.status, "sent");
  assert.equal(recorded.row.attempts, 1);
});

test("a refused send stays pending and records why", async () => {
  const updates = [];
  const db = fakeDb({
    support_email_outbox: [{
      id: 2, to_email: "ca@sharma.example", subject: "Re: SR-A1B2C3D4", body: "Answer",
      attempts: 0, status: "pending",
    }],
  }, [], updates);
  const result = await mailer.deliverPending(db, configured, async () =>
    new Response("domain not verified", { status: 403 }));
  assert.equal(result.failed, 1);
  const recorded = updates.at(-1);
  assert.equal(recorded.row.status, "pending");
  assert.match(recorded.row.last_error, /403/);
});

// --- what the desk is told, and what a customer is told --------------------

test("consent is the tick the customer gave, never a constant", () => {
  const base = { subject: "Invoice not read", body: "It came back empty.", category: "documents" };
  const unticked = supportClient.buildTicketPayload({ ...base, consent: false });
  const ticked = supportClient.buildTicketPayload({ ...base, consent: true });
  assert.equal(unticked.consent, false);
  assert.equal(ticked.consent, true);
  assert.equal(supportClient.buildTicketPayload({
    ...base, consent: true, pageUrl: "https://portal.example.com/app/support",
  }).page_url, "https://portal.example.com/app/support");
});

test("a delivery notice never calls an unsent email sent", () => {
  const sent = supportClient.deliveryNotice({ state: "sent", recipient: "ca@sharma.example" });
  assert.equal(sent.tone, "success");
  assert.equal(sent.followUp, false);
  assert.equal(sent.recipient, "ca@sharma.example");

  const queued = supportClient.deliveryNotice({ state: "queued" });
  assert.equal(queued.tone, "warning");
  assert.equal(queued.followUp, false);

  for (const state of ["not_configured", "no_address", "failed", "none"]) {
    const notice = supportClient.deliveryNotice({ state, reason: "403: domain not verified" });
    assert.equal(notice.followUp, true, `${state} must ask for a follow-up`);
    assert.notEqual(notice.tone, "success", `${state} must not look successful`);
    assert.match(notice.title, /not|failed|no email/i);
  }

  const failed = supportClient.deliveryNotice({ state: "failed", reason: "403: domain not verified" });
  assert.match(failed.detail, /403: domain not verified/);
  assert.match(failed.detail, /portal/i);
});

test("a customer reads plain words, not server jargon", () => {
  assert.doesNotMatch(supportClient.plainErrorMessage(403, "Forbidden"), /forbidden/i);
  assert.match(supportClient.plainErrorMessage(403, "Forbidden"), /administrator|access/i);
  assert.doesNotMatch(
    supportClient.plainErrorMessage(404, "Request failed (404)"),
    /request failed|404/i,
  );
  assert.match(supportClient.plainErrorMessage(404, ""), /could not be found/i);
  assert.equal(
    supportClient.plainErrorMessage(400, "Confirm that support may read this request"),
    "Confirm that support may read this request",
  );
  assert.doesNotMatch(
    supportClient.plainErrorMessage(500, "Internal Server Error"),
    /internal server/i,
  );
});

// --- the endpoints ---------------------------------------------------------

const customer = { id: "user-1", email: "ca@sharma.example" };

function ticketsFunction({
  admin = false,
  tables = {},
  inserts = [],
  updates = [],
  options = {},
  uuids = [],
} = {}) {
  const db = fakeDb(tables, inserts, updates, options);
  // A fresh id per call matters for the reference-collision retry.
  const globals = uuids.length > 0
    ? { crypto: { randomUUID: () => uuids.shift() ?? "11111111-2222-4333-8444-555555555555" } }
    : {};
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
  }, globals);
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
  assert.equal((await post({ subject: "Invoice not read", body: "It came back empty.", category: "documents", consent: false })).status, 400);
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

function ticketFunction({
  admin = false,
  ticketRow = null,
  tickets = {},
  inserts = [],
  updates = [],
  env = () => undefined,
  fetchImpl = null,
  options = {},
} = {}) {
  const db = fakeDb({ support_tickets: ticketRow ? [ticketRow] : [], ...tickets }, inserts, updates, options);
  const globals = fetchImpl ? { fetch: fetchImpl } : {};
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
  }, globals, env);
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

// --- the four delivery states, through the real reply path ------------------

const configuredEnv = (name) => ({
  RESEND_API_KEY: "re_test",
  SUPPORT_EMAIL_FROM: "CA Unpacker <support@example.com>",
  SUPPORT_DESK_EMAIL: "desk@example.com",
  SUPPORT_WEB_URL: "https://portal.example.com",
}[name]);

const deskReply = `https://example.invalid/functions/v1/support-ticket?scope=desk`;

function replyRequest() {
  return new Request(deskReply, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ id: ownTicket.id, action: "reply", body: "We rebuilt your pack." }),
  });
}

test("a closed ticket is reopened as a real reopen event, not a status change", async () => {
  const { handler, db } = ticketFunction({
    admin: true,
    ticketRow: { ...ownTicket, status: "closed" },
  });
  const response = await handler(new Request(deskReply, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ id: ownTicket.id, action: "reopen" }),
  }));
  assert.equal(response.status, 200);
  const payload = await response.json();
  assert.equal(payload.status, "open");

  const event = db.inserts.find((row) => row.table === "support_ticket_events");
  assert.equal(event.row.kind, "reopened");
  assert.equal(event.row.to_value, "open");

  const update = db.updates.filter((row) => row.table === "support_tickets").at(-1);
  assert.equal(update.row.status, "open");
  assert.equal(update.row.closed_at, null);
});

test("a reply says sent only after the provider accepted it", async () => {
  let sends = 0;
  const { handler, db } = ticketFunction({
    admin: true,
    ticketRow: ownTicket,
    tickets: { profiles: [{ id: "user-1", email: "ca@sharma.example" }] },
    env: configuredEnv,
    fetchImpl: async () => {
      sends += 1;
      return new Response("{}", { status: 200 });
    },
  });

  const response = await handler(replyRequest());
  assert.equal(response.status, 200);
  const payload = await response.json();
  assert.equal(payload.email.state, "sent");
  assert.equal(payload.email_queued, true);
  assert.equal(payload.email.recipient, "ca@sharma.example");
  assert.equal(sends, 1);

  const outbox = db.inserts.filter((row) => row.table === "support_email_outbox");
  assert.equal(outbox.length, 1);
  assert.equal(outbox[0].row.to_email, "ca@sharma.example");
  assert.equal(outbox[0].row.status, "pending");
});

test("a rejected send is reported as failed, not queued, and the reply survives", async () => {
  const { handler, db } = ticketFunction({
    admin: true,
    ticketRow: ownTicket,
    tickets: { profiles: [{ id: "user-1", email: "ca@sharma.example" }] },
    env: configuredEnv,
    fetchImpl: async () => new Response("domain not verified", { status: 403 }),
  });

  const response = await handler(replyRequest());
  assert.equal(response.status, 200);
  const payload = await response.json();
  assert.equal(payload.email.state, "failed");
  assert.equal(payload.email_queued, false);
  assert.match(payload.email.reason, /403/);
  assert.equal(payload.email.will_retry, true);

  const stored = db.inserts.filter((row) => row.table === "support_ticket_messages");
  assert.equal(stored.length, 1, "the customer's thread keeps the reply");
  assert.equal(stored[0].row.internal, false);

  const outbox = db.inserts.filter((row) => row.table === "support_email_outbox");
  assert.equal(outbox.length, 1);
  const sentAttempt = db.updates.find(
    (row) => row.table === "support_email_outbox" && row.row.status === "pending",
  );
  assert.equal(sentAttempt.row.attempts, 1);
  assert.match(sentAttempt.row.last_error, /403/);
});

test("no mail configured is reported as not configured, never queued", async () => {
  let sends = 0;
  const { handler, db } = ticketFunction({
    admin: true,
    ticketRow: ownTicket,
    tickets: { profiles: [{ id: "user-1", email: "ca@sharma.example" }] },
    env: () => undefined,
    fetchImpl: async () => {
      sends += 1;
      return new Response("{}", { status: 200 });
    },
  });

  const payload = await (await handler(replyRequest())).json();
  assert.equal(payload.email.state, "not_configured");
  assert.equal(payload.email_queued, false);
  assert.equal(sends, 0, "no provider call without a key");
  assert.equal(payload.email.will_retry, true);

  const outbox = db.inserts.filter((row) => row.table === "support_email_outbox");
  assert.equal(outbox.length, 1);
  assert.equal(outbox[0].row.last_error, "not_configured");
});

test("a customer with no address is told nothing was emailed, and nothing is queued", async () => {
  let sends = 0;
  const { handler, db } = ticketFunction({
    admin: true,
    ticketRow: ownTicket,
    env: configuredEnv,
    fetchImpl: async () => {
      sends += 1;
      return new Response("{}", { status: 200 });
    },
  });

  const payload = await (await handler(replyRequest())).json();
  assert.equal(payload.email.state, "no_address");
  assert.equal(payload.email_queued, false);
  assert.equal(payload.email.recipient, "");
  assert.equal(payload.email.outbox_id, null);
  assert.equal(sends, 0);

  assert.equal(
    db.inserts.filter((row) => row.table === "support_email_outbox").length,
    0,
    "no bogus outbox row without a recipient",
  );
  assert.equal(
    db.inserts.filter((row) => row.table === "support_ticket_messages").length,
    1,
    "the customer still has the reply in the portal",
  );
});

// --- the backlog must never starve, and must never double-send -------------

test("an email that throws is still counted, and the row stops after five attempts", async () => {
  const updates = [];
  const db = fakeDb({
    support_email_outbox: [{
      id: 7, to_email: "ca@sharma.example", subject: "s", body: "b",
      attempts: 0, status: "pending",
    }],
  }, [], updates);
  const first = await mailer.deliverPending(db, configured, async () => {
    throw new Error("network down");
  });
  assert.equal(first.sent, 0);
  assert.equal(first.failed, 1);
  const recorded = updates.at(-1);
  assert.equal(recorded.row.attempts, 1, "a thrown send still burns an attempt");
  assert.equal(recorded.row.status, "pending");
  assert.match(recorded.row.last_error, /network down/);

  // The fifth attempt retires the row, so one permanently broken address can
  // never sit at the head of the queue for ever.
  const lastUpdates = [];
  const nearlyDone = fakeDb({
    support_email_outbox: [{
      id: 8, to_email: "ca@sharma.example", subject: "s", body: "b",
      attempts: 4, status: "pending",
    }],
  }, [], lastUpdates);
  await mailer.deliverPending(nearlyDone, configured, async () => {
    throw new Error("network down");
  });
  const last = lastUpdates.at(-1);
  assert.equal(last.row.attempts, 5);
  assert.equal(last.row.status, "failed");
});

test("a row another drain has claimed is not sent twice", async () => {
  let sends = 0;
  // The conditional update reports no rows: a concurrent drain owns this one.
  const db = fakeDb({ support_email_outbox: [] }, [], [], { updatedRows: () => [] });
  const result = await mailer.notify(db, configured, {
    kind: "agent_reply",
    toEmail: "ca@sharma.example",
    ticketId: "t1",
    messageId: "m1",
    ticket: ticketContext,
  }, async () => {
    sends += 1;
    return new Response("{}", { status: 200 });
  });
  assert.equal(sends, 0, "the other drain is the one that sends it");
  assert.equal(result.state, "queued");
  assert.equal(result.will_retry, true);
});

test("an email keeps its paragraphs, and the new ticket email carries the page and version", () => {
  const message = mailer.renderNewTicketEmail({
    ...ticketContext,
    pageUrl: "https://portal.example.com/app/support",
    appVersion: "1.4.2",
  }, configured);
  assert.match(message.body, /^A new support request arrived from Sharma & Co\.\n\n/);
  assert.match(
    message.body,
    /\n\nRaised from: https:\/\/portal\.example\.com\/app\/support\nApp version: 1\.4\.2\n\n/,
  );
  assert.match(message.body, /\n\nTicket SR-A1B2C3D4\n/);
  assert.doesNotMatch(message.body, /\n\n\n/, "no runs of blank lines");

  const reply = mailer.renderCustomerReplyEmail(ticketContext, configured);
  assert.match(reply.body, /^Sharma & Co added a message to SR-A1B2C3D4\.\n\n/);
  assert.doesNotMatch(reply.body, /\n\n\n/);

  const customerReply = mailer.renderAgentReplyEmail(ticketContext, configured);
  assert.equal(
    customerReply.body.match(/app\/support/g).length,
    1,
    "the customer is given the link once, not twice",
  );
});

test("a long message is summarised to exactly the limit", () => {
  const exact = "x".repeat(280);
  assert.equal(tickets.summariseForEmail(exact).length, 280);
  assert.equal(tickets.summariseForEmail(`${exact}y`).length, 280);
  assert.ok(tickets.summariseForEmail(`${exact}y`).endsWith("…"));
  assert.equal(tickets.summariseForEmail("short  line\n\n\n\nnext"), "short  line\n\nnext");
});

test("the customer is emailed the reply that was stored, not the raw request", async () => {
  const { handler, db } = ticketFunction({
    admin: true,
    ticketRow: ownTicket,
    tickets: { profiles: [{ id: "user-1", email: "ca@sharma.example" }] },
    env: configuredEnv,
    fetchImpl: async () => new Response("{}", { status: 200 }),
  });
  const messy = "  Line one.\r\n\r\n\r\n\r\nLine two,   spaced.  ";
  const response = await handler(new Request(deskReply, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ id: ownTicket.id, action: "reply", body: messy }),
  }));
  assert.equal(response.status, 200);

  const stored = db.inserts.find((row) => row.table === "support_ticket_messages").row.body;
  assert.equal(stored, "Line one.\n\nLine two,   spaced.");
  const outbox = db.inserts.find((row) => row.table === "support_email_outbox").row.body;
  assert.ok(outbox.includes(stored), "the email carries the stored text");
  assert.doesNotMatch(outbox, /\r/);
});

test("a desk reply to a closed ticket clears the close stamps", async () => {
  const { handler, db } = ticketFunction({
    admin: true,
    ticketRow: { ...ownTicket, status: "closed" },
  });
  const response = await handler(replyRequest());
  assert.equal(response.status, 200);
  const update = db.updates.filter((row) => row.table === "support_tickets").at(-1);
  assert.equal(update.row.status, "waiting_on_customer");
  assert.equal(update.row.closed_at, null, "a ticket cannot be closed and awaiting the customer");
  assert.equal(update.row.resolved_at, null);
});

test("a long thread shows its newest turns, oldest first", async () => {
  // Descending, the way the query asks for it: the newest 500 messages.
  const newestFirst = [
    { id: "m3", author_role: "agent", body: "third", internal: false, created_at: "2026-12-07T12:00:00.000Z" },
    { id: "m2", author_role: "customer", body: "second", internal: false, created_at: "2026-12-07T11:00:00.000Z" },
    { id: "m1", author_role: "customer", body: "first", internal: false, created_at: "2026-12-07T10:00:00.000Z" },
  ];
  const { handler, db } = ticketFunction({
    ticketRow: ownTicket,
    tickets: { support_ticket_messages: newestFirst },
  });
  const response = await handler(new Request(
    `https://example.invalid/functions/v1/support-ticket?id=${ownTicket.id}&scope=org`,
  ));
  const payload = await response.json();
  assert.deepEqual(payload.messages.map((message) => message.body), ["first", "second", "third"]);

  const query = db.calls.filter((call) => call.table === "support_ticket_messages").at(-1);
  const order = query.filters.find((filter) => filter[0] === "order");
  assert.equal(order[1], "created_at");
  assert.equal(
    order[2].ascending,
    false,
    "asking for the oldest 500 silently stops showing new replies",
  );
  assert.equal(payload.messages_truncated, false);
});

test("a thread longer than the limit keeps the newest turns and says so", async () => {
  const many = Array.from({ length: 501 }, (_, index) => ({
    id: `m${index}`,
    author_role: index % 2 === 0 ? "customer" : "agent",
    body: `message ${index}`,
    internal: false,
    created_at: new Date(Date.UTC(2026, 11, 7, 12, 0, 0) - index * 60_000).toISOString(),
  }));
  const { handler } = ticketFunction({
    ticketRow: ownTicket,
    tickets: { support_ticket_messages: many },
  });
  const payload = await (await handler(new Request(
    `https://example.invalid/functions/v1/support-ticket?id=${ownTicket.id}&scope=org`,
  ))).json();

  assert.equal(payload.messages.length, 500);
  assert.equal(payload.messages_truncated, true);
  assert.equal(payload.messages[0].body, "message 499", "the oldest kept turn comes first");
  assert.equal(payload.messages.at(-1).body, "message 0", "the newest turn is still there");
  assert.equal(
    payload.messages.some((message) => message.body === "message 500"),
    false,
    "the oldest turn is the one that was dropped",
  );
});

test("reading a thread reports the read cursor it just set", async () => {
  const { handler, db } = ticketFunction({ admin: true, ticketRow: ownTicket });
  const response = await handler(new Request(
    `https://example.invalid/functions/v1/support-ticket?id=${ownTicket.id}&scope=desk`,
  ));
  const payload = await response.json();
  const update = db.updates.find((row) => row.table === "support_tickets" && "desk_read_at" in row.row);
  assert.ok(update, "the thread is marked read");
  assert.equal(payload.ticket.desk_read_at, update.row.desk_read_at);
});

test("the reply limit is one firm-wide count, not a list of ticket ids", async () => {
  const seed = (count) => Array.from({ length: count }, (_, index) => ({
    id: `m${index}`, author_role: "customer", body: "message", internal: false,
  }));

  const busy = ticketFunction({
    ticketRow: ownTicket,
    tickets: { support_ticket_messages: seed(60) },
  });
  const refused = await busy.handler(new Request(
    "https://example.invalid/functions/v1/support-ticket?scope=org",
    {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: ownTicket.id, action: "reply", body: "Any news on this?" }),
    },
  ));
  assert.equal(refused.status, 429);
  assert.equal(busy.db.inserts.length, 0);

  const countQuery = busy.db.calls.find((call) => call.table === "support_ticket_messages");
  assert.ok(
    countQuery.filters.some((filter) => filter[0] === "eq" &&
      filter[1] === "support_tickets.org_id" && filter[2] === "org-A"),
    "the firm filter is applied to the embedded ticket",
  );
  assert.equal(
    countQuery.filters.some((filter) => filter[0] === "in"),
    false,
    "no list of ids in the URL, so the count cannot silently fail",
  );

  const roomy = ticketFunction({
    ticketRow: ownTicket,
    tickets: { support_ticket_messages: seed(59) },
    env: configuredEnv,
    fetchImpl: async () => new Response("{}", { status: 200 }),
  });
  const allowed = await roomy.handler(new Request(
    "https://example.invalid/functions/v1/support-ticket?scope=org",
    {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: ownTicket.id, action: "reply", body: "Any news on this?" }),
    },
  ));
  assert.equal(allowed.status, 200);
});

test("an unreadable reply limit refuses the reply instead of allowing it", async () => {
  const { handler, db } = ticketFunction({
    ticketRow: ownTicket,
    options: {
      selectError: (table) => (table === "support_ticket_messages" ? { message: "boom" } : null),
    },
  });
  const response = await handler(new Request(
    "https://example.invalid/functions/v1/support-ticket?scope=org",
    {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ id: ownTicket.id, action: "reply", body: "Any news on this?" }),
    },
  ));
  assert.equal(response.status, 500);
  assert.equal(db.inserts.length, 0, "no message is stored behind an unknown limit");
});

test("the customer never sees which operator a ticket is assigned to", async () => {
  const inboxRow = {
    ...ownTicket,
    org_name: "Sharma & Co",
    assigned_email: "ops@example.com",
    last_body: "Please rebuild.",
    last_message_at: "2026-12-07T11:00:00.000Z",
  };
  const list = ticketsFunction({ tables: { support_ticket_inbox: [inboxRow] } });
  const payload = await (await list.handler(new Request(
    "https://example.invalid/functions/v1/support-tickets?scope=org",
  ))).json();
  assert.equal(payload.tickets[0].assigned_email, "");

  const thread = ticketFunction({
    ticketRow: { ...ownTicket, assigned_email: "ops@example.com" },
  });
  const detail = await (await thread.handler(new Request(
    `https://example.invalid/functions/v1/support-ticket?id=${ownTicket.id}&scope=org`,
  ))).json();
  assert.equal(detail.ticket.assigned_email, "");

  const desk = ticketsFunction({ admin: true, tables: { support_ticket_inbox: [inboxRow] } });
  const deskPayload = await (await desk.handler(new Request(
    "https://example.invalid/functions/v1/support-tickets?scope=desk",
  ))).json();
  assert.equal(deskPayload.tickets[0].assigned_email, "ops@example.com");
});

test("an unknown assignee filter is refused, not quietly ignored", async () => {
  const { handler } = ticketsFunction();
  const response = await handler(new Request(
    "https://example.invalid/functions/v1/support-tickets?scope=org&assigned=someone",
  ));
  assert.equal(response.status, 400);
});

test("the mine filter matches the assignee whatever its capitalisation", async () => {
  const { handler, db } = ticketsFunction({ admin: true });
  await handler(new Request(
    "https://example.invalid/functions/v1/support-tickets?scope=desk&assigned=me",
  ));
  const inbox = db.calls.filter((call) => call.table === "support_ticket_inbox");
  for (const call of inbox) {
    assert.deepEqual(
      call.filters.find((filter) => filter[1] === "assigned_email"),
      ["ilike", "assigned_email", "ca@sharma.example"],
    );
  }
});

test("search text is quoted and carries no wildcards", async () => {
  const { handler, db } = ticketsFunction();
  await handler(new Request(
    "https://example.invalid/functions/v1/support-tickets?scope=org&q=" +
      encodeURIComponent("SR_100%,(x)"),
  ));
  const inbox = db.calls.find((call) => call.table === "support_ticket_inbox");
  const expression = inbox.filters.find((filter) => filter[0] === "or")[1];
  assert.equal(
    expression,
    'subject.ilike."%SR 100 x%",reference.ilike."%SR 100 x%",org_name.ilike."%SR 100 x%"',
  );
});

test("a ticket whose first message could not be saved is taken back out", async () => {
  const { handler, db } = ticketsFunction({
    options: {
      insertError: (table) => (table === "support_ticket_messages" ? { message: "constraint" } : null),
    },
  });
  const response = await handler(new Request(
    "https://example.invalid/functions/v1/support-tickets",
    {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({
        subject: "Invoice not read", body: "The August invoice came back empty.",
        category: "documents", consent: true,
      }),
    },
  ));
  assert.equal(response.status, 500);
  assert.equal(db.inserts.filter((row) => row.table === "support_tickets").length, 1);
  assert.equal(db.deletes.length, 1, "the empty thread is removed again");
  assert.equal(db.deletes[0].table, "support_tickets");
  assert.equal(
    db.inserts.filter((row) => row.table === "support_email_outbox").length,
    0,
    "the desk is not emailed about a ticket that does not exist",
  );
});

test("support-mail accepts the exact secret and nothing close to it", async () => {
  const handler = loadFunction("supabase/functions/support-mail/index.ts", {
    "../_shared/auth.ts": {
      describeCaller: async () => ({ supabase: {}, user: customer, admin: false }),
      serviceClient: () => fakeDb({ support_email_outbox: [] }),
    },
    "../_shared/cors.ts": cors,
    "../_shared/mailer.ts": mailer,
  }, {}, (name) => (name === "SUPPORT_MAIL_SECRET" ? "s3cret-token" : undefined));

  const call = (authorization) => handler(new Request(
    "https://example.invalid/functions/v1/support-mail",
    { method: "POST", headers: authorization ? { Authorization: authorization } : {} },
  ));
  assert.equal((await call("Bearer s3cret-token")).status, 200);
  assert.equal((await call("Bearer s3cret-toke")).status, 403);
  assert.equal((await call("Bearer S3CRET-TOKEN")).status, 403);
  assert.equal((await call("")).status, 403);
});

test("a close that changes nothing still reports the delivery shape the desk reads", async () => {
  const { handler } = ticketFunction({
    admin: true,
    ticketRow: { ...ownTicket, status: "closed" },
  });
  const payload = await (await handler(new Request(deskReply, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ id: ownTicket.id, action: "close" }),
  }))).json();
  assert.equal(payload.status, "closed");
  assert.equal(payload.email.state, "none");
  assert.equal(payload.email_queued, false);
});

test("a reference collision is retried instead of failing the customer", async () => {
  let ticketInserts = 0;
  const { handler, db } = ticketsFunction({
    uuids: [
      "aaaaaaaa-1111-4222-8333-444444444444",
      "bbbbbbbb-1111-4222-8333-444444444444",
    ],
    options: {
      insertError: (table) => {
        if (table !== "support_tickets") return null;
        ticketInserts += 1;
        return ticketInserts === 1
          ? { code: "23505", message: "duplicate key value violates unique constraint" }
          : null;
      },
    },
  });
  const response = await handler(new Request(
    "https://example.invalid/functions/v1/support-tickets",
    {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({
        subject: "Invoice not read",
        body: "The August invoice came back empty.",
        category: "documents",
        consent: true,
      }),
    },
  ));
  assert.equal(response.status, 201, "a taken reference is retried, not a 500");
  const payload = await response.json();
  assert.equal(payload.reference, "SR-BBBBBBBB");
  assert.equal(payload.ticket.id, "bbbbbbbb-1111-4222-8333-444444444444");

  const stored = db.inserts.filter((row) => row.table === "support_tickets");
  assert.equal(stored.length, 1);
  assert.equal(stored[0].row.reference, "SR-BBBBBBBB");
  assert.equal(
    db.inserts.find((row) => row.table === "support_ticket_messages").row.ticket_id,
    "bbbbbbbb-1111-4222-8333-444444444444",
    "the message points at the ticket that was actually created",
  );
});

test("a second collision is reported, not swallowed", async () => {
  const { handler, db } = ticketsFunction({
    uuids: [
      "aaaaaaaa-1111-4222-8333-444444444444",
      "bbbbbbbb-1111-4222-8333-444444444444",
    ],
    options: {
      insertError: (table) =>
        table === "support_tickets" ? { code: "23505", message: "duplicate key value" } : null,
    },
  });
  const response = await handler(new Request(
    "https://example.invalid/functions/v1/support-tickets",
    {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({
        subject: "Invoice not read",
        body: "The August invoice came back empty.",
        category: "documents",
        consent: true,
      }),
    },
  ));
  assert.equal(response.status, 500);
  assert.equal(db.inserts.length, 0);
  assert.equal(db.deletes.length, 0, "nothing was created, so nothing is removed");
});
