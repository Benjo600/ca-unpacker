(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CADefaultProfession = api;
})(typeof window === "object" ? window : globalThis, function () {
  "use strict";

  function professionOptions(doc, select, professions) {
    const none = doc.createElement("option");
    none.value = "";
    none.textContent = "No default";
    select.replaceChildren(none);
    const groups = new Map();
    for (const { key, label, group } of professions) {
      if (!key || key === "custom") continue;
      const option = doc.createElement("option");
      option.value = key;
      option.textContent = label;
      if (!group) {
        select.append(option);
        continue;
      }
      if (!groups.has(group)) {
        const optgroup = doc.createElement("optgroup");
        optgroup.label = group;
        select.append(optgroup);
        groups.set(group, optgroup);
      }
      groups.get(group).append(option);
    }
  }

  function bindDefaultProfession(doc, getApi, onSaved) {
    const open = doc.getElementById("settings-open");
    const dialog = doc.getElementById("settings-dialog");
    const form = doc.getElementById("default-profession-form");
    const select = doc.getElementById("default-profession");
    const save = doc.getElementById("default-profession-save");
    const close = doc.getElementById("settings-close");
    const error = doc.getElementById("default-profession-error");
    const status = doc.getElementById("default-profession-status");

    let savedKey = "";
    let ready = false;
    let saving = false;
    let loadVersion = 0;

    function showError(message = "") {
      error.textContent = message;
      error.hidden = !message;
    }

    function syncControls() {
      select.disabled = !ready || saving;
      save.disabled = select.disabled || select.value === savedKey;
      close.disabled = saving;
    }

    open.addEventListener("click", async () => {
      if (dialog.open) return;
      const version = ++loadVersion;
      ready = false;
      savedKey = "";
      showError();
      status.textContent = "Loading profession settings…";
      professionOptions(doc, select, []);
      syncControls();
      dialog.showModal();
      try {
        const result = await getApi().get_default_profession();
        if (version !== loadVersion || !dialog.open) return;
        if (!result?.ok || !Array.isArray(result.professions)) {
          showError(result?.error || "Could not load profession settings. Close and try again.");
          return;
        }
        professionOptions(doc, select, result.professions);
        savedKey = result.profession_key || "";
        select.value = savedKey;
        ready = true;
      } catch {
        if (version === loadVersion && dialog.open) {
          showError("Could not load profession settings. Close and try again.");
        }
      } finally {
        if (version === loadVersion) {
          status.textContent = "";
          syncControls();
        }
      }
    });

    close.addEventListener("click", () => { if (!saving) dialog.close(); });
    dialog.addEventListener("keydown", (event) => {
      // Leave Escape to the native dialog, not the desk shortcut handler.
      if (event.key === "Escape") event.stopPropagation();
    });
    dialog.addEventListener("cancel", (event) => { if (saving) event.preventDefault(); });
    select.addEventListener("change", () => {
      showError();
      status.textContent = "";
      syncControls();
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const key = select.value;
      if (!ready || saving || key === savedKey) return;
      saving = true;
      showError();
      status.textContent = "Saving…";
      syncControls();
      try {
        const result = await getApi().set_default_profession(key);
        if (!result?.ok) {
          showError(result?.error || "Could not save the default profession. Try again.");
          return;
        }
        savedKey = result.profession_key;
        select.value = savedKey;
        status.textContent = savedKey ? "Default profession saved." : "Default profession cleared.";
      } catch {
        showError("Could not save the default profession. Try again.");
      } finally {
        if (status.textContent === "Saving…") status.textContent = "";
        saving = false;
        syncControls();
      }
      // Saving has succeeded. Refresh the view without changing saved exports.
      if (!error.textContent) await onSaved?.();
    });
  }

  return { bindDefaultProfession };
});
