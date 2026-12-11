#!/usr/bin/env node
/**
 * file:// smoke test for the built bundle.
 *
 * This is the check that matters. The desktop shell loads `ui/index.html` as a
 * `file://` URL inside WebView2, and Chromium's rules for that origin differ
 * from `http://localhost` in exactly the ways this bundle could fail: module
 * scripts are refused, subresource URLs resolve against a file path, and some
 * request paths are blocked outright. A dev-server check proves none of that.
 *
 * It launches headless Chrome against the built demo over `file://`, drives it
 * over the DevTools protocol, and asserts:
 *   1. React mounted and rows rendered, with zero `<script type="module">`;
 *   2. no request left the machine, and no console error was logged;
 *   3. the table header stays put when its box scrolls;
 *   4. the action column does not wrap or clip;
 *   5. no header cell is clipped in either axis;
 *   6. a Python-shaped rejection renders the error state with the exception name;
 *   7. a bridge that arrives late flips the connection to `ready`;
 *   8. an `{ok:false}` envelope also throws.
 *
 * Run: node scripts/verify-file-url.mjs
 */

import { spawn } from "node:child_process";
import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const project = resolve(here, "..");
const demoFile = join(project, "dist", "demo.html");
const shots = join(project, "dist", "shots");

const CHROME_CANDIDATES = [
  process.env.CHROME_PATH,
  "C:/Program Files/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
].filter(Boolean);

const findChrome = () => {
  const found = CHROME_CANDIDATES.find((path) => existsSync(path));
  if (!found) throw new Error("Chrome or Edge not found. Set CHROME_PATH.");
  return found;
};

const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

class Cdp {
  #socket;
  #id = 0;
  #pending = new Map();
  #handlers = new Map();

  constructor(socket) {
    this.#socket = socket;
    socket.addEventListener("message", (event) => {
      const message = JSON.parse(event.data);
      if (message.id && this.#pending.has(message.id)) {
        const { resolve: ok, reject } = this.#pending.get(message.id);
        this.#pending.delete(message.id);
        if (message.error) reject(new Error(JSON.stringify(message.error)));
        else ok(message.result);
        return;
      }
      if (message.method) {
        for (const handler of this.#handlers.get(message.method) ?? []) {
          handler(message.params);
        }
      }
    });
  }

  static async connect(wsUrl) {
    const socket = new WebSocket(wsUrl);
    await new Promise((ok, fail) => {
      socket.addEventListener("open", ok, { once: true });
      socket.addEventListener("error", fail, { once: true });
    });
    return new Cdp(socket);
  }

  on(method, handler) {
    const list = this.#handlers.get(method) ?? [];
    list.push(handler);
    this.#handlers.set(method, list);
  }

  send(method, params = {}) {
    const id = ++this.#id;
    return new Promise((ok, fail) => {
      this.#pending.set(id, { resolve: ok, reject: fail });
      this.#socket.send(JSON.stringify({ id, method, params }));
    });
  }

  close() {
    this.#socket.close();
  }
}

async function evaluate(cdp, expression) {
  const result = await cdp.send("Runtime.evaluate", {
    expression,
    awaitPromise: true,
    returnByValue: true,
  });
  if (result.exceptionDetails) {
    const detail = result.exceptionDetails.exception?.description ?? "unknown";
    throw new Error(`page threw: ${detail}`);
  }
  return result.result.value;
}

async function waitFor(cdp, expression, label, timeoutMs = 5000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await evaluate(cdp, expression)) return true;
    await sleep(80);
  }
  throw new Error(`timed out waiting for ${label}`);
}

async function shoot(cdp, name) {
  const shot = await cdp.send("Page.captureScreenshot", { format: "png" });
  await writeFile(join(shots, name), Buffer.from(shot.data, "base64"));
}

const clickByText = (text, exact = true) => `(() => {
  const button = Array.from(document.querySelectorAll('button')).find((element) =>
    ${exact ? `element.textContent.trim() === ${JSON.stringify(text)}` : `element.textContent.trim().startsWith(${JSON.stringify(text)})`});
  if (!button) throw new Error('no button matching ${text}');
  button.click();
  return true;
})()`;

