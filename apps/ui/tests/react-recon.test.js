"use strict";

/**
 * The opt-in switch and the lazy bundle load, tested without a browser.
 *
 * Three failure modes a screenshot cannot catch are covered here: a user with
 * no flag must never fetch the bundle; a bundle that fails must not have removed
 * the legacy pane first; and the desktop flag (read from `get_state`, because
 * pywebview percent-encodes a query string in a local path) must actually be
 * consulted when the URL and storage are silent.
 */

const assert = require("node:assert/strict");
const path = require("node:path");

const uiDir = path.join(__dirname, "..");
const recon = require(path.join(uiDir, "react-recon.js"));

// ---- the switch ----------------------------------------------------------

assert.equal(recon.SCREEN, "recon");
assert.equal(recon.SCRIPT_SRC, "vendor/ui-react.js");

// Nothing set: legacy. This is the default a user gets.
assert.equal(recon.resolveChoice("", null), "legacy");
assert.equal(recon.resolveChoice("?other=1", null), "legacy");

// Query opt-in, every spelling the loader accepts.
for (const value of ["react", "new", "on", "1", "true", "yes", "REACT"]) {
  assert.equal(recon.resolveChoice(`?recon=${value}`, null), "react", value);
}

// A query value always wins, so support can force the old screen even on a
// machine that was opted in earlier.
assert.equal(recon.resolveChoice("?recon=legacy", "on"), "legacy");
assert.equal(recon.resolveChoice("?recon=off", "react"), "legacy");
assert.equal(recon.resolveChoice("?recon=react", "off"), "react");

// A stored choice applies when the URL says nothing.
assert.equal(recon.resolveChoice("", "on"), "react");
assert.equal(recon.resolveChoice("", "off"), "legacy");

// A typo is ignored rather than guessed at.
assert.equal(recon.resolveChoice("?recon=rekat", "on"), "react");
assert.equal(recon.resolveChoice("?recon=rekat", null), "legacy");

// ---- fake browser --------------------------------------------------------

function element(tag) {
  const attrs = {};
  return {
    tagName: tag,
    className: "",
    src: "",
    children: [],
    setAttribute(name, value) {
      attrs[name] = String(value);
    },
    getAttribute(name) {
      return attrs[name] === undefined ? null : attrs[name];
    },
    appendChild(child) {
      this.children.push(child);
      return child;
    },
    replaceChildren(...next) {
      this.children = next;
    },
  };
}

function withBrowser({ search = "", mount, state }, run) {
  const pane = element("main");
  const legacyHeader = element("header");
  pane.replaceChildren(legacyHeader);

  const appended = [];
  const document = {
    getElementById(id) {
      return id === "pane-recon" ? pane : null;
    },
    createElement: element,
    head: {
      appendChild(script) {
        appended.push(script);
        // The real script would execute, define the global and then fire load.
        if (mount) {
          globalThis.window.CAUiReact = {
            mountScreen(options) {
              mount(options);
            },
          };
          script.onload();
        } else {
          script.onerror();
        }
      },
    },
  };

  const window = { location: { search }, localStorage: null };
  if (state) {
    window.pywebview = {
      api: {
        get_state() {
          state.calls += 1;
          return Promise.resolve(state.value);
        },
      },
    };
  }

  globalThis.window = window;
  globalThis.document = document;
  recon._resetForTests();
  return Promise.resolve()
    .then(() => run({ pane, legacyHeader, appended, window }))
    .finally(() => {
      recon._resetForTests();
      delete globalThis.window;
      delete globalThis.document;
    });
}

async function withQuietConsole(run) {
  const original = console.error;
  const captured = [];
  console.error = (...args) => captured.push(args);
  try {
    await run(captured);
  } finally {
    console.error = original;
  }
}

