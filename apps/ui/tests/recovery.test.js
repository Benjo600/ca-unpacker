"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const recovery = require("../recovery.js");

function element(tag = "div") {
  return {
    tag,
    value: "",
    open: false,
    hidden: true,
    disabled: false,
    checked: false,
    textContent: "",
    className: "",
    title: "",
    tabIndex: 0,
    attributes: {},
    children: [],
    handlers: {},
    addEventListener(name, handler) { this.handlers[name] = handler; },
    append(child) { this.children.push(child); },
    replaceChildren(...children) { this.children = children; },
    setAttribute(name, value) { this.attributes[name] = value; },
    showModal() { this.open = true; },
    close() {
      this.open = false;
      this.handlers.close?.({});
    },
    focus() { this.focused = true; },
    fire(name) {
      const event = {
        preventDefault() { this.defaultPrevented = true; },
        stopPropagation() { this.propagationStopped = true; },
      };
      return this.handlers[name]?.(event);
    },
  };
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

async function run() {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
  const ids = [
    "settings-open", "recovery-settings-status", "recovery-open", "recovery-dialog",
    "recovery-close", "recovery-mode-save", "recovery-mode-restore",
    "recovery-save-panel", "recovery-restore-panel", "recovery-save-form",
    "recovery-passphrase", "recovery-passphrase-confirm", "recovery-save",
    "recovery-save-error", "recovery-save-status", "recovery-saved-to",
    "recovery-save-warnings", "recovery-restore-form", "recovery-file",
    "recovery-browse", "recovery-restore-passphrase", "recovery-restore-error",
    "recovery-restore-status", "recovery-replace-wrap", "recovery-replace-confirm",
    "recovery-verify", "recovery-import",
  ];
  const elements = Object.fromEntries(ids.map((id) => [id, element()]));
  elements["recovery-settings-status"].textContent = "Checking the recovery key…";
  for (const id of ids) assert.ok(html.includes('id="' + id + '"'), id + " exists in the desktop");
  assert.ok(html.indexOf('src="recovery.js"') < html.indexOf('src="app.js"'));
  assert.match(source, /CARecovery\.bindRecovery\(/);
  assert.match(html, /id="recovery-settings-title"/);

  const dom = { getElementById: (id) => elements[id], createElement: element };
  const calls = [];
  let rejectStatus = false;
  let status = {
    ok: true,
    keyring_ok: true,
    keys: 1,
    current: "k1",
    exported_at: "",
    exported_to: "",
    export_present: false,
    restored_at: "",
    restored_from: "",
    needs_export: true,
  };
  let exportResult = {
    ok: true,
    path: "C:\\Recovery\\CA Unpacker recovery key 2026-12-14.carecovery",
    keys: 1,
    warnings: ["This folder appears to be in OneDrive."],
  };
  let verifyResult = {
    ok: true,
    keys: ["k1"],
    current: "k1",
    local_keyring_readable: false,
    local_keys: 0,
    same_library: false,
    needs_replace: false,
  };
  let importResult = { ok: true, keys: ["k1"], current: "k1", replaced: true };
  let pickResult = {
    ok: true,
    path: "D:\\Backups\\CA Unpacker recovery key.carecovery",
  };
  const api = {
    async get_recovery_status() { calls.push("status"); if (rejectStatus) throw new Error("Bridge disconnected"); return status; },
    async export_recovery_key(passphrase) {
      calls.push(["export", passphrase]);
      return exportResult;
    },
    async pick_recovery_file() { calls.push("pick"); return pickResult; },
    async verify_recovery_file(file, passphrase) {
      calls.push(["verify", file, passphrase]);
      return verifyResult;
    },
    async import_recovery_file(file, passphrase, replace) {
      calls.push(["import", file, passphrase, replace]);
      return importResult;
    },
  };

  const bound = recovery.bindRecovery(dom, () => api);
  const settings = elements["settings-open"];
  const settingsStatus = elements["recovery-settings-status"];
  const open = elements["recovery-open"];
  const dialog = elements["recovery-dialog"];
  const modeRestore = elements["recovery-mode-restore"];
  const savePanel = elements["recovery-save-panel"];
  const restorePanel = elements["recovery-restore-panel"];
  const saveForm = elements["recovery-save-form"];
  const passphrase = elements["recovery-passphrase"];
  const confirmPassphrase = elements["recovery-passphrase-confirm"];
  const saveError = elements["recovery-save-error"];
  const saveStatus = elements["recovery-save-status"];
  const savedTo = elements["recovery-saved-to"];
  const warnings = elements["recovery-save-warnings"];
  const fileInput = elements["recovery-file"];
  const browse = elements["recovery-browse"];
  const restorePassphrase = elements["recovery-restore-passphrase"];
  const restoreError = elements["recovery-restore-error"];
  const restoreStatus = elements["recovery-restore-status"];
  const replaceWrap = elements["recovery-replace-wrap"];
  const replaceCheckbox = elements["recovery-replace-confirm"];
  const verify = elements["recovery-verify"];
  const importButton = elements["recovery-import"];

  // The settings docket reports the missing recovery key in attention ink.
  assert.equal(settingsStatus.textContent, "Checking the recovery key…");
  settings.fire("click");
  await flush();
  assert.equal(settingsStatus.textContent, "No recovery key saved yet.");
  assert.match(settingsStatus.className, /is-missing/);

  open.fire("click");
  assert.equal(dialog.open, true);
  assert.equal(savePanel.hidden, false);
  assert.equal(restorePanel.hidden, true);
  await flush();

  // Short or mismatched passphrases never reach the bridge.
  passphrase.value = "short";
  confirmPassphrase.value = "short";
  await saveForm.fire("submit");
  assert.match(saveError.textContent, /12 characters/);
  assert.equal(saveError.hidden, false);
  passphrase.value = "a long passphrase";
  confirmPassphrase.value = "a different passphrase";
  await saveForm.fire("submit");
  assert.match(saveError.textContent, /do not match/);
  assert.equal(calls.some((call) => Array.isArray(call) && call[0] === "export"), false);

  passphrase.value = "a long passphrase";
  confirmPassphrase.value = "a long passphrase";
  await saveForm.fire("submit");
  assert.match(saveStatus.textContent, /Recovery key saved/);
  assert.equal(passphrase.value, "");
  assert.equal(confirmPassphrase.value, "");
  assert.equal(savedTo.hidden, false);
  assert.equal(warnings.hidden, false);
  assert.equal(warnings.children.length, 1);
  assert.deepEqual(calls.filter((call) => Array.isArray(call)), [
    ["export", "a long passphrase"],
  ]);

  // The next status replaces the attention state with the saved file.
  status = {
    ...status,
    exported_at: "2026-12-14T10:00:00+00:00",
    exported_to: exportResult.path,
    export_present: true,
    needs_export: false,
  };
  await bound.loadStatus();
  assert.match(settingsStatus.textContent, /saved 14 Dec 2026/);
  assert.match(settingsStatus.className, /is-ok/);

  // Restore mode is a separate panel.
  modeRestore.fire("click");
  assert.equal(savePanel.hidden, true);
  assert.equal(restorePanel.hidden, false);
  await browse.fire("click");
  assert.equal(fileInput.value, pickResult.path);
  assert.match(restoreStatus.textContent, /File chosen/);
  assert.equal(importButton.disabled, true);

  await elements["recovery-restore-form"].fire("submit");
  assert.match(restoreError.textContent, /Check the recovery key file/);

  restorePassphrase.value = "a long passphrase";
  await verify.fire("click");
  assert.equal(importButton.disabled, false);
  assert.equal(replaceWrap.hidden, true);
  assert.match(restoreStatus.textContent, /This file opens with that passphrase/);

  await elements["recovery-restore-form"].fire("submit");
  assert.match(restoreStatus.textContent, /Recovery key restored/);
  assert.deepEqual(
    calls.filter((call) => Array.isArray(call) && call[0] === "import").pop(),
    ["import", pickResult.path, "a long passphrase", false]
  );

  // A different library asks for the replacement confirmation first.
  calls.length = 0;
  verifyResult = {
    ...verifyResult,
    local_keyring_readable: true,
    same_library: false,
    needs_replace: true,
  };
  importResult = { ok: true, keys: ["k1"], current: "k1", replaced: true };
  await browse.fire("click");
  restorePassphrase.value = "a long passphrase";
  await verify.fire("click");
  assert.equal(replaceWrap.hidden, false);
  assert.equal(importButton.disabled, true);
  replaceCheckbox.checked = true;
  replaceCheckbox.fire("change");
  assert.equal(importButton.disabled, false);
  await elements["recovery-restore-form"].fire("submit");
  assert.deepEqual(
    calls.filter((call) => Array.isArray(call) && call[0] === "import").pop(),
    ["import", pickResult.path, "a long passphrase", true]
  );

  // Editing the passphrase throws away the result of the earlier check.
  await browse.fire("click");
  restorePassphrase.value = "a long passphrase";
  await verify.fire("click");
  assert.equal(importButton.disabled, true);
  replaceCheckbox.checked = true;
  replaceCheckbox.fire("change");
  assert.equal(importButton.disabled, false);
  restorePassphrase.value = "edited";
  restorePassphrase.fire("input");
  assert.equal(importButton.disabled, true);
  assert.equal(replaceWrap.hidden, true);

  // A wrong passphrase is shown in place.
  verifyResult = { ok: false, error: "The recovery passphrase does not open this file." };
  await verify.fire("click");
  assert.equal(restoreError.hidden, false);
  assert.match(restoreError.textContent, /does not open/);
  assert.equal(restoreStatus.textContent, "");
  assert.equal(importButton.disabled, true);

  // Cancelling the save dialog is not an error.
  elements["recovery-mode-save"].fire("click");
  exportResult = { ok: false, cancelled: true };
  passphrase.value = "a long passphrase";
  confirmPassphrase.value = "a long passphrase";
  await saveForm.fire("submit");
  assert.equal(saveStatus.textContent, "No file was saved.");
  assert.equal(saveError.hidden, true);

  // A disconnected bridge must not leave a stale Save state available.
  rejectStatus = true;
  await bound.loadStatus();
  assert.equal(elements["recovery-mode-save"].disabled, true);
  assert.equal(restorePanel.hidden, false);
  assert.equal(elements["recovery-save"].disabled, true);
  const priorExports = calls.filter((call) => call[0] === "export").length;
  passphrase.value = confirmPassphrase.value = "another passphrase";
  await saveForm.fire("submit");
  assert.equal(calls.filter((call) => call[0] === "export").length, priorExports);
  rejectStatus = false;
  await bound.loadStatus();
  assert.equal(elements["recovery-mode-save"].disabled, false);
  elements["recovery-mode-save"].fire("click");

  // A keyring that cannot be read here only offers the restore path.
  status = {
    ...status,
    keyring_ok: false,
    error: "The local keyring could not be opened on this account.",
  };
  await bound.loadStatus();
  assert.equal(elements["recovery-mode-save"].disabled, true);
  assert.equal(restorePanel.hidden, false);
  assert.equal(savePanel.hidden, true);

  elements["recovery-close"].fire("click");
  assert.equal(dialog.open, false);
  assert.equal(passphrase.value, "");

  // Status copy is covered without a DOM.
  assert.equal(
    recovery.statusMessage({ ok: true, keyring_ok: false, error: "Key file cannot be read." }),
    "Key file cannot be read."
  );
  assert.match(
    recovery.statusMessage({ ok: true, keyring_ok: true, exported_at: "2026-12-14T10:00:00Z", exported_to: "D:\\x.carecovery", export_present: true }),
    /x\.carecovery/
  );
  assert.equal(
    recovery.statusMessage({ ok: true, keyring_ok: true, exported_at: "2026-12-14T10:00:00Z", exported_to: "D:\\gone.carecovery", export_present: false }),
    "The recovery key saved 14 Dec 2026 is no longer at that location. Save a new copy."
  );
  assert.equal(
    recovery.statusMessage({ ok: true, keyring_ok: true, exported_at: "2026-12-01T10:00:00Z", exported_to: "D:\\old.carecovery", export_present: false, restored_at: "2026-12-14T10:00:00Z", restored_from: "D:\\Backups\\recovery.carecovery" }),
    "Recovery key restored 14 Dec 2026 from recovery.carecovery."
  );
  assert.equal(
    recovery.checkMessage({ keys: ["k1"], local_keyring_readable: true, same_library: false, needs_replace: true }),
    "This file opens with that passphrase. It belongs to a different library. Tick the confirmation before restoring."
  );
  console.log("Recovery key screen tests passed");
}

run().catch((error) => { console.error(error); process.exitCode = 1; });
