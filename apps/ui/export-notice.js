(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CAExportNotice = api;
})(typeof window === "object" ? window : globalThis, function () {
  "use strict";

  function text(value) {
    return typeof value === "string" ? value : "";
  }

  function bindExportNotice(doc, getApi) {
    const dialog = doc.getElementById("export-notice-dialog");
    const title = doc.getElementById("export-notice-title");
    const summary = doc.getElementById("export-notice-summary");
    const points = doc.getElementById("export-notice-points");
    const acknowledge = doc.getElementById("export-notice-ack");
    const error = doc.getElementById("export-notice-error");

    let busy = false;
    let checking = false;

    function setError(message) {
      if (!error) return;
      error.textContent = message || "";
      error.hidden = !message;
    }

    function render(notice) {
      if (title) title.textContent = text(notice?.title) || "Exports are plain files";
      if (summary) {
        summary.textContent =
          text(notice?.summary) ||
          "Excel packs and PDF reports are saved as ordinary files, not encrypted.";
      }
      const items = Array.isArray(notice?.points)
        ? notice.points.filter((item) => text(item))
        : [];
      if (points) {
        points.replaceChildren(
          ...items.map((item) => {
            const row = doc.createElement("li");
            row.textContent = item;
            return row;
          })
        );
      }
    }

    async function check() {
      if (!dialog || checking || busy) return null;
      const api = getApi();
      if (!api || typeof api.get_export_notice !== "function") return null;
      if (dialog.open) return null;
      checking = true;
      try {
        const result = await api.get_export_notice();
        if (!result || result.ok === false) return result;
        if (!result.pending || result.acknowledged) return result;
        render(result);
        setError("");
        dialog.showModal();
        acknowledge?.focus();
        return result;
      } catch {
        return null;
      } finally {
        checking = false;
      }
    }

    acknowledge?.addEventListener("click", async () => {
      if (busy) return;
      const api = getApi();
      if (!api || typeof api.acknowledge_export_notice !== "function") return;
      busy = true;
      if (acknowledge) acknowledge.disabled = true;
      setError("");
      try {
        const result = await api.acknowledge_export_notice();
        if (!result || result.ok === false) {
          setError(result?.error || "Could not save that acknowledgement. Try again.");
          return;
        }
        if (dialog.open) dialog.close();
      } catch {
        setError("Could not save that acknowledgement. Close the window and try again.");
      } finally {
        busy = false;
        if (acknowledge) acknowledge.disabled = false;
      }
    });

    dialog?.addEventListener("cancel", (event) => {
      if (busy) event.preventDefault();
    });
    dialog?.addEventListener("keydown", (event) => {
      if (event.key === "Escape") event.preventDefault();
    });

    return { check, render };
  }

  return { bindExportNotice };
});