async function main() {
  // No flag anywhere, no shell: legacy, and no script is requested.
  await withBrowser({ mount: null }, async ({ pane, appended }) => {
    assert.equal(recon.active(), false);
    assert.equal(await recon.open(), false);
    assert.equal(appended.length, 0, "the bundle is never fetched for a legacy user");
    assert.equal(pane.children.length, 1, "the legacy pane is untouched");
    assert.equal(recon.ownsPane(), false);
  });

  // The shell says the screen is switched off.
  const offState = { calls: 0, value: { ui_react_recon: false } };
  await withBrowser({ mount: null, state: offState }, async ({ appended }) => {
    assert.equal(await recon.open(), false);
    assert.equal(offState.calls, 1, "the desktop flag is consulted once");
    assert.equal(appended.length, 0);
  });

  // The shell says it is switched on: mount, and only then swap the pane.
  const mountedTargets = [];
  const onState = { calls: 0, value: { ui_react_recon: true } };
  await withBrowser(
    {
      state: onState,
      mount(options) {
        mountedTargets.push(options);
      },
    },
    async ({ pane, appended }) => {
      assert.equal(await recon.open(), true);

      assert.equal(onState.calls, 1);
      assert.equal(recon.active(), true);
      assert.equal(recon.ownsPane(), true);
      assert.equal(appended.length, 1, "one script tag for the bundle");
      assert.equal(appended[0].src, "vendor/ui-react.js");
      assert.equal(appended[0].getAttribute("data-ca-react-bundle"), "recon");
      assert.equal(mountedTargets.length, 1);
      assert.equal(mountedTargets[0].screen, "recon");
      assert.equal(mountedTargets[0].target.className, "ca-react-holder");

      assert.equal(pane.getAttribute("data-ca-react-pane"), "recon");
      assert.equal(pane.children.length, 1);
      assert.equal(pane.children[0], mountedTargets[0].target);

      // Opening the pane again must not stack a second React root, and must
      // not ask the shell again.
      assert.equal(await recon.open(), true);
      assert.equal(onState.calls, 1, "the decision is cached for the session");
      assert.equal(appended.length, 1);
      assert.equal(mountedTargets.length, 1);
    },
  );

  // A URL opt-in wins without asking the shell at all (the plain-browser path).
  await withBrowser(
    {
      search: "?recon=react",
      state: { calls: 0, value: { ui_react_recon: false } },
      mount() {},
    },
    async ({ appended }) => {
      assert.equal(await recon.open(), true);
      assert.equal(appended.length, 1);
    },
  );

  // A URL "legacy" beats a shell that is switched on.
  await withBrowser(
    {
      search: "?recon=legacy",
      state: { calls: 0, value: { ui_react_recon: true } },
      mount() {},
    },
    async ({ appended }) => {
      assert.equal(await recon.open(), false);
      assert.equal(appended.length, 0);
    },
  );

  // A bundle that cannot load resolves false and leaves the legacy pane alone,
  // which is what lets app.js fall through to the old screen.
  await withQuietConsole(async (logged) => {
    await withBrowser(
      { search: "?recon=react", mount: null },
      async ({ pane, legacyHeader, appended }) => {
        assert.equal(await recon.open(), false);
        assert.equal(appended.length, 1);
        assert.equal(pane.children.length, 1);
        assert.equal(pane.children[0], legacyHeader, "legacy pane survived the failure");
        assert.equal(pane.getAttribute("data-ca-react-pane"), null);
        assert.equal(recon.ownsPane(), false);
      },
    );
    assert.equal(logged.length, 1, "the failure is reported, not swallowed silently");
  });

  // The failed load is not cached: the next open tries again.
  await withQuietConsole(async () => {
    await withBrowser(
      { search: "?recon=react", mount: null },
      async ({ appended }) => {
        assert.equal(await recon.open(), false);
        assert.equal(await recon.open(), false);
        assert.equal(appended.length, 2, "a failure is retried, not frozen");
      },
    );
  });
}

main()
  .then(() => {
    console.log("react-recon switch and lazy loader tests passed");
  })
  .catch((error) => {
    console.error(error);
    process.exit(1);
  });
