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

// ---- the panel's own layout keeps the composer inside the window ---------
// The suggestions list used to be unconstrained and pushed the privacy note
// and composer below the window edge on first open and after New. Every
// region is now part of one bounded column and each scrolling region can
// shrink; the privacy text wraps instead of clipping.
function cssRule(source, selector) {
  const escaped = selector.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = source.match(new RegExp("(?:^|\\n)" + escaped + "\\s*\\{([^}]*)\\}"));
  return match ? match[1] : "";
}
const chatPanelCss = cssRule(botCss, ".chat-panel");
assert.match(chatPanelCss, /display:\s*flex/, "panel is a flex column");
assert.match(chatPanelCss, /flex-direction:\s*column/, "panel stacks its regions");
assert.match(chatPanelCss, /max-height:\s*min\(460px,\s*calc\(100vh - 24px\)\)/, "panel is bounded by the viewport");
assert.match(chatPanelCss, /overflow:\s*hidden/, "panel never paints its children outside its sheet");
assert.match(cssRule(botCss, ".chat-head"), /flex:\s*0 0 auto/, "header stays in view");
const chatMessagesCss = cssRule(botCss, ".chat-messages");
assert.match(chatMessagesCss, /flex:\s*1 1 auto/, "messages take the leftover height");
assert.match(chatMessagesCss, /min-height:\s*0/, "messages can shrink and scroll");
assert.match(chatMessagesCss, /overflow-y:\s*auto/, "messages scroll inside their region");
const chatSuggestionsCss = cssRule(botCss, ".chat-suggestions");
assert.match(chatSuggestionsCss, /flex:\s*0 1 auto/, "suggestions can give way to messages");
assert.match(chatSuggestionsCss, /min-height:\s*0/, "suggestions can shrink");
assert.match(chatSuggestionsCss, /max-height:\s*min\(168px,\s*32vh\)/, "suggestions have a bounded height");
assert.match(chatSuggestionsCss, /overflow-y:\s*auto/, "suggestions scroll inside their own region");
assert.match(cssRule(botCss, ".chat-suggestions:empty"), /display:\s*none/, "empty suggestion strip takes no space");
const chatPrivacyCss = cssRule(botCss, ".chat-privacy");
assert.match(chatPrivacyCss, /flex:\s*0 0 auto/, "privacy note stays in view");
assert.match(chatPrivacyCss, /overflow-wrap:\s*anywhere/, "privacy sentence wraps instead of clipping horizontally");
assert.match(cssRule(botCss, ".chat-privacy label > span"), /min-width:\s*0/, "privacy text can shrink inside the label");
assert.match(cssRule(botCss, ".chat-composer"), /flex:\s*0 0 auto/, "composer stays in view");
assert.match(cssRule(botCss, ".chat-composer textarea"), /min-width:\s*0/, "composer textarea can shrink");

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
  // `clearNode` empties a node by setting innerHTML; the stand-in must drop
  // its children there too, otherwise a refreshed list looks duplicated.
  Object.defineProperty(element, "innerHTML", {
    configurable: true,
    get() {
      return element._innerHTML || "";
    },
    set(value) {
      element._innerHTML = String(value);
      if (!value) element.children = [];
    },
  });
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

  // Welcome suggestions are direct children of the one scrolling region, and
  // New restores the fresh welcome plus a focused, enabled composer.
  await withFakeChat(
    {
      support_bot_open: async () => ({
        ok: true,
        conversation_id: "s1",
        messages: [],
        welcome: { text: "Welcome", suggestions: ["First prompt?", "Second prompt?"] },
      }),
      support_bot_new_conversation: async () => ({
        conversation_id: "s2",
        welcome: { text: "Fresh welcome", suggestions: ["Again one?", "Again two?"] },
      }),
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({});
      await bot.open();
      const firstChips = ids["chat-suggestions"].children;
      assert.equal(firstChips.length, 2, "welcome shows every suggestion");
      assert.ok(
        firstChips.every((chip) => chip.tagName === "BUTTON" && chip.className === "chat-chip"),
        "chips are appended directly to the suggestion region"
      );
      assert.equal(
        firstChips.some((chip) => String(chip.className).includes("chat-suggestions")),
        false,
        "no nested suggestion row doubles the region"
      );
      assert.equal(ids["chat-input"].disabled, false, "composer is ready on first open");
      const focusedBefore = ids["chat-input"].focused || 0;
      bot.newConversation();
      await new Promise((resolve) => setImmediate(resolve));
      const freshChips = ids["chat-suggestions"].children;
      assert.equal(freshChips.length, 2, "New restores the suggestion chips");
      assert.equal(freshChips[0].tagName, "BUTTON");
      assert.equal(freshChips[0].textContent, "Again one?");
      assert.equal(ids["chat-input"].disabled, false, "New leaves the composer usable");
      assert.ok(
        (ids["chat-input"].focused || 0) > focusedBefore,
        "New returns focus to the composer"
      );
      assert.equal(
        ids["chat-messages"].children.some((node) => String(node.textContent).includes("Fresh welcome")),
        true,
        "New shows the fresh welcome message"
      );
    }
  );

  // Every send path clears the composer at once, a pending question cannot be
  // sent twice by a second click, and New drops any draft without waiting.
  const flush = async () => {
    for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setImmediate(resolve));
  };
  let askCalls = [];
  let resolveAsk = null;
  let resolveNew = null;
  let newCalls = 0;
  await withFakeChat(
    {
      support_bot_open: async () => ({
        ok: true,
        conversation_id: "draft-1",
        messages: [],
        welcome: { text: "Welcome", suggestions: ["First prompt?", "Second prompt?"] },
      }),
      support_bot_ask: (payload) => {
        askCalls.push(payload.text);
        return new Promise((resolve) => {
          resolveAsk = () => resolve({ ok: true, reply: { text: "Answer to " + payload.text } });
        });
      },
      support_bot_new_conversation: () => {
        newCalls += 1;
        return new Promise((resolve) => {
          resolveNew = () =>
            resolve({ conversation_id: "draft-2", welcome: { text: "Fresh welcome", suggestions: ["Next prompt?"] } });
        });
      },
      support_bot_set_consent: () => {},
    },
    async ({ ids }) => {
      const bot = init({ askTimeoutMs: 500 });
      await bot.open();

      // Send button: clears immediately, renders answer, second click is ignored.
      ids["chat-input"].value = "  How much does the subscription cost?  ";
      ids["chat-send"].dispatch("click");
      assert.equal(ids["chat-input"].value, "", "Send button clears the composer immediately");
      assert.deepEqual(askCalls, ["How much does the subscription cost?"], "Send trims and submits once");
      assert.equal(ids["chat-send"].disabled, true, "composer is busy while the answer is pending");
      ids["chat-send"].dispatch("click");
      assert.equal(askCalls.length, 1, "a second Send click while pending does not duplicate the question");
      resolveAsk();
      await flush();
      assert.equal(ids["chat-send"].disabled, false, "composer unlocks after the answer");
      assert.equal(ids["chat-input"].value, "", "composer stays empty after the answer arrives");
      const userBubbles = ids["chat-messages"].children.filter(
        (node) => String(node.className || "").includes("user") && node.textContent.includes("subscription cost")
      );
      assert.equal(userBubbles.length, 1, "the question appears exactly once");
      ids["chat-send"].dispatch("click");
      assert.equal(askCalls.length, 1, "an empty composer does not send the last question again");

      // Close/reopen does not bring the already-sent question back.
      bot.close();
      await bot.open();
      assert.equal(ids["chat-input"].value, "", "reopening does not restore a sent draft");

      // A suggestion chip goes through the same submit and clears any draft.
      ids["chat-input"].value = "unsent draft";
      const chip = ids["chat-suggestions"].children[0];
      assert.ok(chip, "welcome suggestion chip exists");
      chip.dispatch("click");
      assert.equal(ids["chat-input"].value, "", "suggestion chip clears the composer draft");
      assert.equal(askCalls.length, 2);
      assert.equal(askCalls[1], "First prompt?", "suggestion chip submits its own question");
      resolveAsk();
      await flush();

      // Enter submits once and clears; Shift+Enter leaves the draft intact.
      ids["chat-input"].value = "Enter question";
      ids["chat-input"].dispatch("keydown", { key: "Enter", shiftKey: false, preventDefault() {} });
      assert.equal(ids["chat-input"].value, "", "Enter clears the composer immediately");
      assert.equal(askCalls[2], "Enter question");
      resolveAsk();
      await flush();
      ids["chat-input"].dispatch("keydown", { key: "Enter", shiftKey: false, preventDefault() {} });
      assert.equal(askCalls.length, 3, "pressing Enter on an empty composer sends nothing");
      ids["chat-input"].value = "line one";
      ids["chat-input"].dispatch("keydown", { key: "Enter", shiftKey: true, preventDefault() {} });
      assert.equal(ids["chat-input"].value, "line one", "Shift+Enter keeps the draft");
      assert.equal(askCalls.length, 3, "Shift+Enter does not submit");

      // New clears the draft and focuses the placeholder before the bridge replies.
      ids["chat-input"].value = "leftover question";
      const focusedBeforeNew = ids["chat-input"].focused || 0;
      ids["chat-new"].dispatch("click");
      assert.equal(ids["chat-input"].value, "", "New clears the composer draft immediately");
      assert.equal(newCalls, 1, "New asks the bridge for a fresh conversation");
      assert.ok(
        (ids["chat-input"].focused || 0) > focusedBeforeNew,
        "New focuses the empty composer"
      );
      resolveNew();
      await flush();
      assert.equal(ids["chat-input"].value, "", "draft stays cleared after New completes");
      assert.equal(ids["chat-suggestions"].children[0].textContent, "Next prompt?");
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
