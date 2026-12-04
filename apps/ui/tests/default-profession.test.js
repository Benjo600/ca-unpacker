"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { bindDefaultProfession } = require("../default-profession.js");

function element(tag = "div") {
  return {
    tag,
    value: "",
    open: false,
    hidden: true,
    disabled: false,
    children: [],
    handlers: {},
    addEventListener(name, handler) { this.handlers[name] = handler; },
    append(child) { this.children.push(child); },
    replaceChildren(...children) { this.children = children; },
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() { this.focused = true; },
    fire(name) {
      const event = { preventDefault() { this.defaultPrevented = true; } };
      return this.handlers[name]?.(event);
    },
  };
}

async function run() {
  const html = fs.readFileSync(path.join(__dirname, "../index.html"), "utf8");
  const source = fs.readFileSync(path.join(__dirname, "../app.js"), "utf8");
  const ids = [
    "settings-open", "settings-dialog", "default-profession-form", "default-profession",
    "default-profession-save", "settings-close", "default-profession-error", "default-profession-status",
  ];
  const elements = Object.fromEntries(ids.map((id) => [id, element()]));
  for (const id of ids) assert.ok(html.includes('id="' + id + '"'), id + " exists in the desktop");
  assert.ok(html.indexOf('src="default-profession.js"') < html.indexOf('src="app.js"'));
  assert.match(source, /CADefaultProfession\.bindDefaultProfession\(/);
  const dom = { getElementById: (id) => elements[id], createElement: element };

  let saved = "ca_firm", savedCalls = [], refreshes = 0, rejectLoad = false, rejectSave = false;
  const api = {
    async get_default_profession() {
      if (rejectLoad) throw Error("disconnected");
      return {
        ok: true,
        profession_key: saved,
        professions: [
          { key: "ca_firm", label: "CA / accounting firm", group: "Services" },
          { key: "doctor", label: "Doctor / clinic", group: "Services" },
          { key: "custom", label: "Other" },
        ],
      };
    },
    async set_default_profession(key) {
      savedCalls.push(key);
      if (rejectSave) return { ok: false, error: "Settings could not be saved." };
      saved = key;
      return { ok: true, profession_key: key };
    },
  };
  bindDefaultProfession(dom, () => api, () => { refreshes++; });
  const open = elements["settings-open"];
  const dialog = elements["settings-dialog"];
  const select = elements["default-profession"];
  const form = elements["default-profession-form"];
  const save = elements["default-profession-save"];
  const close = elements["settings-close"];
  const error = elements["default-profession-error"];
  const status = elements["default-profession-status"];

  await open.fire("click");
  assert.equal(dialog.open, true);
  assert.equal(select.value, "ca_firm");
  assert.equal(select.children[0].value, "");
  assert.equal(select.children[1].tag, "optgroup");
  assert.deepEqual(select.children[1].children.map((option) => option.value), ["ca_firm", "doctor"]);
  assert.equal(save.disabled, true);

  select.value = "doctor";
  select.fire("change");
  assert.equal(save.disabled, false);
  rejectSave = true;
  await form.fire("submit");
  assert.equal(error.hidden, false);
  assert.equal(error.textContent, "Settings could not be saved.");
  assert.equal(refreshes, 0);

  rejectSave = false;
  await form.fire("submit");
  assert.equal(saved, "doctor");
  assert.equal(status.textContent, "Default profession saved.");
  assert.equal(refreshes, 1);
  assert.equal(save.disabled, true);
  close.fire("click");
  assert.equal(dialog.open, false);
  await open.fire("click");
  assert.equal(select.value, "doctor");
  select.value = "";
  select.fire("change");
  await form.fire("submit");
  assert.deepEqual(savedCalls, ["doctor", "doctor", ""]);
  assert.equal(refreshes, 2);

  close.fire("click");
  rejectLoad = true;
  await open.fire("click");
  assert.equal(error.hidden, false);
  assert.equal(select.disabled, true);
  assert.equal(save.disabled, true);
  assert.equal(close.disabled, false);
  console.log("Default profession Settings tests passed");
}

run().catch((error) => { console.error(error); process.exitCode = 1; });
