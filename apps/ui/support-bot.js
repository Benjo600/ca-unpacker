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

  function init() {
    if (typeof document === "undefined") return null;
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
        const row = chipsRow(labels, ask, "chat-related");
        if (row) el.append(row);
      }
      if (reply.offer_support && !escalated) {
        const row = chipsRow(["Contact support"], openEscalation);
        if (row) el.append(row);
      }
      if (reply.topic) {
        const source = document.createElement("span");
        source.className = "chat-source";
        const cited = Array.isArray(reply.sources) ? reply.sources.filter(Boolean) : [];
        source.textContent = cited.length
          ? `From the CA Unpacker help notes — ${cited.join(", ")}`
          : "From the CA Unpacker help notes";
        el.append(source);
      }
      return el;
    }

    function renderSuggestions(values) {
      clearNode(suggestionsEl);
      if (!values || !values.length) return;
      const row = chipsRow(values, ask, "chat-suggestions");
      if (row && suggestionsEl) suggestionsEl.append(row);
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
      panel.classList.add("hidden");
      launcher.setAttribute("aria-expanded", "false");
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
        const result = await api.support_bot_ask({
          conversation_id: conversationId,
          text: truncate(question, MAX_MESSAGE),
        });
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
      } catch {
        append(bubble("error", "That did not send. Check the app is running and try again."));
      } finally {
        setBusy(false);
        if (inputEl) inputEl.focus();
      }
    }

    function newConversation() {
      const api = bridge();
      if (!api || typeof api.support_bot_new_conversation !== "function") {
        clearNode(messagesEl);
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
          showWelcome((state && state.welcome) || { text: "How can I help?" });
        })
        .catch(() => {
          clearNode(messagesEl);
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

      send.addEventListener("click", async () => {
        if (!consentBox.checked) {
          reference.textContent = "Please tick the consent box — nothing is sent without it.";
          return;
        }
        send.disabled = true;
        copy.disabled = true;
        const api = bridge();
        if (!api || typeof api.support_bot_escalate !== "function") {
          reference.textContent = "This build cannot send support requests yet.";
          return;
        }
        try {
          const result = await api.support_bot_escalate({
            conversation_id: conversationId,
            summary: truncate(summary.value || buildEscalationSummary(history), 1500),
            email: email.value,
            consent: true,
          });
          if (result && result.ok) {
            reference.textContent =
              "Request saved. Reference " + (result.reference || "received") + ". The team will reply by email.";
            send.remove();
            copy.remove();
          } else {
            reference.textContent =
              "Not sent: " + ((result && result.error) || "the service could not be reached.") +
              " Use 'Copy instead' and email us, or try again later.";
            send.disabled = false;
            copy.disabled = false;
          }
        } catch {
          reference.textContent = "Not sent: the app could not reach the support service. Use 'Copy instead'.";
          send.disabled = false;
          copy.disabled = false;
        }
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
    if (sendBtn) sendBtn.addEventListener("click", () => ask(inputEl ? inputEl.value : ""));
    if (inputEl) {
      inputEl.addEventListener("keydown", (event) => {
        if (event.key === "Enter" && !event.shiftKey) {
          event.preventDefault();
          ask(inputEl.value);
          inputEl.value = "";
        }
      });
    }
    if (consentEl) {
      consentEl.addEventListener("change", () => {
        const api = bridge();
        if (!api || typeof api.support_bot_set_consent !== "function") return;
        api.support_bot_set_consent(Boolean(consentEl.checked));
      });
    }
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !panel.classList.contains("hidden")) close();
    });

    return { open, close, ask, toggle, newConversation };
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
    truncate,
    buildEscalationSummary,
    init,
  };
});
