(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CAWorkspaceSettings = api;
})(typeof window === "object" ? window : globalThis, function () {
  "use strict";

  function bindWorkspaceSettings(doc, getInstalledVersion) {
    const el = id => doc?.getElementById(id);
    const open = el("settings-open");
    const dialog = el("settings-dialog");
    const close = el("settings-close");
    if (!open || !dialog || !close) return;

    const settingsOutput = el("settings-output-folder");
    const settingsVersion = el("settings-app-version");
    const settingsLimits = el("settings-import-limits");
    const refresh = () => {
      const path = el("output-path")?.value?.trim();
      const reportedVersion = getInstalledVersion?.();
      const version = typeof reportedVersion === "string" ? reportedVersion.trim() : "";
      const limits = el("import-file-limits")?.textContent?.trim();
      if (settingsOutput) settingsOutput.textContent = path || "No output folder selected";
      if (settingsVersion) {
        settingsVersion.hidden = false;
        settingsVersion.textContent = version ? "Installed version " + version : "Installed version unavailable";
      }
      if (settingsLimits) {
        settingsLimits.hidden = !limits;
        settingsLimits.textContent = limits || "";
      }
    };
    open.addEventListener("click", refresh);
    const connect = (shortcut, action) => {
      const button = el(shortcut);
      const original = el(action);
      if (!button) return;
      if (!original) {
        button.disabled = true;
        return;
      }
      button.addEventListener("click", () => {
        // A profession save in flight owns the dialog and must not be interrupted.
        if (!dialog.open || close.disabled || original.disabled) return;
        dialog.close();
        original.click();
      });
    };
    connect("settings-change-output", "change-output");
    connect("settings-open-support", "support-open");
  }

  return { bindWorkspaceSettings };
});
