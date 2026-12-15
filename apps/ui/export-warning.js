(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CAExportWarning = api;
})(typeof window === "object" ? window : globalThis, function () {
  "use strict";

  function bindExportWarning(doc, getApi) {
    const dialog = doc.getElementById("export-warning-dialog");
    const understand = doc.getElementById("export-warning-ack");
    const cancel = doc.getElementById("export-warning-cancel");
    const error = doc.getElementById("export-warning-error");
    const waiters = [];
    let busy = false;

    function showError(message) {
      if (!error) return;
      error.textContent = message || "";
      error.hidden = !message;
    }

    function sync() {
      if (understand) understand.disabled = busy;
      if (cancel) cancel.disabled = busy;
    }

    function settle(accepted) {
      const pending = waiters.splice(0);
      if (dialog && dialog.open) dialog.close();
      busy = false;
      sync();
      for (const resolve of pending) resolve(accepted);
    }

    async function acknowledge() {
      if (busy || !dialog || !dialog.open) return;
      busy = true;
      showError("");
      sync();
      let result;
      try {
        const api = getApi();
        result = api && typeof api.acknowledge_export_warning === "function"
          ? await api.acknowledge_export_warning()
          : { ok: false, error: "This build cannot save the export notice." };
      } catch {
        result = { ok: false, error: "Could not save the export notice acknowledgement." };
      }
      busy = false;
      if (!result || !result.ok) {
        showError((result && result.error) || "Could not save the export notice acknowledgement.");
        sync();
        return;
      }
      settle(true);
    }

    function ask() {
      if (!dialog) return Promise.resolve(false);
      return new Promise((resolve) => {
        waiters.push(resolve);
        if (!dialog.open) {
          busy = false;
          showError("");
          sync();
          dialog.showModal();
          if (understand) understand.focus();
        }
      });
    }

    understand?.addEventListener("click", acknowledge);
    cancel?.addEventListener("click", () => {
      if (!busy) settle(false);
    });
    dialog?.addEventListener("cancel", (event) => {
      event.preventDefault();
      if (!busy) settle(false);
    });

    async function guard(call) {
      let result = await call();
      if (result && result.export_warning_required) {
        const accepted = await ask();
        if (!accepted) return { ok: false, cancelled: true };
        result = await call();
      }
      return result;
    }

    return { guard, acknowledge };
  }

  return { bindExportWarning };
});
