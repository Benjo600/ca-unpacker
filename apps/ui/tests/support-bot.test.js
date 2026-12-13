"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {
  SUGGESTIONS,
  MAX_MESSAGE,
  ASK_TIMEOUT_MS,
  truncate,
  buildEscalationSummary,
  withTimeout,
  chatShouldCloseForFocus,
  init,
  isOpen,
  close,
} = require("../support-bot.js");

const UI_DIR = path.join(__dirname, "..");
const html = fs.readFileSync(path.join(UI_DIR, "index.html"), "utf8");

/* --- pure helpers ------------------------------------------------------- */

assert.equal(truncate("hello", 10), "hello");
assert.equal(truncate("  hello  ", 10), "hello");
const clipped = truncate("abcdefghij".repeat(5), 12);
assert.equal(clipped.length, 12);
assert.ok(clipped.endsWith("…"));

assert.ok(Array.isArray(SUGGESTIONS) && SUGGESTIONS.length >= 5);
for (const item of SUGGESTIONS) {
  assert.equal(typeof item, "string");
  assert.ok(item.trim().length > 5);
}

/* The summary must carry only what the customer typed. */
const messages = [
  { role: "user", text: "my GSTR-2B import fails on the third file" },
  { role: "assistant", text: "a long assistant answer that must not be sent" },
  { role: "user", text: "ok now the export is empty" },
  { role: "assistant", text: "another long assistant answer" },
];
const summary = buildEscalationSummary(messages);
assert.ok(summary.includes("GSTR-2B"), "summary keeps the customer's words");
assert.ok(summary.includes("export is empty"), "summary keeps the latest question");
assert.ok(!summary.includes("assistant answer"), "summary never includes bot replies");

const capped = buildEscalationSummary(
  [{ role: "user", text: "word ".repeat(400) }],
  300,
);
assert.ok(capped.length <= 300, "summary is capped");

assert.equal(buildEscalationSummary([]), "");
assert.equal(
  buildEscalationSummary([{ role: "assistant", text: "only bot words" }]),
  "",
);

/* The chat must never send more than the bridge accepts. */
assert.ok(MAX_MESSAGE <= 1200);
assert.ok(buildEscalationSummary(messages, 1500).length <= 1500);

/* --- index.html wiring -------------------------------------------------- */

for (const id of [
  "chat-launcher",
  "chat-panel",
  "chat-messages",
  "chat-suggestions",
  "chat-typing",
  "chat-input",
  "chat-send",
  "chat-consent",
  "chat-new",
  "chat-close",
]) {
  assert.ok(html.includes(`id="${id}"`), `index.html must contain #${id}`);
}
assert.ok(
  html.includes('href="support-bot.css"'),
  "index.html must load support-bot.css",
);
assert.ok(
  html.includes('src="support-bot.js" defer'),
  "index.html must load support-bot.js",
);

/* The composer must cap what the customer can type. */
assert.ok(html.includes('maxlength="1200"'), "composer caps input length");

/* --- the "Thinking…" line is only there while a question is pending ------ */

// `display: inline-flex` used to beat the browser's [hidden] rule, so the line
// sat under every finished answer.
assert.ok(
  /<p id="chat-typing"[^>]*\shidden(\s|>)/.test(html),
  "the typing line starts hidden"
);
const botCss = fs.readFileSync(path.join(UI_DIR, "support-bot.css"), "utf8");
assert.match(
  botCss,
  /\.chat-typing\[hidden\]\s*\{\s*display:\s*none;?\s*\}/,
  "the typing line actually hides when the attribute is set"
);

// ---- minimal DOM so the widget itself can be driven in node --------------