async function main() {
  if (!existsSync(demoFile)) {
    console.error("No dist/demo.html. Run `npm run build` first.");
    process.exit(1);
  }
  await mkdir(shots, { recursive: true });

  const chrome = findChrome();
  const profile = await mkdtemp(join(tmpdir(), "ca-react-cdp-"));
  const port = 9333;
  const url = pathToFileURL(demoFile).href;

  const child = spawn(
    chrome,
    [
      "--headless=new",
      "--disable-gpu",
      "--no-first-run",
      "--no-default-browser-check",
      "--hide-scrollbars",
      `--remote-debugging-port=${port}`,
      `--user-data-dir=${profile}`,
      "--window-size=1440,1150",
      url,
    ],
    { stdio: "ignore" },
  );

  const failures = [];
  const notes = [];
  const requests = [];
  const consoleErrors = [];
  let cdp;

  try {
    let target = null;
    for (let attempt = 0; attempt < 60 && !target; attempt++) {
      await sleep(200);
      try {
        const list = await fetch(`http://127.0.0.1:${port}/json/list`).then((r) => r.json());
        target = list.find((entry) => entry.type === "page" && entry.webSocketDebuggerUrl);
      } catch {
        /* endpoint not up yet */
      }
    }
    if (!target) throw new Error("Chrome never exposed a page target");

    cdp = await Cdp.connect(target.webSocketDebuggerUrl);
    cdp.on("Network.requestWillBeSent", (params) => requests.push(params.request.url));
    cdp.on("Runtime.consoleAPICalled", (params) => {
      if (params.type === "error") {
        consoleErrors.push(
          params.args.map((arg) => arg.value ?? arg.description ?? "").join(" "),
        );
      }
    });
    cdp.on("Log.entryAdded", (params) => {
      if (params.entry.level === "error") consoleErrors.push(params.entry.text);
    });

    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    await cdp.send("Page.enable");
    await cdp.send("Log.enable").catch(() => {});

    // Reload so the listeners above see the whole boot, not just the tail.
    await cdp.send("Page.reload", { ignoreCache: true });
    await waitFor(
      cdp,
      "!!document.querySelector('td[data-col=\"actions\"]')",
      "real rows after reload",
    );

    /* ---- 1. file:// shape --------------------------------------------- */

    const protocol = await evaluate(cdp, "location.protocol");
    const moduleScripts = await evaluate(
      cdp,
      "Array.from(document.scripts).filter(s => s.type === 'module').length",
    );
    const globalType = await evaluate(cdp, "typeof window.CAUiReact");
    const declaredGlobal = await evaluate(
      cdp,
      "Object.keys(window.CAUiReact ?? {}).slice(0, 6).join(',')",
    );
    if (protocol !== "file:") failures.push(`page protocol is ${protocol}, not file:`);
    if (moduleScripts !== 0) failures.push(`${moduleScripts} module script(s) in the page`);
    if (globalType !== "object") failures.push(`window.CAUiReact is ${globalType}`);
    notes.push(`protocol ${protocol}, module scripts ${moduleScripts}, CAUiReact ${globalType}`);
    notes.push(`global exposes: ${declaredGlobal}…`);

    const remote = requests.filter((requestUrl) => /^https?:/i.test(requestUrl));
    if (remote.length > 0) failures.push(`remote request(s): ${remote.join(", ")}`);
    notes.push(`${requests.length} network requests, ${remote.length} of them remote`);

    /* ---- 2. rendered --------------------------------------------------- */

    const rowCount = await evaluate(
      cdp,
      "document.querySelectorAll('.cu-table__el tbody tr').length",
    );
    const mounted = await evaluate(
      cdp,
      "document.getElementById('ca-react-demo-root').getAttribute('data-ca-react-mounted')",
    );
    if (mounted !== "demo") failures.push(`mount attribute is ${mounted}`);
    notes.push(`${rowCount} rows rendered, mount attribute "${mounted}"`);
    await shoot(cdp, "01-loaded.png");

    /* ---- 3. sticky header ---------------------------------------------- */

    const sticky = await evaluate(
      cdp,
      `(() => {
        const box = document.querySelector('.cu-table__scroll');
        const head = document.querySelector('.cu-table__el thead th');
        const offset = () => Math.round(head.getBoundingClientRect().top - box.getBoundingClientRect().top);
        const before = offset();
        box.scrollTop = 200;
        return { before, after: offset(), scrolled: box.scrollTop };
      })()`,
    );
    if (Math.abs(sticky.after - sticky.before) > 1) {
      failures.push(`header moved ${sticky.before} -> ${sticky.after}px while scrolling`);
    } else {
      notes.push(`sticky header held at ${sticky.after}px with scrollTop=${sticky.scrolled}`);
    }

    /* ---- 4. actions never wrap or clip --------------------------------- */

    const actions = await evaluate(
      cdp,
      `(() => {
        const cell = document.querySelector('.cu-table__el td[data-col="actions"]');
        const buttons = Array.from(cell.querySelectorAll('button'));
        return {
          rowHeight: Math.round(cell.getBoundingClientRect().height),
          tops: new Set(buttons.map(b => Math.round(b.getBoundingClientRect().top))).size,
          whiteSpace: getComputedStyle(cell).whiteSpace,
          clipped: cell.scrollWidth > cell.clientWidth + 1,
          labels: buttons.map(b => b.textContent.trim()).join('+'),
        };
      })()`,
    );
    if (actions.tops !== 1) failures.push("action buttons wrapped onto two lines");
    if (actions.clipped) failures.push("action column content is clipped");
    if (actions.whiteSpace !== "nowrap") {
      failures.push(`action column white-space is ${actions.whiteSpace}`);
    }
    notes.push(
      `actions: "${actions.labels}" on one line, ${actions.rowHeight}px row, nowrap, unclipped`,
    );

    /* ---- 5. no clipped header ------------------------------------------ */

    const clippedHeaders = await evaluate(
      cdp,
      `Array.from(document.querySelectorAll('.cu-table__el thead th'))
        .filter(th => th.scrollWidth > th.clientWidth + 1 || th.scrollHeight > th.clientHeight + 1)
        .map(th => th.textContent.trim())`,
    );
    if (clippedHeaders.length > 0) {
      failures.push(`clipped header(s): ${clippedHeaders.join(", ")}`);
    } else {
      notes.push("every header cell fits in both axes");
    }

    /* ---- 5b. no horizontal overflow at full width ---------------------- */

    const overflow = await evaluate(
      cdp,
      `(() => {
        const box = document.querySelector('.cu-table__scroll');
        return { scrollWidth: box.scrollWidth, clientWidth: box.clientWidth };
      })()`,
    );
    if (overflow.scrollWidth > overflow.clientWidth + 1) {
      failures.push(
        `table overflows horizontally at 1440px: ${overflow.scrollWidth} > ${overflow.clientWidth}`,
      );
    } else {
      notes.push(`no horizontal overflow at 1440px (${overflow.scrollWidth}px of content)`);
    }

    /* ---- 5c. narrow pane scrolls instead of clipping ------------------- */

    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: 820,
      height: 1150,
      deviceScaleFactor: 1,
      mobile: false,
    });
    await sleep(300);
    const narrow = await evaluate(
      cdp,
      `(() => {
        const box = document.querySelector('.cu-table__scroll');
        const header = document.querySelector('.cu-table__el thead th');
        return {
          overflows: box.scrollWidth > box.clientWidth + 1,
          headerClipped: header.scrollWidth > header.clientWidth + 1 ||
                         header.scrollHeight > header.clientHeight + 1,
        };
      })()`,
    );
    if (!narrow.overflows) {
      failures.push("table did not switch to horizontal scrolling at 820px");
    }
    if (narrow.headerClipped) failures.push("first header cell is clipped at 820px");
    notes.push(
      narrow.overflows
        ? "at 820px the table scrolls horizontally and the first header still fits"
        : "at 820px the table did not overflow",
    );
    await shoot(cdp, "05-narrow.png");
    await cdp.send("Emulation.clearDeviceMetricsOverride");

    /* ---- 6. Python-shaped rejection ------------------------------------ */

    await evaluate(cdp, clickByText("Python raises"));
    await waitFor(
      cdp,
      "!!document.querySelector('.cu-state[data-variant=\"error\"]')",
      "error state",
    );
    const errorText = await evaluate(
      cdp,
      "document.querySelector('.cu-state[data-variant=\"error\"]').innerText",
    );
    if (!/ValueError/.test(errorText)) {
      failures.push(`error state lost the Python exception name: ${errorText}`);
    } else {
      notes.push(`error state: "${errorText.replace(/\s+/g, " ").slice(0, 110)}…"`);
    }
    await shoot(cdp, "02-python-error.png");

    /* ---- 7. late bridge ------------------------------------------------ */

    await evaluate(cdp, clickByText("Bridge arrives late"));
    await waitFor(
      cdp,
      `document.querySelector('.cu-screen__head .cu-pill').innerText.includes('Desktop bridge connected')`,
      "bridge ready pill",
    );
    const logText = await evaluate(cdp, "document.querySelector('[role=\"log\"]').innerText");
    if (!/pywebviewready/.test(logText)) failures.push("bridge log has no pywebviewready line");
    if (!/mode=ready/.test(logText)) failures.push("bridge log never reached mode=ready");
    notes.push("late bridge: pywebviewready seen, connection flipped to ready");
    await shoot(cdp, "03-late-bridge.png");

    /* ---- 8. envelope failure ------------------------------------------- */

    await evaluate(cdp, clickByText("Returns", false));
    await waitFor(
      cdp,
      `document.querySelector('.cu-state[data-variant="error"]')?.innerText.includes('run history')`,
      "envelope error state",
    );
    notes.push("{ok:false} envelope threw and rendered its own error state");

    /* ---- 9. dark theme ------------------------------------------------- */

    await evaluate(cdp, "location.search = '?theme=dark'");
    await waitFor(
      cdp,
      `document.querySelector('.cu-root')?.getAttribute('data-cu-theme') === 'dark'`,
      "dark theme",
    );
    await sleep(250);
    await shoot(cdp, "04-dark.png");
    notes.push("?theme=dark forced the dark token set");

    if (consoleErrors.length > 0) {
      failures.push(`console error(s): ${consoleErrors.join(" | ")}`);
    } else {
      notes.push("no console errors");
    }
  } finally {
    cdp?.close();
    child.kill();
  }

  for (const note of notes) console.log(`note: ${note}`);
  if (failures.length > 0) {
    console.error(`\nFAIL  ${failures.length} problem(s):`);
    for (const failure of failures) console.error(`  - ${failure}`);
    process.exit(1);
  }
  console.log("\nPASS  rendered over file://: classic script only, no remote request,");
  console.log("      sticky header, unclipped headers, unwrapped actions, both");
  console.log("      bridge failure paths, and a late bridge reaching ready.");
  console.log(`      screenshots: ${shots}`);
}

await main();
