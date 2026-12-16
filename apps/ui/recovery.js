(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.CARecovery = api;
})(typeof window === "object" ? window : globalThis, function () {
  "use strict";

  const MIN_PASSPHRASE = 12;

  function text(value) {
    return typeof value === "string" ? value : "";
  }

  function showError(element, message = "") {
    element.textContent = message;
    element.hidden = !message;
  }

  function fileName(path) {
    const parts = text(path).split(/[\\/]+/).filter(Boolean);
    return parts.length ? parts[parts.length - 1] : "";
  }

  function formatWhen(iso) {
    const value = text(iso);
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleDateString("en-GB", {
      day: "numeric",
      month: "short",
      year: "numeric",
    });
  }

  function latestAction(status) {
    if (!status) return "";
    const saved = Date.parse(text(status.exported_at)) || 0;
    const restored = Date.parse(text(status.restored_at)) || 0;
    if (!saved && !restored) return "";
    return restored >= saved ? "restored" : "saved";
  }

  function statusMessage(status) {
    if (!status || status.ok === false) {
      return text(status && status.error) || "Recovery key status is unavailable.";
    }
    if (!status.keyring_ok) {
      return (
        text(status.error) ||
        "This PC's key file cannot be read here. Restore a recovery key to regain access."
      );
    }
    const action = latestAction(status);
    if (action === "restored") {
      const name = fileName(status.restored_from);
      return name
        ? "Recovery key restored " + formatWhen(status.restored_at) + " from " + name + "."
        : "Recovery key restored " + formatWhen(status.restored_at) + ".";
    }
    if (action === "saved") {
      const name = fileName(status.exported_to);
      if (status.export_present) {
        return name
          ? "Recovery key saved " + formatWhen(status.exported_at) + " to " + name + "."
          : "Recovery key saved " + formatWhen(status.exported_at) + ".";
      }
      return (
        "The recovery key saved " +
        formatWhen(status.exported_at) +
        " is no longer at that location. Save a new copy."
      );
    }
    return "No recovery key saved yet.";
  }

  function statusTone(status) {
    if (!status || status.ok === false || !status.keyring_ok) return "is-missing";
    const action = latestAction(status);
    if (!action) return "is-missing";
    if (action === "saved" && !status.export_present) return "is-missing";
    return "is-ok";
  }

  function checkMessage(result) {
    let message = "This file opens with that passphrase.";
    if (!result.local_keyring_readable) {
      message += " This PC has no readable key file, so restoring installs these keys.";
    } else if (result.same_library) {
      message += " It matches this PC's library.";
    } else if (result.needs_replace) {
      message += " It belongs to a different library. Tick the confirmation before restoring.";
    } else {
      message += " It can be restored on this PC without replacing existing keys.";
    }
    return message;
  }

  function bindRecovery(doc, getApi) {
    const settingsOpen = doc.getElementById("settings-open");
    const settingsStatus = doc.getElementById("recovery-settings-status");
    const openButton = doc.getElementById("recovery-open");
    const dialog = doc.getElementById("recovery-dialog");
    const close = doc.getElementById("recovery-close");
    const modeSave = doc.getElementById("recovery-mode-save");
    const modeRestore = doc.getElementById("recovery-mode-restore");
    const savePanel = doc.getElementById("recovery-save-panel");
    const restorePanel = doc.getElementById("recovery-restore-panel");
    const saveForm = doc.getElementById("recovery-save-form");
    const passphrase = doc.getElementById("recovery-passphrase");
    const confirmPassphrase = doc.getElementById("recovery-passphrase-confirm");
    const saveButton = doc.getElementById("recovery-save");
    const saveError = doc.getElementById("recovery-save-error");
    const saveStatus = doc.getElementById("recovery-save-status");
    const savedTo = doc.getElementById("recovery-saved-to");
    const saveWarnings = doc.getElementById("recovery-save-warnings");
    const restoreForm = doc.getElementById("recovery-restore-form");
    const fileInput = doc.getElementById("recovery-file");
    const browseButton = doc.getElementById("recovery-browse");
    const restorePassphrase = doc.getElementById("recovery-restore-passphrase");
    const restoreError = doc.getElementById("recovery-restore-error");
    const restoreStatus = doc.getElementById("recovery-restore-status");
    const replaceWrap = doc.getElementById("recovery-replace-wrap");
    const replaceCheckbox = doc.getElementById("recovery-replace-confirm");
    const verifyButton = doc.getElementById("recovery-verify");
    const importButton = doc.getElementById("recovery-import");

    let mode = "save";
    let busy = false;
    let check = null;
    let statusVersion = 0;
    let keyringUsable = true;

    function setWarnings(items) {
      const list = Array.isArray(items) ? items.filter((item) => text(item)) : [];
      if (!list.length) {
        saveWarnings.replaceChildren();
        saveWarnings.hidden = true;
        return;
      }
      saveWarnings.replaceChildren(
        ...list.map((item) => {
          const row = doc.createElement("li");
          row.textContent = item;
          return row;
        })
      );
      saveWarnings.hidden = false;
    }

    function renderStatus(status) {
      settingsStatus.textContent = statusMessage(status);
      settingsStatus.className = "mute-note recovery-status " + statusTone(status);
    }

    function updateKeyringAvailability(usable) {
      keyringUsable = usable;
      const movedToRestore = !usable && mode === "save" && dialog.open;
      if (movedToRestore) mode = "restore";
      sync();
      if (movedToRestore && !busy) fileInput.focus();
    }

    async function loadStatus() {
      const version = ++statusVersion;
      try {
        const result = await getApi().get_recovery_status();
        if (version !== statusVersion) return null;
        renderStatus(result);
        updateKeyringAvailability(Boolean(result && result.ok !== false && result.keyring_ok));
        return result;
      } catch {
        if (version === statusVersion) {
          settingsStatus.textContent = "Recovery key status is unavailable.";
          settingsStatus.className = "mute-note recovery-status is-missing";
          updateKeyringAvailability(false);
        }
        return null;
      }
    }

    function canImport() {
      return Boolean(check) && (!check.needsReplace || replaceCheckbox.checked);
    }

    function sync() {
      const saving = mode === "save";
      savePanel.hidden = !saving;
      restorePanel.hidden = saving;
      modeSave.setAttribute("aria-selected", saving ? "true" : "false");
      modeRestore.setAttribute("aria-selected", saving ? "false" : "true");
      modeSave.tabIndex = saving ? 0 : -1;
      modeRestore.tabIndex = saving ? -1 : 0;
      passphrase.disabled = busy;
      confirmPassphrase.disabled = busy;
      saveButton.disabled = busy || !keyringUsable;
      fileInput.disabled = busy;
      browseButton.disabled = busy;
      restorePassphrase.disabled = busy;
      verifyButton.disabled = busy;
      replaceCheckbox.disabled = busy;
      importButton.disabled = busy || !canImport();
      close.disabled = busy;
      modeSave.disabled = busy || !keyringUsable;
      modeRestore.disabled = busy;
    }

    function resetCheck() {
      check = null;
      replaceCheckbox.checked = false;
      replaceWrap.hidden = true;
      sync();
    }

    function setMode(next) {
      if (busy || (next !== "save" && next !== "restore")) return;
      if (next === "save" && !keyringUsable) return;
      mode = next;
      showError(saveError);
      showError(restoreError);
      if (mode === "save") saveStatus.textContent = "";
      sync();
      if (mode === "save") passphrase.focus();
      else fileInput.focus();
    }

    function clearSave() {
      passphrase.value = "";
      confirmPassphrase.value = "";
      showError(saveError);
      saveStatus.textContent = "";
      savedTo.textContent = "";
      savedTo.hidden = true;
      setWarnings([]);
    }

    function clearRestore() {
      fileInput.value = "";
      fileInput.title = "";
      restorePassphrase.value = "";
      showError(restoreError);
      restoreStatus.textContent = "";
      resetCheck();
    }

    settingsOpen?.addEventListener("click", () => {
      loadStatus();
    });

    openButton.addEventListener("click", () => {
      if (dialog.open) return;
      clearSave();
      clearRestore();
      mode = keyringUsable ? "save" : "restore";
      sync();
      dialog.showModal();
      loadStatus();
      if (mode === "save") passphrase.focus();
      else fileInput.focus();
    });

    close.addEventListener("click", () => {
      if (!busy) dialog.close();
    });
    dialog.addEventListener("cancel", (event) => {
      if (busy) event.preventDefault();
    });
    dialog.addEventListener("close", () => {
      passphrase.value = "";
      confirmPassphrase.value = "";
      restorePassphrase.value = "";
      fileInput.value = "";
      fileInput.title = "";
      resetCheck();
    });
    dialog.addEventListener("keydown", (event) => {
      if (event.key === "Escape") event.stopPropagation();
    });

    modeSave.addEventListener("click", () => setMode("save"));
    modeRestore.addEventListener("click", () => setMode("restore"));
    for (const button of [modeSave, modeRestore]) {
      button.addEventListener("keydown", (event) => {
        if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
        event.preventDefault();
        const target = mode === "save" ? modeRestore : modeSave;
        if (target === modeSave && !keyringUsable) return;
        setMode(target === modeSave ? "save" : "restore");
        target.focus();
      });
    }

    passphrase.addEventListener("input", () => showError(saveError));
    confirmPassphrase.addEventListener("input", () => showError(saveError));

    saveForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (busy || !keyringUsable || mode !== "save") return;
      showError(saveError);
      saveStatus.textContent = "";
      const value = passphrase.value;
      if (value.length < MIN_PASSPHRASE) {
        showError(
          saveError,
          "Use a recovery passphrase of at least " + MIN_PASSPHRASE + " characters."
        );
        passphrase.focus();
        return;
      }
      if (value !== confirmPassphrase.value) {
        showError(saveError, "The two passphrases do not match.");
        confirmPassphrase.focus();
        return;
      }
      busy = true;
      sync();
      saveStatus.textContent = "Saving…";
      try {
        const result = await getApi().export_recovery_key(value);
        if (result?.cancelled) {
          saveStatus.textContent = "No file was saved.";
          passphrase.value = "";
          confirmPassphrase.value = "";
          return;
        }
        if (!result?.ok) {
          showError(
            saveError,
            result?.error || "The recovery key could not be saved. Try again."
          );
          return;
        }
        passphrase.value = "";
        confirmPassphrase.value = "";
        saveStatus.textContent =
          "Recovery key saved. Store the file and passphrase separately from this PC.";
        savedTo.textContent = text(result.path);
        savedTo.hidden = !result.path;
        setWarnings(result.warnings);
        await loadStatus();
      } catch {
        showError(
          saveError,
          "The recovery key could not be saved. Close this window and try again."
        );
      } finally {
        busy = false;
        sync();
        if (saveStatus.textContent === "Saving…") saveStatus.textContent = "";
      }
    });

    browseButton.addEventListener("click", async () => {
      if (busy) return;
      showError(restoreError);
      busy = true;
      sync();
      try {
        const result = await getApi().pick_recovery_file();
        if (result?.cancelled) return;
        if (!result?.ok) {
          showError(restoreError, result?.error || "The file picker could not open.");
          return;
        }
        fileInput.value = text(result.path);
        fileInput.title = text(result.path);
        resetCheck();
        restoreStatus.textContent =
          "File chosen. Enter its passphrase, then check the file.";
      } catch {
        showError(restoreError, "The file picker could not open. Try again.");
      } finally {
        busy = false;
        sync();
      }
    });

    restorePassphrase.addEventListener("input", () => {
      showError(restoreError);
      const hadCheck = Boolean(check);
      resetCheck();
      if (hadCheck) restoreStatus.textContent = "";
    });
    replaceCheckbox.addEventListener("change", sync);

    verifyButton.addEventListener("click", async () => {
      if (busy) return;
      showError(restoreError);
      const path = text(fileInput.value).trim();
      const value = restorePassphrase.value;
      if (!path) {
        showError(restoreError, "Choose a recovery key file first.");
        return;
      }
      if (!value) {
        showError(restoreError, "Enter the recovery passphrase for that file.");
        restorePassphrase.focus();
        return;
      }
      busy = true;
      resetCheck();
      restoreStatus.textContent = "Checking the file…";
      sync();
      try {
        const result = await getApi().verify_recovery_file(path, value);
        if (!result?.ok) {
          restoreStatus.textContent = "";
          showError(
            restoreError,
            result?.error || "That recovery file could not be checked."
          );
          return;
        }
        check = {
          path,
          passphrase: value,
          needsReplace: Boolean(result.needs_replace),
        };
        replaceWrap.hidden = !check.needsReplace;
        replaceCheckbox.checked = false;
        restoreStatus.textContent = checkMessage(result);
      } catch {
        restoreStatus.textContent = "";
        showError(
          restoreError,
          "That recovery file could not be checked. Close this window and try again."
        );
      } finally {
        busy = false;
        sync();
      }
    });

    restoreForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      if (busy) return;
      if (!check) {
        showError(restoreError, "Check the recovery key file before restoring it.");
        return;
      }
      showError(restoreError);
      if (check.needsReplace && !replaceCheckbox.checked) {
        showError(
          restoreError,
          "Tick the confirmation before replacing this PC's encryption keys."
        );
        replaceCheckbox.focus();
        return;
      }
      busy = true;
      sync();
      restoreStatus.textContent = "Restoring the recovery key…";
      try {
        const result = await getApi().import_recovery_file(
          check.path,
          check.passphrase,
          check.needsReplace && replaceCheckbox.checked
        );
        if (!result?.ok) {
          check = null;
          replaceWrap.hidden = true;
          replaceCheckbox.checked = false;
          restoreStatus.textContent = "";
          showError(
            restoreError,
            result?.error || "The recovery key could not be restored."
          );
          return;
        }
        check = null;
        replaceWrap.hidden = true;
        replaceCheckbox.checked = false;
        restorePassphrase.value = "";
        restoreStatus.textContent = result.replaced
          ? "Recovery key restored. This PC's keys were replaced, and documents encrypted with that key can now be opened."
          : "Recovery key restored. This PC can now open documents encrypted with that key.";
        await loadStatus();
      } catch {
        check = null;
        replaceWrap.hidden = true;
        replaceCheckbox.checked = false;
        restoreStatus.textContent = "";
        showError(
          restoreError,
          "The recovery key could not be restored. Close this window and try again."
        );
      } finally {
        busy = false;
        sync();
      }
    });

    sync();
    return {
      loadStatus,
      statusMessage,
      statusTone,
      checkMessage,
      formatWhen,
    };
  }

  return { bindRecovery, checkMessage, formatWhen, statusMessage, statusTone };
});