function classListFor(element) {
  const read = () => String(element.className || "").split(/\s+/).filter(Boolean);
  const write = (names) => {
    element.className = names.join(" ");
  };
  return {
    add(name) {
      const names = read();
      if (!names.includes(name)) names.push(name);
      write(names);
    },
    remove(name) {
      write(read().filter((item) => item !== name));
    },
    contains(name) {
      return read().includes(name);
    },
    toggle(name, force) {
      const on = force === undefined ? !this.contains(name) : Boolean(force);
      if (on) this.add(name);
      else this.remove(name);
      return on;
    },
  };
}

function makeElement(tag) {
  const element = {
    tagName: String(tag || "div").toUpperCase(),
    id: "",
    className: "",
    textContent: "",
    innerHTML: "",
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    type: "",
    style: {},
    dataset: {},
    children: [],
    listeners: {},
    scrollTop: 0,
    scrollHeight: 0,
    attrs: {},
    setAttribute(name, value) {
      this.attrs[name] = String(value);
    },
    getAttribute(name) {
      return Object.prototype.hasOwnProperty.call(this.attrs, name)
        ? this.attrs[name]
        : null;
    },
    removeAttribute(name) {
      delete this.attrs[name];
    },
    addEventListener(type, handler) {
      (this.listeners[type] = this.listeners[type] || []).push(handler);
    },
    dispatch(type, event) {
      for (const handler of this.listeners[type] || []) handler(event || { type });
    },
    append(...kids) {
      for (const kid of kids) this.children.push(kid);
    },
    remove() {
      this.removed = true;
    },
    focus() {
      this.focused = (this.focused || 0) + 1;
    },
    contains(target) {
      return target === this || this.children.includes(target);
    },
    querySelector() {
      return null;
    },
  };
  element.classList = classListFor(element);
  return element;
}

function withFakeChat(api, run) {
  const ids = {};
  for (const id of [
    "chat-launcher",
    "chat-panel",
    "chat-close",
    "chat-new",
    "chat-messages",
    "chat-suggestions",
    "chat-typing",
    "chat-input",
    "chat-send",
    "chat-consent",
    "chat-privacy",
  ]) {
    ids[id] = makeElement(id === "chat-input" ? "textarea" : "div");
    ids[id].id = id;
  }
  ids["chat-typing"].hidden = true;
  ids["chat-panel"].className = "chat-panel hidden";
  ids["chat-typing"].className = "chat-typing";
  ids["chat-input"].className = "";
  ids["chat-input"].tagName = "TEXTAREA";

  const documentEvents = {};
  global.document = {
    activeElement: null,
    readyState: "complete",
    getElementById(id) {
      return ids[id] || null;
    },
    createElement(tag) {
      const element = makeElement(tag);
      element.tagName = String(tag).toUpperCase();
      return element;
    },
    addEventListener(type, handler) {
      (documentEvents[type] = documentEvents[type] || []).push(handler);
    },
  };
  global.window = { pywebview: { api } };
  return Promise.resolve()
    .then(() => run({ ids, documentEvents }))
    .finally(() => {
      delete global.document;
      delete global.window;
    });
}

