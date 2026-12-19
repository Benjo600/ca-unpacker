/* CA Unpacker — floating support assistant.
   The widget talks only to the desktop bridge's support_bot_* methods, which
   answer from a local verified knowledge base. It never touches files and
   never sends anything the customer has not typed and confirmed.

   Pure helpers are exported at the bottom so node tests can pin the wording
   and the escalation summary without a browser. */

(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  root.CASupportBot = api;
})(typeof window !== "undefined" ? window : globalThis, function () {
  "use strict";

  const CONVERSATION_KEY = "caUnpackerChatConversation";
  const MAX_MESSAGE = 1200;
  // A bridge call that never settles used to leave the "Thinking…" line on
  // screen for the rest of the session. A question now gives up after this
  // long and says so.
  const ASK_TIMEOUT_MS = 20000;
  // Sending a support request has one more job than answering a question — it
  // writes a ticket and queues an email — so it gets a longer leash. Without a
  // limit a hung call left "Send request" disabled and the customer waiting for
  // an answer that would never come.
  const ESCALATE_TIMEOUT_MS = 45000;

  function withTimeout(promise, ms, onTimeout) {
    const limit = Number(ms) > 0 ? Number(ms) : ASK_TIMEOUT_MS;
    let timer = null;
    const timeout = new Promise((resolve, reject) => {
      timer = setTimeout(() => {
        if (typeof onTimeout === "function") onTimeout();
        reject(new Error("timeout"));
      }, limit);
    });
    return Promise.race([Promise.resolve(promise), timeout]).finally(() => {
      if (timer) clearTimeout(timer);
    });
  }

  const SUGGESTIONS = [
    "How do I upload documents?",
    "Which file formats are supported?",
    "Can it read a scanned PDF?",
    "Why did my upload fail?",
    "Where are my Excel results?",
    "How does reconciliation work?",
    "How many files can I import in Starter?",
  ];

  function bridge() {
    return (typeof window !== "undefined" && window.pywebview && window.pywebview.api) || null;
  }

  // Set by init(); navigation closes the drawer through it so an open chat
  // never follows the user onto another screen.
  let current = null;

  // The chat is a drawer over the desk, not a modal, so it must give way the
  // moment the user starts typing into a real field. That is what keeps it from
  // sitting on top of the form they are working in.
  function chatShouldCloseForFocus(detail) {
    const d = detail || {};
    if (!d.open || d.insidePanel) return false;
    const tag = String(d.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "SELECT" || tag === "TEXTAREA";
  }

  function hasBridge(name) {
    const api = bridge();
    return Boolean(api && typeof api[name] === "function");
  }

  function truncate(text, limit) {
    const value = String(text || "").trim();
    if (value.length <= limit) return value;
    return value.slice(0, Math.max(0, limit - 1)).trimEnd() + "…";
  }

  /* The escalation summary is built only from what the customer typed, so the
     support team sees the question in the customer's own words. */
  function buildEscalationSummary(messages, limit) {
    const cap = limit || 1200;
    const lines = [];
    for (const item of messages || []) {
      if (item && item.role === "user" && item.text) {
        lines.push(truncate(item.text, 400));
      }
    }
    const summary = lines.join("\n");
    if (!summary) return "";
    if (summary.length <= cap) return summary;
    const clipped = summary.slice(summary.length - cap);
    const firstSpace = clipped.indexOf(" ");
    return (firstSpace > 0 ? clipped.slice(firstSpace + 1) : clipped).trim();
  }

  function storedConversation() {
    try {
      return String(window.localStorage.getItem(CONVERSATION_KEY) || "");
    } catch {
      return "";
    }
  }

  function saveConversation(id) {
    try {
      window.localStorage.setItem(CONVERSATION_KEY, String(id || ""));
    } catch {
      /* storage may be unavailable; the conversation still works in memory */
    }
  }

  function init(options) {
    if (typeof document === "undefined") return null;
    const opts = options || {};
    const launcher = document.getElementById("chat-launcher");
    const panel = document.getElementById("chat-panel");
    if (!launcher || !panel) return null;

    const closeBtn = document.getElementById("chat-close");
    const newBtn = document.getElementById("chat-new");
    const messagesEl = document.getElementById("chat-messages");
    const suggestionsEl = document.getElementById("chat-suggestions");
    const typingEl = document.getElementById("chat-typing");
    const inputEl = document.getElementById("chat-input");
    const sendBtn = document.getElementById("chat-send");
    const consentEl = document.getElementById("chat-consent");
    const privacyEl = document.getElementById("chat-privacy");

    let conversationId = storedConversation();
    let history = [];
    let busy = false;
    let escalated = false;
    const askTimeoutMs = Number(opts.askTimeoutMs) > 0 ? Number(opts.askTimeoutMs) : ASK_TIMEOUT_MS;
    const escalateTimeoutMs =
      Number(opts.escalateTimeoutMs) > 0 ? Number(opts.escalateTimeoutMs) : ESCALATE_TIMEOUT_MS;

    function clearNode(node) {
      if (node) node.innerHTML = "";
    }

    function setBusy(value) {
      busy = value;
      if (typingEl) typingEl.hidden = !value;
      if (sendBtn) sendBtn.disabled = value;
      if (inputEl) inputEl.disabled = value;
    }

    function bubble(kind, text) {
      const el = document.createElement("div");
      el.className = "chat-bubble" + (kind === "user" ? " user" : "") + (kind === "error" ? " error" : "");
      el.textContent = text;
      return el;
    }

    function append(node) {
      if (!messagesEl) return;
      messagesEl.append(node);
      messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    function stepsNode(steps) {
      if (!steps || !steps.length) return null;
      const list = document.createElement("ol");
      list.className = "chat-steps";
      for (const step of steps) {
        const li = document.createElement("li");
        li.textContent = step;
        list.append(li);
      }
      return list;
    }

    function chipsRow(values, onPick, className) {
      if (!values || !values.length) return null;
      const row = document.createElement("div");
      row.className = className || "chat-related";
      for (const value of values) {
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chat-chip";
        chip.textContent = typeof value === "string" ? value : value.question || value.label || "";
        chip.addEventListener("click", () => onPick(typeof value === "string" ? value : value.question || value.label));
        row.append(chip);
      }
      return row;
    }

    function assistantNode(reply) {
      const el = bubble("assistant", reply.text || "");
      const steps = stepsNode(reply.steps);
      if (steps) el.append(steps);
      if (reply.notice) {
        const note = document.createElement("span");
        note.className = "chat-note";
        note.textContent = reply.notice;
        el.append(note);
      }
      if (reply.related && reply.related.length) {
        const labels = reply.related.map((topic) => topic.label || topic);
        const row = chipsRow(labels, submit, "chat-related");
        if (row) el.append(row);
      }
      if (reply.offer_support && !escalated) {
        const row = chipsRow(["Contact support"], openEscalation);
        if (row) el.append(row);
      }
      if (reply.topic) {
        const source = document.createElement("span");
        source.className = "chat-source";
        // Provenance stays available to whoever supports the customer, but the
        // bubble says where the answer came from in words a CA can use. The
        // raw entries are source paths like apps/engine/recon_engine.py.
        const cited = Array.isArray(reply.sources) ? reply.sources.filter(Boolean) : [];
        source.textContent = "From the CA Unpacker help notes";
        if (cited.length) source.title = `Help note: ${cited.join(", ")}`;
        el.append(source);
      }
      return el;
    }

    function renderSuggestions(values) {
      clearNode(suggestionsEl);
      if (!values || !values.length || !suggestionsEl) return;
      // Chips belong directly to the scrolling suggestion region; nesting a
      // second `.chat-suggestions` row inside it doubled the padding and made
      // the list unconstrained.
      for (const value of values) {
        const label = typeof value === "string" ? value : (value && (value.question || value.label)) || "";
        if (!label) continue;
        const chip = document.createElement("button");
        chip.type = "button";
        chip.className = "chat-chip";
        chip.textContent = label;
        chip.addEventListener("click", () => submit(label));
        suggestionsEl.append(chip);
      }
      suggestionsEl.scrollTop = 0;
    }

    function renderHistory(messages) {
      clearNode(messagesEl);
      history = [];
      for (const item of messages || []) {
        if (!item || !item.text) continue;
        const kind = item.role === "user" ? "user" : "assistant";
        const node = kind === "user" ? bubble(kind, item.text) : assistantNode({
          text: item.text,
          steps: item.steps || [],
          related: [],
          notice: "",
          offer_support: false,
          topic: item.topic,
        });
        append(node);
        history.push({ role: kind, text: item.text, topic: item.topic || "" });
      }
    }

    function showWelcome(welcome) {
      if (!welcome || !welcome.text) return;
      append(assistantNode(welcome));
      renderSuggestions(welcome.suggestions || SUGGESTIONS);
    }

    async function open() {
      panel.classList.remove("hidden");
      launcher.setAttribute("aria-expanded", "true");
      clearNode(messagesEl);
      clearNode(suggestionsEl);
      escalated = false;
      if (privacyEl && consentEl) privacyEl.hidden = false;
      const api = bridge();
      if (!api || typeof api.support_bot_open !== "function") {
        append(bubble("assistant", "The support chat is not available in this build."));
        return;
      }
      setBusy(true);
      try {
        const state = await api.support_bot_open(conversationId || "");
        if (!state || !state.ok) {
          append(bubble("error", (state && state.error) || "The support chat could not open."));
          return;
        }
        conversationId = state.conversation_id || "";
        saveConversation(conversationId);
        if (consentEl) consentEl.checked = Boolean(state.ai_consent);
        renderHistory(state.messages || []);
        if (!(state.messages || []).length) showWelcome(state.welcome);
        else renderSuggestions(SUGGESTIONS);
      } catch {
        append(bubble("error", "The support chat could not open. Try again."));
      } finally {
        setBusy(false);
        if (inputEl) inputEl.focus();
      }
    }

    function close() {
      const wasOpen = !panel.classList.contains("hidden");
      panel.classList.add("hidden");
      launcher.setAttribute("aria-expanded", "false");
      setBusy(false);
      // Closing must give the page back, not park focus on a hidden drawer.
      if (wasOpen && typeof launcher.focus === "function") launcher.focus();
    }

    function isOpen() {
      return !panel.classList.contains("hidden");
    }

    function toggle() {
      if (panel.classList.contains("hidden")) open();
      else close();
    }

    async function ask(text) {
      const question = String(text || "").trim();
      if (!question || busy) return;
      append(bubble("user", question));
      history.push({ role: "user", text: question, topic: "" });
      renderSuggestions([]);
      setBusy(true);
      try {
        const api = bridge();
        if (!api || typeof api.support_bot_ask !== "function") {
          append(bubble("error", "This build cannot answer questions yet."));
          return;
        }
        const result = await withTimeout(
          api.support_bot_ask({
            conversation_id: conversationId,
            text: truncate(question, MAX_MESSAGE),
          }),
          askTimeoutMs
        );
        if (!result || !result.ok) {
          append(bubble("error", (result && result.error) || "Something went wrong. Try again."));
          return;
        }
        const reply = result.reply || {};
        append(assistantNode(reply));
        history.push({
          role: "assistant",
          text: reply.text || "",
          topic: reply.topic || "",
        });
        if (reply.suggestions && reply.suggestions.length) renderSuggestions(reply.suggestions);
        else if (!reply.topic) renderSuggestions(SUGGESTIONS.slice(0, 3));
      } catch (error) {
        // Success, failure and a timeout all land here, and every one of them
        // clears the pending line in the `finally` below.
        append(
          bubble(
            "error",
            error && error.message === "timeout"
              ? "That answer took too long. Ask again, or use the help topics above."
              : "That did not send. Check the app is running and try again."
          )
        );
      } finally {
        setBusy(false);
        if (inputEl) inputEl.focus();
      }
    }

    // One send path for the Send button, Enter, and every question chip. The
    // composer is emptied synchronously when the question is accepted, so a
    // second click cannot resend the same draft to the saved conversation.
    function submit(value) {
      if (busy) return false;
      const raw = value === undefined ? (inputEl ? inputEl.value : "") : value;
      const question = String(raw == null ? "" : raw).trim();
      if (!question) return false;
      if (inputEl) inputEl.value = "";
      ask(question);
      return true;
    }

    function newConversation() {
      // New starts a fresh question: any draft left in the composer belongs to
      // the old thread and must not linger after the reset.
      if (inputEl) {
        inputEl.value = "";
        inputEl.focus();
      }
      const api = bridge();
      if (!api || typeof api.support_bot_new_conversation !== "function") {
        clearNode(messagesEl);
        clearNode(suggestionsEl);
        renderSuggestions(SUGGESTIONS);
        return;
      }
      api
        .support_bot_new_conversation()
        .then((state) => {
          conversationId = (state && state.conversation_id) || "";
          saveConversation(conversationId);
          clearNode(messagesEl);
          clearNode(suggestionsEl);
          escalated = false;
          showWelcome((state && state.welcome) || { text: "How can I help?", suggestions: SUGGESTIONS });
          if (messagesEl) messagesEl.scrollTop = 0;
          if (inputEl) inputEl.focus();
        })
        .catch(() => {
          clearNode(messagesEl);
          clearNode(suggestionsEl);
          renderSuggestions(SUGGESTIONS);
        });
    }

    function openEscalation() {
      escalated = true;
      renderSuggestions([]);
      const card = document.createElement("div");
      card.className = "chat-escalate";

      const label = document.createElement("p");
      label.style.margin = "0";
      label.style.fontSize = "12px";
      label.textContent =
        "Send this conversation to the support team. Only the messages you typed and my replies go with it — never your documents.";
      card.append(label);

      const summaryLabel = document.createElement("label");
      summaryLabel.textContent = "What should the team focus on?";
      card.append(summaryLabel);

      const summary = document.createElement("textarea");
      summary.rows = 3;
      summary.value = buildEscalationSummary(history);
      card.append(summary);

      const emailLabel = document.createElement("label");
      emailLabel.textContent = "Email for a reply (optional)";
      card.append(emailLabel);

      const email = document.createElement("input");
      email.type = "email";
      card.append(email);

      const consentRow = document.createElement("label");
      consentRow.className = "chat-consent-row";
      const consentBox = document.createElement("input");
      consentBox.type = "checkbox";
      const consentText = document.createElement("span");
      consentText.textContent = "I agree to send this conversation to CA Unpacker support.";
      consentRow.append(consentBox, consentText);
      card.append(consentRow);

      const actions = document.createElement("div");
      actions.className = "chat-related";
      const send = document.createElement("button");
      send.type = "button";
      send.className = "chat-chip";
      send.textContent = "Send request";
      const copy = document.createElement("button");
      copy.type = "button";
      copy.className = "chat-chip";
      copy.textContent = "Copy instead";
      actions.append(send, copy);
      card.append(actions);

      const reference = document.createElement("p");
      reference.className = "chat-reference";
      reference.setAttribute("aria-live", "polite");

      function releaseButtons() {
        send.disabled = false;
        copy.disabled = false;
      }

      send.addEventListener("click", async () => {
        if (!consentBox.checked) {
          reference.textContent = "Please tick the consent box — nothing is sent without it.";
          return;
        }
        send.disabled = true;
        copy.disabled = true;
        reference.textContent = "Sending…";
        const api = bridge();
        if (!api || typeof api.support_bot_escalate !== "function") {
          reference.textContent =
            "This build cannot send support requests yet. Use 'Copy instead' and email the team.";
          releaseButtons();
          return;
        }
        let result = null;
        try {
          result = await withTimeout(
            api.support_bot_escalate({
              conversation_id: conversationId,
              summary: truncate(summary.value || buildEscalationSummary(history), 1500),
              email: email.value,
              // The tick, not a constant: nothing is sent unless the box is on.
              consent: Boolean(consentBox.checked),
            }),
            escalateTimeoutMs
          );
        } catch (error) {
          const timedOut = Boolean(error && error.message === "timeout");
          // A reference is the only proof of a saved request. A timeout proves
          // nothing either way, and saying "not sent" would be a guess, so it
          // says exactly that and makes the retry safe: a repeat of the same
          // request keeps the same reference instead of filing a second ticket.
          reference.textContent = timedOut
            ? "We could not confirm the request in time. Try Send again — resending the same request keeps one reference and one ticket — or use 'Copy instead'."
            : "Not sent: the app could not reach the support service. Nothing was saved. Try again, or use 'Copy instead'.";
          releaseButtons();
          return;
        }
        if (result && result.ok && result.reference) {
          reference.textContent =
            "Request saved. Reference " +
            result.reference +
            (email.value.trim()
              ? ". The team will reply to the address you gave."
              : ". The team will reply to the address on your account.");
          send.remove();
          copy.remove();
          return;
        }
        if (result && result.ok) {
          // "Saved" without a reference cannot be quoted back to a person, so it
          // is not treated as sent.
          reference.textContent =
            "The request could not be confirmed with a reference, so treat it as not sent. Try again, or use 'Copy instead'.";
        } else {
          const why = (result && result.error) || "the service could not be reached.";
          reference.textContent = "Not sent: " + why + " Try again, or use 'Copy instead'.";
        }
        releaseButtons();
      });

      copy.addEventListener("click", async () => {
        const text =
          "CA Unpacker support request\n\n" +
          (summary.value || buildEscalationSummary(history)) +
          "\n\nConversation:\n" +
          history.map((item) => item.role + ": " + item.text).join("\n");
        try {
          await navigator.clipboard.writeText(text);
          reference.textContent = "Copied. Paste it into your email to support.";
        } catch {
          reference.textContent = "Copy failed — select the text above instead.";
        }
      });

      card.append(reference);
      append(card);
      if (messagesEl) messagesEl.scrollTop = messagesEl.scrollHeight;
    }

    launcher.addEventListener("click", toggle);
    if (closeBtn) closeBtn.addEventListener("click", close);
    if (newBtn) newBtn.addEventListener("click", newConversation);
    if (sendBtn) sendBtn.addEventListener("click", () => submit());
    if (inputEl) {
      inputEl.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          submit();
        }
      });
    }
    if (consentEl) {
      consentEl.addEventListener("change", async () => {
        const api = bridge();
        if (!api || typeof api.support_bot_set_consent !== "function") return;
        const wanted = Boolean(consentEl.checked);
        try {
          const state = await api.support_bot_set_consent(wanted);
          // The engine owns this preference. Show what it actually stored rather
          // than a tick that only exists on screen.
          if (state && typeof state.ai_consent === "boolean") consentEl.checked = state.ai_consent;
          else if (state && state.ok === false) consentEl.checked = !wanted;
        } catch {
          consentEl.checked = !wanted;
        }
      });
    }
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !panel.classList.contains("hidden")) close();
    });
    // The drawer is not a modal, so it must give way the moment the user starts
    // working in a real field. This is what keeps it off a form — the GSTIN
    // box, the period name, the composer of another screen.
    document.addEventListener("focusin", (event) => {
      const target = event && event.target;
      if (!target) return;
      if (chatShouldCloseForFocus({
        open: !panel.classList.contains("hidden"),
        insidePanel: typeof panel.contains === "function" ? panel.contains(target) : false,
        tagName: target.tagName,
      })) {
        close();
      }
    });

    const instance = {
      open,
      close,
      ask,
      toggle,
      newConversation,
      isOpen,
      typing: () => Boolean(typingEl && !typingEl.hidden),
    };
    current = instance;
    return instance;
  }

  if (typeof document !== "undefined") {
    const start = () => {
      if (document.getElementById("chat-panel")) init();
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", start);
    } else {
      start();
    }
  }

  return {
    SUGGESTIONS,
    MAX_MESSAGE,
    ASK_TIMEOUT_MS,
    ESCALATE_TIMEOUT_MS,
    truncate,
    buildEscalationSummary,
    withTimeout,
    chatShouldCloseForFocus,
    init,
    // Navigation closes the drawer through these, so it can never follow the
    // user onto another screen.
    close: () => {
      if (current) current.close();
    },
    isOpen: () => Boolean(current && current.isOpen()),
  };
});
