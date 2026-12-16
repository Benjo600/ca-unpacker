const { test } = require("node:test");
const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { runInNewContext } = require("node:vm");
const { join } = require("node:path");
const source = readFileSync(join(__dirname, "../client-reminders.js"), "utf8");

function node(tag = "") {
  return {
    tag, children: [], style: {}, classList: { add() {}, toggle() {} },
    attrs: {}, textContent: "",
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; },
    setAttribute(name, value) { this.attrs[name] = value; },
    addEventListener(name, fn) { this[name] = fn; },
    all() { return this.children.flatMap(n => [n, ...(n.all?.() || [])]); },
    querySelectorAll(tag) { return this.all().filter(n => n.tag === tag); },
    querySelector() { return this.all().find(n => n.attrs && "data-reminder-status" in n.attrs); },
  };
}

test("shows the exact draft and sends only after a second explicit click", async () => {
  const section = node(), content = node(), calls = [];
  let completeSend;
  const sending = new Promise(resolve => { completeSend = resolve; });
  const api = {
    client_reminder_view: async () => ({ ok: true, configured: true }),
    client_reminder_preview: async (period, recipient, items) => {
      calls.push(["preview", period, recipient, ...items]);
      return { ok: true, token: "test", to: recipient, from: "firm@example.com", subject: "Request", text: "Bank statement" };
    },
    client_reminder_send: async (token, confirmed) => {
      calls.push(["send", token, confirmed]);
      return await sending;
    },
  };
  const window = { pywebview: { api }, addEventListener() {} };
  runInNewContext(source, { window, document: {
    createElement: node, createTextNode: (textContent) => ({ textContent }),
    getElementById: (id) => id === "client-reminder-block" ? section : content,
  }});
  await window.CAClientReminders.open(7, ["Bank statement", "Sales record"]);
  assert.deepEqual(calls, []);
  content.all().find(n => n.type === "email").value = "client@example.com";
  content.all().find(n => n.id === "request-item-0").checked = true;
  await content.all().find(n => n.textContent === "Preview email").click();
  assert.deepEqual(calls, [["preview", 7, "client@example.com", "Bank statement"]]);
  assert.match(content.all().find(n => n.tag === "pre").textContent, /To: client@example.com/);
  assert(content.all().some(n => /next signed-in, online session/.test(n.textContent)));
  const click = content.all().find(n => n.textContent === "Approve and send").click();
  assert.deepEqual(calls[1], ["send", "test", true]);
  assert.match(content.querySelector().textContent, /Acceptance is pending/);
  completeSend({ ok: true, configured: true, task: {
    status: "waiting", recipient: "client@example.com", items: ["Bank statement"], next_at: 1800000000,
  } });
  await click;
  assert(content.all().some(n => /accepted by the mail relay.*Inbox delivery is not confirmed.*follow-up is pending/.test(n.textContent)));
  assert(content.all().some(n => /Next eligible check \(local time\)/.test(n.textContent)));
});

test("Back restores only this reminder's form and lets staff preview a corrected recipient", async () => {
  const section = node(), content = node(), previews = [];
  const window = { pywebview: { api: {
    client_reminder_view: async () => ({ ok: true, configured: true }),
    client_reminder_preview: async (period, recipient, items) => {
      previews.push([period, recipient, ...items]);
      return { ok: true, token: "stub", to: recipient, from: "firm@example.com", subject: "Request", text: "Checklist" };
    },
    client_reminder_send: () => assert.fail("preview and Back must never send"),
  } }, addEventListener() {} };
  runInNewContext(source, { window, document: {
    createElement: node, createTextNode: (textContent) => ({ textContent }),
    getElementById: (id) => id === "client-reminder-block" ? section : content,
  } });
  const email = () => content.all().find(n => n.type === "email");
  const item = (index) => content.all().find(n => n.id === "request-item-" + index);
  const click = (label) => content.all().find(n => n.textContent === label).click();
  await window.CAClientReminders.open(7, ["Bank statement", "Sales record"]);
  email().value = "first@example.com";
  item(1).checked = true;
  await click("Preview email");
  click("Back");
  assert.equal(email().value, "first@example.com");
  assert.equal(item(0).checked, false);
  assert.equal(item(1).checked, true);
  email().value = "corrected@example.com";
  await click("Preview email");
  assert.deepEqual(previews, [[7, "first@example.com", "Sales record"], [7, "corrected@example.com", "Sales record"]]);
  await window.CAClientReminders.open(8, ["Bank statement", "Sales record"]);
  assert.equal(email().value, "");
  assert.equal(item(1).checked, false);
});


test("refresh is read-only and an ambiguous send never looks delivered or queued for retry", async () => {
  const section = node(), content = node();
  let status = "delivery_unknown";
  let reads = 0;
  const api = {
    client_reminder_view: async () => {
      reads += 1;
      return { ok: true, configured: true, task: { status, recipient: "client@example.com", items: [] } };
    },
    client_reminder_send: () => assert.fail("refresh must not send an email"),
  };
  const window = { pywebview: { api }, addEventListener() {} };
  runInNewContext(source, { window, document: {
    createElement: node, createTextNode: (textContent) => ({ textContent }),
    getElementById: (id) => id === "client-reminder-block" ? section : content,
  }});
  await window.CAClientReminders.open(7, ["Bank statement"]);
  assert(content.all().some(n => /acceptance is unconfirmed.*No automatic retry/.test(n.textContent)));
  status = "followed_up";
  await content.all().find(n => n.textContent === "Refresh status").click();
  assert.equal(reads, 2);
  assert(content.all().some(n => /Follow-up accepted.*Inbox delivery is not confirmed.*No further automatic emails/.test(n.textContent)));
});