async function main() {
  // A question that never gets an answer gives up, instead of pinning the
  // typing line on screen for the rest of the session.
  let timedOut = false;
  await withTimeout(
    new Promise(() => {}),
    10,
    () => {
      timedOut = true;
    }
  ).then(
    () => assert.fail("a hanging call must not resolve"),
    (error) => assert.equal(error.message, "timeout")
  );
  assert.equal(timedOut, true);
  assert.ok(ASK_TIMEOUT_MS >= 5000, "the real timeout is long enough to be fair");

  // The drawer gives way when the user starts typing in a real field, and only
  // then: a click inside the drawer, or a closed drawer, changes nothing.
  assert.equal(chatShouldCloseForFocus({ open: true, insidePanel: false, tagName: "INPUT" }), true);
  assert.equal(chatShouldCloseForFocus({ open: true, insidePanel: false, tagName: "textarea" }), true);
  assert.equal(chatShouldCloseForFocus({ open: true, insidePanel: false, tagName: "SELECT" }), true);
  assert.equal(chatShouldCloseForFocus({ open: true, insidePanel: true, tagName: "INPUT" }), false);
  assert.equal(chatShouldCloseForFocus({ open: false, insidePanel: false, tagName: "INPUT" }), false);
  assert.equal(chatShouldCloseForFocus({ open: true, insidePanel: false, tagName: "BUTTON" }), false);
  assert.equal(chatShouldCloseForFocus({ open: true, insidePanel: false, tagName: "A" }), false);
  assert.equal(chatShouldCloseForFocus(), false);

  // ---- the widget: success, failure and timeout all clear "Thinking…" ----

  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "c1", messages: [] }),
      support_bot_ask: async () => ({
        ok: true,
        reply: { text: "Open a client, then Add files.", topic: "import" },
      }),
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({ askTimeoutMs: 80 });
      assert.ok(bot, "the widget initialises against the markup");

      await bot.open();
      assert.equal(bot.isOpen(), true);
      assert.equal(bot.typing(), false, "opening the drawer is not a pending question");

      const answer = bot.ask("How do I import a file?");
      assert.equal(bot.typing(), true, "the line shows while the answer is pending");
      await answer;
      assert.equal(bot.typing(), false, "a successful answer clears it");
      assert.equal(ids["chat-typing"].hidden, true);

      // Closing hides the drawer and parks focus back on the launcher.
      bot.close();
      assert.equal(bot.isOpen(), false);
      assert.equal(ids["chat-typing"].hidden, true);
      assert.ok(ids["chat-launcher"].focused >= 1, "closing returns focus to the launcher");
    }
  );

  // A failed call clears the line and says so.
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "c2", messages: [] }),
      support_bot_ask: async () => {
        throw new Error("bridge down");
      },
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({ askTimeoutMs: 80 });
      await bot.open();
      await bot.ask("Why did the export fail?");
      assert.equal(bot.typing(), false, "a failure clears the pending line");
      const last = ids["chat-messages"].children.slice(-1)[0];
      assert.equal(last.className.includes("error"), true);
    }
  );

  // A bridge call that never settles is timed out, and the line is cleared.
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "c3", messages: [] }),
      support_bot_ask: () => new Promise(() => {}),
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({ askTimeoutMs: 15 });
      await bot.open();
      await bot.ask("Anyone there?");
      assert.equal(bot.typing(), false, "a timeout clears the pending line");
      const last = ids["chat-messages"].children.slice(-1)[0];
      assert.ok(
        last.textContent.toLowerCase().includes("too long"),
        "the timeout tells the customer what happened"
      );
    }
  );

  // Navigation can close the drawer even when nothing inside it was touched.
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "c4", messages: [] }),
      support_bot_set_consent: () => {},
    },
    async () => {
      const bot = init({ askTimeoutMs: 50 });
      await bot.open();
      assert.equal(isOpen(), true);
      close();
      assert.equal(isOpen(), false, "the shared close reaches the live drawer");
    }
  );

  // ---- the escalation card: a real tick, and a reference or nothing --------
  //
  // The customer only learns a request was saved from a reference number, so the
  // panel must never show one it was not given, must never leave Send disabled
  // after a failure, and must never send anything with an unticked box.

  function findAll(node, predicate, out) {
    const found = out || [];
    for (const kid of (node && node.children) || []) {
      if (predicate(kid)) found.push(kid);
      findAll(kid, predicate, found);
    }
    return found;
  }

  function byTag(tag) {
    return (node) => node.tagName === String(tag).toUpperCase();
  }

  async function openCard(bot, ids) {
    await bot.open();
    await bot.ask("The export is empty and nothing happens.");
    const chip = findAll(ids["chat-messages"], (node) =>
      node.tagName === "BUTTON" && node.textContent === "Contact support"
    ).slice(-1)[0];
    assert.ok(chip, "an answer that is not certain offers a person");
    chip.dispatch("click");
    const card = ids["chat-messages"].children.slice(-1)[0];
    return {
      card,
      send: findAll(card, (node) => node.tagName === "BUTTON" && node.textContent === "Send request")[0],
      box: findAll(card, (node) => node.tagName === "INPUT" && node.type === "checkbox")[0],
      line: findAll(card, (node) => node.className === "chat-reference")[0],
    };
  }

  function uncertainAnswer() {
    return {
      ok: true,
      reply: { text: "I don't know that one well enough.", offer_support: true },
    };
  }

  // An unticked box sends nothing at all.
  let escalateCalls = 0;
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "e1", messages: [] }),
      support_bot_ask: async () => uncertainAnswer(),
      support_bot_escalate: async () => {
        escalateCalls += 1;
        return { ok: true, reference: "SR-DEADBEEF" };
      },
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({});
      const { send, box, line } = await openCard(bot, ids);
      assert.ok(send && box && line, "the card has a Send button, a tick and a status line");
      send.dispatch("click");
      await new Promise((resolve) => setImmediate(resolve));
      assert.equal(escalateCalls, 0, "nothing is sent without the tick");
      assert.match(line.textContent, /tick the consent box/i);
      assert.equal(send.disabled, false, "the customer can tick the box and try again");
    }
  );

  // A refused send says why, and the buttons come back.
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "e2", messages: [] }),
      support_bot_ask: async () => uncertainAnswer(),
      support_bot_escalate: async () => ({
        ok: false,
        reference: "",
        error: "You have sent several requests today. Please wait before sending another.",
      }),
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({});
      const { send, box, line } = await openCard(bot, ids);
      box.checked = true;
      send.dispatch("click");
      await new Promise((resolve) => setImmediate(resolve));
      assert.match(line.textContent, /^Not sent:/);
      assert.match(line.textContent, /several requests today/);
      assert.equal(send.disabled, false);
      assert.equal(send.removed, undefined, "a failed send keeps the card usable");
    }
  );

  // A bridge call that never settles does not leave Send disabled for ever.
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "e3", messages: [] }),
      support_bot_ask: async () => uncertainAnswer(),
      support_bot_escalate: () => new Promise(() => {}),
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({ escalateTimeoutMs: 20 });
      const { send, box, line } = await openCard(bot, ids);
      box.checked = true;
      send.dispatch("click");
      assert.equal(line.textContent, "Sending…");
      await new Promise((resolve) => setTimeout(resolve, 60));
      assert.match(line.textContent, /could not confirm/i);
      assert.match(line.textContent, /keeps one reference and one ticket/i);
      assert.equal(send.disabled, false);
    }
  );

  // A reference is shown only when the server gave one.
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "e4", messages: [] }),
      support_bot_ask: async () => uncertainAnswer(),
      support_bot_escalate: async () => ({ ok: true, reference: "SR-AB12CD34" }),
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({});
      const { send, box, line } = await openCard(bot, ids);
      box.checked = true;
      send.dispatch("click");
      await new Promise((resolve) => setImmediate(resolve));
      assert.match(line.textContent, /Request saved\. Reference SR-AB12CD34/);
      assert.equal(send.removed, true, "the card stops offering to send twice");
    }
  );

  // "ok" without a reference is not a saved request.
  await withFakeChat(
    {
      support_bot_open: async () => ({ ok: true, conversation_id: "e5", messages: [] }),
      support_bot_ask: async () => uncertainAnswer(),
      support_bot_escalate: async () => ({ ok: true, reference: "" }),
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({});
      const { send, box, line } = await openCard(bot, ids);
      box.checked = true;
      send.dispatch("click");
      await new Promise((resolve) => setImmediate(resolve));
      assert.match(line.textContent, /treat it as not sent/i);
      assert.doesNotMatch(line.textContent, /Request saved/);
      assert.equal(send.disabled, false);
    }
  );
}

main()
  .then(() => {
    console.log("support-bot behavior tests passed");
  })
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
