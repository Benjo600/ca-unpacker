(() => {
  const get = (id) => document.getElementById(id);
  const bridge = () => window.pywebview?.api;
  let active = null;
  let ticking = false;
  function create(tag, text, className = "") {
    const el = document.createElement(tag);
    el.className = className;
    if (text) el.textContent = text;
    return el;
  }

  function checks(parent, items, idPrefix, preselected = []) {
    const inputs = [];
    for (const [index, item] of items.entries()) {
      const label = create("label", "", "practice-row");
      const input = create("input");
      input.type = "checkbox";
      input.id = `${idPrefix}-${index}`;
      input.checked = preselected.includes(item);
      label.append(input, document.createTextNode(" " + item));
      parent.append(label);
      inputs.push({ input, item });
    }
    return () => inputs.filter(({ input }) => input.checked).map(({ item }) => item);
  }

  function control(text, fn) {
    const button = create("button", text, "ghost");
    button.type = "button";
    button.addEventListener("click", fn);
    return button;
  }

  const followUpAvailability =
    "Follow-ups run only while the desktop app is open, signed in, and online. " +
    "If it’s closed or offline when a follow-up is due, the next signed-in, online session will check whether the items are still missing.";

  async function run(node, fn, verify, onSuccess, pending = "") {
    const buttons = Array.from(node.querySelectorAll("button"));
    buttons.forEach((b) => { b.disabled = true; });
    const status = node.querySelector("[data-reminder-status]");
    if (status) status.textContent = pending;
    try {
      const data = await fn();
      if (!verify()) return;
      if (!data?.ok) throw new Error(data?.error || "Could not update the reminder.");
      onSuccess(data);
    } catch (err) {
      if (verify() && status) status.textContent = err?.message || "Could not update the reminder.";
    } finally {
      buttons.forEach((b) => { b.disabled = false; });
    }
  }

  function draw(ctx, result, form = {}) {
    if (active !== ctx) return;
    const node = get("client-reminder-content");
    const section = get("client-reminder-block");
    if (!node || !section) return;
    const { task, configured } = result;
    const working = task && !["closed", "received"].includes(task.status);
    section.classList.toggle("hidden", !working && !ctx.items.length && !task);
    node.replaceChildren();
    if (!working && !ctx.items.length && !task) return;
    const status = create("p", "", "notice");
    status.setAttribute("data-reminder-status", "");
    status.setAttribute("role", "status");
    node.append(status);

    const verify = () => active === ctx;
    const text = {
      waiting: "Checklist accepted by the mail relay. Inbox delivery is not confirmed. One follow-up is pending for items still missing.",
      followed_up: "Follow-up accepted by the mail relay. Inbox delivery is not confirmed. No further automatic emails are scheduled.",
      delivery_unknown: "Mail relay acceptance is unconfirmed. No automatic retry is scheduled. Check your mail provider before sending again.",
      sender_changed: "The configured sender changed. Automatic follow-up was cancelled.",
      closed: "Reminder closed. No further emails will be sent.",
      received: "All requested items marked received or no longer flagged. No more emails are scheduled.",
    };
    if (task) node.append(create("p", text[task.status] || "Review the reminder before sending.", "mute-note"));
    if (working) {
      if (task.status === "waiting") {
        const next = Number(task.next_at);
        if (Number.isFinite(next) && next > 0) {
          const when = new Date(next * 1000);
          if (!Number.isNaN(when.valueOf())) {
            node.append(create("p", "Next eligible check (local time): " + when.toLocaleString(), "mute-note"));
          }
        }
        node.append(create("p", followUpAvailability, "mute-note"));
        if (!configured) node.append(create("p", "Follow-up paused until reminder email is configured.", "mute-note"));
      }
      node.append(control("Refresh status", () => run(node, () => bridge().client_reminder_view(ctx.period), verify,
        (data) => draw(ctx, data))));
      const selected = checks(node, task.items || [], "received-item");
      node.append(create("p", "Recipient: " + task.recipient, "mute-note"));
      if (task.items?.length) {
        node.append(control("Mark selected as received", () => run(node,
          () => bridge().client_reminder_resolve(ctx.period, selected(), false), verify,
          (data) => draw(ctx, data))));
      }
      node.append(control("Close and stop reminders", () => {
        if (!window.confirm("Close this reminder and stop any planned follow-up?")) return;
        run(node, () => bridge().client_reminder_resolve(ctx.period, null, true), verify,
            (data) => draw(ctx, data));
      }));
      return;
    }
    if (!ctx.items.length) return;
    if (!configured) {
      node.append(create("p", "Ask your firm admin to configure reminder email. Nothing has been sent.", "mute-note"));
      return;
    }
    const label = create("label", "Client email");
    label.htmlFor = "client-reminder-recipient";
    const recipient = create("input");
    recipient.id = "client-reminder-recipient";
    recipient.type = "email";
    recipient.autocomplete = "off";
    recipient.maxLength = 254;
    recipient.value = form.recipient || "";
    node.append(label, recipient, create("p", "Confirm only the items you still need from this client.", "mute-note"));
    const selected = checks(node, ctx.items, "request-item", form.items);
    node.append(control("Preview email", () => {
      const entered = { recipient: recipient.value, items: selected() };
      return run(node,
      () => bridge().client_reminder_preview(ctx.period, entered.recipient, entered.items), verify,
      (draft) => {
        const preview = create("pre", `From: ${draft.from}\nTo: ${draft.to}\nSubject: ${draft.subject}\n\n${draft.text}`);
        preview.style.whiteSpace = "pre-wrap";
        node.replaceChildren(status, preview);
        node.append(create("p", "Send this checklist now and allow one automatic follow-up after 3 days if items are still missing. " + followUpAvailability, "mute-note"));
        node.append(control("Back", () => draw(ctx, result, entered)),
          control("Approve and send", () => run(node,
            () => bridge().client_reminder_send(draft.token, true), verify,
            (data) => draw(ctx, data), "Sending to the mail relay. Acceptance is pending.")));
      });
    }));
  }

  async function open(period, items) {
    const ctx = { period, items };
    active = ctx;
    get("client-reminder-block")?.classList.add("hidden");
    try {
      const result = await bridge()?.client_reminder_view?.(period);
      if (result?.ok) draw(ctx, result);
    } catch { /* Leave the manually usable evidence list available. */ }
  }

  async function tick() {
    if (ticking || !document.body.classList.contains("auth-signed-in")) return;
    ticking = true;
    try { await bridge()?.client_reminder_tick?.(); } catch { /* Try the next scheduled check. */ }
    finally { ticking = false; }
  }

  window.CAClientReminders = { open };
  window.addEventListener("pywebviewready", () => {
    setTimeout(tick, 5000);
    setInterval(tick, 120000);
  });
})();
