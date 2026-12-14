const vm = require("node:vm");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const root = path.join(__dirname, "..");
const source = fs.readFileSync(path.join(root, "keyboard-shortcuts.js"), "utf8");
const html = fs.readFileSync(path.join(root, "index.html"), "utf8");
let active, blocker = null, handle;
function element(name) {
  const listeners = {};
  return {
    name, tagName: "BUTTON", visible: true, clicks: 0, disabled: false, open: false,
    getClientRects() { return this.visible ? [1] : []; },
    closest(selector) { return this.tagName === "INPUT" && selector.startsWith("input,") ? this : null; },
    focus() { active = this; },
    click() { this.clicks++; listeners.click?.(); },
    showModal() { this.open = true; closeButton.focus(); },
    close() { this.open = false; listeners.close?.(); },
    addEventListener(type, cb) { listeners[type] = cb; },
  };
}
const closeButton = element("Close");
const desk = element("desk"), dialog = element("shortcuts-dialog"), guide = element("shortcuts-open");
const search = element("client-search"); search.tagName = "INPUT";
const buttons = ["nav-documents","nav-dashboard","nav-recon","nav-reports"].map(element);
const nodes = Object.fromEntries([...buttons, desk, dialog, guide, search].map(e => [e.name, e]));
vm.runInNewContext(source, {document:{
  getElementById(id) { return nodes[id]; },
  get activeElement() { return active; },
  querySelector() { return dialog.open ? dialog : blocker; },
  addEventListener(type, cb, capture) { assert.equal(type,"keydown"); assert.equal(capture,true); handle=cb; },
}});
function key(k, options={}) {
  const event = {key:k, target:active, ...options, preventDefault() { this.defaultPrevented = true; }};
  handle(event);
  return Boolean(event.defaultPrevented);
}
buttons[0].focus();
assert.ok(key("F1"));
assert.equal(active, closeButton);
assert.ok(dialog.open);
assert.equal(key("!", {code:"Digit1", ctrlKey:true, shiftKey:true}), false);
dialog.close();
assert.equal(active, buttons[0], "closing restores the invoking focus");
guide.click(); assert.ok(dialog.open); dialog.close();
assert.ok(key("/")); assert.equal(active,search);
assert.equal(key("F1"),false); assert.equal(key("/"),false,"slash is normal typing in search");
buttons[0].focus();
for (let n=0; n<4; n++) {
  const code="Digit"+(n+1);
  assert.equal(key("x",{code,ctrlKey:true}),false, "modifier chord must be exact");
  assert.ok(key("x",{code,ctrlKey:true,shiftKey:true}));
  assert.equal(buttons[n].clicks,1);
  assert.equal(active,buttons[n]);
  assert.equal(key("x",{code,ctrlKey:true,shiftKey:true,repeat:true}),false);
}
assert.equal(key("F1",{isComposing:true}),false);
assert.equal(key("F1",{target:{isContentEditable:true}}),false);
blocker = element("visible modal or preview");
assert.equal(key("F1"),false); assert.equal(key("/"),false);
assert.equal(key("x", {code:"Digit1",ctrlKey:true,shiftKey:true}),false);
blocker=null;
buttons[1].disabled=true;
assert.equal(key("x",{code:"Digit2",ctrlKey:true,shiftKey:true}),false);
search.visible=false;
assert.equal(key("/"),false);
desk.visible=false;
assert.equal(key("F1"),false);
assert.match(html, /id="shortcuts-open"[^>]+aria-keyshortcuts="F1"/);
assert.match(html, /<dialog id="shortcuts-dialog"[^>]+aria-labelledby="shortcuts-heading"/);
assert.match(html, /<script src="keyboard-shortcuts.js" defer><\/script>/);
console.log("keyboard-shortcuts: guide, focus and restore, search, four destinations and input/modal guards passed");
