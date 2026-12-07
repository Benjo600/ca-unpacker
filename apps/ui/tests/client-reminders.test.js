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
  const api = {
    client_reminder_view: async () => ({ ok: true, configured: true }),
    client_reminder_preview: async (period, recipient, items) => {
      calls.push(["preview", period, recipient, ...items]);
      return { ok: true, token: "test", to: recipient, from: "firm@example.com", subject: "Request", text: "Bank statement" };
    },
    client_reminder_send: async (token, confirmed) => {
      calls.push(["send", token, confirmed]);
      return { ok: true, configured: true, task: { status: "waiting", recipient: "client@example.com", items: ["Bank statement"] } };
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
  await content.all().find(n => n.textContent === "Approve and send").click();
  assert.deepEqual(calls[1], ["send", "test", true]);
  assert(content.all().some(n => /One follow-up/.test(n.textContent)));
});
