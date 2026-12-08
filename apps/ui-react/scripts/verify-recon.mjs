#!/usr/bin/env node
/**
 * Verification and screenshots for the Reconciliation Control Centre, driven
 * over a real `file://` URL.
 *
 * Everything here is a property the screen has to hold for a chartered
 * accountant to trust it at a glance:
 *
 *   1. classic script only, no module script, no remote request;
 *   2. mock mode is labelled as mock on the face of the screen;
 *   3. the scope strip names the client, period, type and financial year, and
 *      never leaves "all clients" figures under a bare title;
 *   4. eight KPI cards in a fixed four-column grid, so a figure can be compared
 *      with the one under it; none is blank once data lands;
 *   5. the table header sticks, no header clips, the action column never wraps
 *      at 1662 or at 1100, and the narrow pane scrolls instead of squeezing;
 *   6. filters actually narrow the figures, are shown as applied chips, and
 *      Clear returns to the all-clients view with its warning;
 *   7. loading, empty, error, envelope-error and no-bridge states all render.
 *
 * Run after `npm run build`:  node scripts/verify-recon.mjs
 */

import { spawn } from "node:child_process";
import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import { existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const project = resolve(here, "..");
const reconFile = join(project, "dist", "recon.html");
const shots = join(project, "dist", "shots-recon");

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
        for (const handler of this.#handlers.get(message.method) ?? []) handler(message.params);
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
    throw new Error(
      `page threw: ${result.exceptionDetails.exception?.description ?? "unknown"}`,
    );
  }
  return result.result.value;
}

async function waitFor(cdp, expression, label, timeoutMs = 8000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await evaluate(cdp, expression)) return true;
    await sleep(80);
  }
  throw new Error(`timed out waiting for ${label}`);
}

async function viewport(cdp, width, height) {
  await cdp.send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 1,
    mobile: false,
  });
  await sleep(200);
}

async function shoot(cdp, name) {
  const shot = await cdp.send("Page.captureScreenshot", { format: "png" });
  await writeFile(join(shots, name), Buffer.from(shot.data, "base64"));
}

async function navigate(cdp, url, readyExpression, label) {
  await cdp.send("Page.navigate", { url });
  await waitFor(cdp, "document.readyState === 'complete'", `${label} document`);
  await waitFor(cdp, readyExpression, label);
}

/** Sets a native select and fires the event React listens for. */
const setSelect = (id, value) => `(() => {
  const select = document.getElementById(${JSON.stringify(id)});
  select.value = ${JSON.stringify(value)};
  select.dispatchEvent(new Event('change', { bubbles: true }));
  return true;
})()`;

const tableProbe = `(() => {  const box = document.querySelector('.cu-table__scroll');
  const head = document.querySelector('.cu-table__el thead th');
  const offset = () => Math.round(head.getBoundingClientRect().top - box.getBoundingClientRect().top);
  const before = offset();
  box.scrollTop = 200;
  const after = offset();
  const cell = document.querySelector('.cu-table__el td[data-col="actions"]');
  const buttons = Array.from(cell.querySelectorAll('button'));
  return {
    stickyBefore: before,
    stickyAfter: after,
    scrolled: box.scrollTop,
    headersClipped: Array.from(document.querySelectorAll('.cu-table__el thead th'))
      .filter((th) => th.scrollWidth > th.clientWidth + 1 || th.scrollHeight > th.clientHeight + 1)
      .map((th) => th.textContent.trim()),
    actions: {
      tops: new Set(buttons.map((b) => Math.round(b.getBoundingClientRect().top))).size,
      whiteSpace: getComputedStyle(cell).whiteSpace,
      clipped: cell.scrollWidth > cell.clientWidth + 1,
      labels: buttons.map((b) => b.textContent.trim()).join('+'),
      ariaLabels: buttons.map((b) => b.getAttribute('aria-label') || '').filter(Boolean).length,
    },
    overflow: { scroll: box.scrollWidth, client: box.clientWidth },
  };
})()`;

async function main() {
  if (!existsSync(reconFile)) {
    console.error("No dist/recon.html. Run `npm run build` first.");
    process.exit(1);
  }
  await mkdir(shots, { recursive: true });

  const chrome = findChrome();
  const profile = await mkdtemp(join(tmpdir(), "ca-recon-cdp-"));
  const port = 9334;
  const base = pathToFileURL(reconFile).href;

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
      "--window-size=1662,1047",
      base,
    ],
    { stdio: "ignore" },
  );

  const failures = [];
  const notes = [];
  const requests = [];
  const consoleErrors = [];
  let cdp;

  const expect = (condition, message) => {
    if (!condition) failures.push(message);
  };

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
        consoleErrors.push(params.args.map((arg) => arg.value ?? arg.description ?? "").join(" "));
      }
    });
    cdp.on("Log.entryAdded", (params) => {
      if (params.entry.level === "error") consoleErrors.push(params.entry.text);
    });

    await cdp.send("Runtime.enable");
    await cdp.send("Network.enable");
    await cdp.send("Page.enable");
    await cdp.send("Log.enable").catch(() => {});

    /* ---- 1. the shipping shape, at the desktop window size ------------ */

    await viewport(cdp, 1662, 1047);
    await navigate(
      cdp,
      base,
      "!!document.querySelector('td[data-col=\"actions\"]')",
      "runs table",
    );

    const shape = await evaluate(
      cdp,
      `({
        protocol: location.protocol,
        moduleScripts: Array.from(document.scripts).filter((s) => s.type === 'module').length,
        global: typeof window.CAUiReact,
        mode: document.querySelector('.cu-recon').getAttribute('data-bridge-mode'),
        state: document.querySelector('.cu-recon').getAttribute('data-state'),
        mounted: document.getElementById('ca-react-recon-root').getAttribute('data-ca-react-mounted'),
        viewport: [innerWidth, innerHeight],
      })`,
    );
    expect(shape.protocol === "file:", `protocol is ${shape.protocol}`);
    expect(shape.moduleScripts === 0, `${shape.moduleScripts} module script(s)`);
    expect(shape.global === "object", `window.CAUiReact is ${shape.global}`);
    expect(shape.mode === "mock", `bridge mode is ${shape.mode}, expected mock`);
    expect(shape.mounted === "recon", `mount attribute is ${shape.mounted}`);
    expect(shape.viewport[0] === 1662 && shape.viewport[1] === 1047, `viewport is ${shape.viewport}`);
    const remote = requests.filter((url) => /^https?:/i.test(url));
    expect(remote.length === 0, `remote request(s): ${remote.join(", ")}`);
    notes.push(
      `file:// page, 0 module scripts, ${requests.length} requests, ${remote.length} remote, viewport ${shape.viewport.join("x")}`,
    );

    /* ---- 2. mock data is labelled ------------------------------------- */

    const mockLabel = await evaluate(
      cdp,
      "document.querySelector('.cu-recon__mock')?.innerText ?? ''",
    );
    expect(/Mock data/.test(mockLabel), "mock banner missing");
    expect(/synthetic/i.test(mockLabel), "mock banner does not say the data is synthetic");
    notes.push(`mock banner: "${mockLabel.replace(/\s+/g, " ").slice(0, 96)}…"`);

    /* ---- 3. the scope strip names whose books are on screen ----------- */

    const scope = await evaluate(
      cdp,
      `(() => {
        const items = Array.from(document.querySelectorAll('.cu-scope__item'));
        return {
          labels: items.map((i) => i.querySelector('dt').textContent.trim()),
          values: items.map((i) => i.querySelector('dd').textContent.trim()),
          chips: Array.from(document.querySelectorAll('.cu-chip')).map((c) => c.innerText.trim()),
          warn: document.querySelector('.cu-scope__warn')?.innerText ?? '',
        };
      })()`,
    );
    expect(
      scope.labels.join("|") === "Client|Period|Reconciliation type|Financial year",
      `scope strip labels are ${scope.labels.join(", ")}`,
    );
    expect(scope.values[0] === "Kara Textiles Pvt Ltd", `scope client is "${scope.values[0]}"`);
    expect(/Sep 2026/.test(scope.values[1]), `scope period is "${scope.values[1]}"`);
    expect(scope.values[3] === "FY 2026-27", `scope financial year is "${scope.values[3]}"`);
    expect(
      scope.values[2] === "All reconciliation types" || scope.values[2].length > 0,
      "scope type row is empty",
    );
    expect(scope.warn === "", "all-clients warning shown while one client is scoped");
    expect(scope.chips.length === 2, `expected 2 applied chips, got ${scope.chips.length}`);
    notes.push(`scope: ${scope.values.join(" · ")}`);
    notes.push(`applied chips: ${scope.chips.join(" / ")}`);

    /* ---- 4. eight KPI cards, aligned in four columns ------------------ */

    const kpi = await evaluate(
      cdp,
      `(() => {
        const figures = Array.from(document.querySelectorAll('.cu-recon__kpis .cu-stat__figure'))
          .map((f) => f.textContent.trim());
        const cards = Array.from(document.querySelectorAll('.cu-recon__kpis .cu-stat')).map((c) => {
          const r = c.getBoundingClientRect();
          return { left: Math.round(r.left), top: Math.round(r.top), width: Math.round(r.width) };
        });
        return {
          figures,
          lefts: [...new Set(cards.map((c) => c.left))].sort((a, b) => a - b),
          tops: [...new Set(cards.map((c) => c.top))].sort((a, b) => a - b),
          widths: [...new Set(cards.map((c) => c.width))],
        };
      })()`,
    );
    expect(kpi.figures.length === 8, `expected 8 KPI figures, got ${kpi.figures.length}`);
    expect(!kpi.figures.includes("—"), `a KPI figure is blank: ${kpi.figures.join(", ")}`);
    expect(kpi.lefts.length === 4, `KPI cards form ${kpi.lefts.length} columns, expected 4`);
    expect(kpi.tops.length === 2, `KPI cards form ${kpi.tops.length} rows, expected 2`);
    expect(kpi.widths.length === 1, `KPI cards have ${kpi.widths.length} different widths`);
    notes.push(`KPIs: ${kpi.figures.join(" · ")}`);
    notes.push(`KPI grid: 4 columns x 2 rows, one card width (${kpi.widths[0]}px)`);

    /* ---- 5. table geometry at 1662 ------------------------------------ */

    const wide = await evaluate(cdp, tableProbe);
    expect(wide.headersClipped.length === 0, `clipped headers: ${wide.headersClipped.join(", ")}`);
    expect(wide.actions.tops === 1, "action buttons wrapped onto two lines at 1662");
    expect(wide.actions.whiteSpace === "nowrap", `action cell white-space is ${wide.actions.whiteSpace}`);
    expect(!wide.actions.clipped, "action column content is clipped at 1662");
    expect(wide.actions.ariaLabels === 3, `only ${wide.actions.ariaLabels} action buttons have accessible names`);
    expect(
      wide.overflow.scroll <= wide.overflow.client + 1,
      `table overflows at 1662: ${wide.overflow.scroll} > ${wide.overflow.client}`,
    );
    notes.push(`actions "${wide.actions.labels}" on one line, nowrap, unclipped, 3 aria-labels`);
    notes.push(`no clipped headers; table ${wide.overflow.scroll}px in ${wide.overflow.client}px at 1662`);
    await evaluate(cdp, "document.querySelector('.cu-table__scroll').scrollTop = 0");
    await shoot(cdp, "01-control-centre-1662x1047.png");

    /* ---- 6. the type filter names itself in the scope strip ---------- */

    await evaluate(cdp, setSelect("recon-filter-type", "gst_2b_purchase_register"));
    await waitFor(
      cdp,
      "document.querySelectorAll('.cu-scope__item dd')[2]?.textContent.includes('GSTR-2B vs Purchase Register')",
      "scope strip to name the selected type",
    );
    const typed = await evaluate(
      cdp,
      `({
        rows: document.querySelectorAll('.cu-table__el tbody tr').length,
        chips: document.querySelectorAll('.cu-chip').length,
        type: document.querySelectorAll('.cu-scope__item dd')[2].textContent.trim(),
      })`,
    );
    expect(typed.rows === 1, `type filter left ${typed.rows} rows, expected 1`);
    expect(typed.chips === 3, `expected 3 chips with a type applied, got ${typed.chips}`);
    notes.push(`type filter: scope type "${typed.type}", ${typed.rows} row, ${typed.chips} chips`);
    await evaluate(cdp, setSelect("recon-filter-type", ""));
    await waitFor(
      cdp,
      "document.querySelectorAll('.cu-chip').length === 2",
      "type chip to be removed",
    );

    /* ---- 7. filters narrow the screen, and say so --------------------- */

    const beforeFilter = await evaluate(
      cdp,
      "document.querySelectorAll('.cu-table__el tbody tr').length",
    );
    await evaluate(cdp, setSelect("recon-filter-client", "3"));
    await waitFor(
      cdp,
      "document.querySelector('.cu-scope__item dd')?.textContent.trim() === 'Sahyadri Foods LLP'",
      "scope strip to follow the client filter",
    );
    const filtered = await evaluate(
      cdp,
      `({
        rows: document.querySelectorAll('.cu-table__el tbody tr').length,
        chips: Array.from(document.querySelectorAll('.cu-chip')).map((c) => c.innerText.trim()),
        client: document.querySelector('.cu-scope__item dd').textContent.trim(),
        period: document.querySelectorAll('.cu-scope__item dd')[1].textContent.trim(),
        state: document.querySelector('.cu-filterbar__state').textContent.trim(),
      })`,
    );
    expect(filtered.rows < beforeFilter, `client filter did not reduce rows (${filtered.rows} of ${beforeFilter})`);
    expect(filtered.rows === 2, `expected 2 Sahyadri runs, got ${filtered.rows}`);
    expect(filtered.chips.length === 1, `expected 1 applied chip, got ${filtered.chips.length}`);
    expect(filtered.period === "All periods", `period should reset when the client changes, got "${filtered.period}"`);
    notes.push(`client filter: ${filtered.rows} rows, scope "${filtered.client} / ${filtered.period}", chip "${filtered.chips[0]}"`);

    /* ---- 7. Clear returns to all clients, with the warning ------------ */

    await evaluate(
      cdp,
      `(() => {
        const button = Array.from(document.querySelectorAll('button')).find(
          (b) => b.textContent.trim() === 'Clear all filters',
        );
        button.click();
        return true;
      })()`,
    );
    await waitFor(
      cdp,
      "document.querySelector('.cu-scope__item dd')?.textContent.trim() === 'All clients'",
      "all-clients scope after clearing",
    );
    const cleared = await evaluate(
      cdp,
      `({
        rows: document.querySelectorAll('.cu-table__el tbody tr').length,
        chips: document.querySelectorAll('.cu-chip').length,
        warning: document.querySelector('.cu-scope__warn')?.innerText ?? '',
        scopePill: document.querySelector('.cu-scope .cu-pill').textContent.trim(),
      })`,
    );
    expect(cleared.rows === 10, `expected 10 runs after clearing, got ${cleared.rows}`);
    expect(cleared.chips === 0, `${cleared.chips} chips remain after clearing`);
    expect(
      /combine every client/.test(cleared.warning),
      "all-clients warning missing after clearing",
    );
    expect(cleared.scopePill === "All clients, all years", `scope pill reads "${cleared.scopePill}"`);
    notes.push(`cleared: 10 runs, warning "${cleared.warning.replace(/\s+/g, " ").slice(0, 70)}…"`);

    /* ---- 8. sticky header, proved where there are enough rows to scroll -- */

    const scrolled = await evaluate(cdp, tableProbe);
    expect(scrolled.scrolled > 0, "the table box did not scroll, so stickiness is unproved");
    expect(
      Math.abs(scrolled.stickyAfter - scrolled.stickyBefore) <= 1,
      `header moved ${scrolled.stickyBefore} -> ${scrolled.stickyAfter}px while scrolling`,
    );
    expect(scrolled.headersClipped.length === 0, "a header clipped once rows scrolled under it");
    notes.push(
      `sticky header held at ${scrolled.stickyAfter}px with scrollTop=${scrolled.scrolled} (10 rows)`,
    );
    await evaluate(cdp, "document.querySelector('.cu-table__scroll').scrollTop = 0");
    await shoot(cdp, "02-all-clients-with-warning.png");

    /* ---- 9. narrow pane: scrolls, never squeezes ---------------------- */

    await viewport(cdp, 1100, 1047);
    const narrow = await evaluate(cdp, tableProbe);
    expect(narrow.actions.tops === 1, "action buttons wrapped at 1100");
    expect(narrow.actions.whiteSpace === "nowrap", "action cell is not nowrap at 1100");
    expect(!narrow.actions.clipped, "action column content is clipped at 1100");
    expect(narrow.headersClipped.length === 0, `clipped headers at 1100: ${narrow.headersClipped.join(", ")}`);
    expect(
      narrow.overflow.scroll > narrow.overflow.client + 1,
      "table did not switch to horizontal scrolling at 1100",
    );
    notes.push(
      `at 1100: table scrolls (${narrow.overflow.scroll} > ${narrow.overflow.client}), actions still "${narrow.actions.labels}" on one line`,
    );
    await evaluate(cdp, "document.querySelector('.cu-table__scroll').scrollTop = 0");
    await shoot(cdp, "03-control-centre-1100.png");
    await evaluate(
      cdp,
      `(() => {
        const box = document.querySelector('.cu-table__scroll');
        box.scrollLeft = box.scrollWidth;
        return box.scrollLeft;
      })()`,
    );
    await sleep(150);
    await shoot(cdp, "04-1100-action-column.png");
    notes.push("shot 04 shows the action column at the far right of the narrow pane");

    /* ---- 9. screen-reader labels on every select ---------------------- */

    await viewport(cdp, 1662, 1047);
    const labels = await evaluate(
      cdp,
      `Array.from(document.querySelectorAll('.cu-field select')).map((s) => ({
        id: s.id,
        label: s.labels && s.labels.length ? s.labels[0].textContent.trim() : '',
      }))`,
    );
    expect(labels.length === 7, `expected 7 filter selects, got ${labels.length}`);
    expect(labels.every((entry) => entry.label), "a filter select has no associated label");
    notes.push(`7 selects, each with a label: ${labels.map((l) => l.label).join(", ")}`);

    /* ---- 10. loading skeleton on first paint -------------------------- */

    await navigate(
      cdp,
      `${base}?state=slow`,
      "document.querySelectorAll('.cu-recon__stat-skeleton').length === 8",
      "KPI skeletons",
    );
    const loading = await evaluate(
      cdp,
      `({
        skeletons: document.querySelectorAll('.cu-recon__stat-skeleton').length,
        tableSkeletons: document.querySelectorAll('.cu-table__el tbody .cu-skeleton__bar--row').length,
        state: document.querySelector('.cu-recon').getAttribute('data-state'),
        busy: document.querySelector('[aria-labelledby="recon-position-title"]').getAttribute('aria-busy'),
      })`,
    );
    expect(loading.skeletons === 8, `expected 8 stat skeletons, got ${loading.skeletons}`);
    expect(loading.tableSkeletons > 0, "runs table showed no skeleton rows while loading");
    expect(loading.state === "loading", `state is ${loading.state} during first paint`);
    expect(loading.busy === "true", "position section is not aria-busy while loading");
    notes.push(`first paint: ${loading.skeletons} stat skeletons, ${loading.tableSkeletons} row skeletons, aria-busy`);
    await shoot(cdp, "05-loading-first-paint.png");

    /* ---- 11. empty ----------------------------------------------------- */

    await navigate(
      cdp,
      `${base}?state=empty`,
      "!!document.querySelector('.cu-state[data-variant=\"empty\"]')",
      "empty state",
    );
    const emptyText = await evaluate(
      cdp,
      "document.querySelector('.cu-state[data-variant=\"empty\"]').innerText",
    );
    expect(/No reconciliation has been run yet/.test(emptyText), "empty state text is wrong");
    notes.push(`empty: "${emptyText.replace(/\s+/g, " ").slice(0, 80)}…"`);
    await shoot(cdp, "06-empty.png");

    /* ---- 12. bridge raises -------------------------------------------- */

    await navigate(
      cdp,
      `${base}?state=error`,
      "!!document.querySelector('.cu-state[data-variant=\"error\"]')",
      "error state",
    );
    const errorText = await evaluate(
      cdp,
      "document.querySelector('.cu-state[data-variant=\"error\"]').innerText",
    );
    expect(/RuntimeError/.test(errorText), "error state lost the Python exception name");
    expect(/database is locked/.test(errorText), "error state lost the Python message");
    notes.push(`error state: "${errorText.replace(/\s+/g, " ").slice(0, 110)}…"`);
    await shoot(cdp, "07-error-bridge-raises.png");

    /* ---- 13. the other failure path: {ok:false} ----------------------- */

    await navigate(
      cdp,
      `${base}?state=envelope`,
      "!!document.querySelector('.cu-state[data-variant=\"error\"]')",
      "envelope error state",
    );
    const envelopeText = await evaluate(
      cdp,
      "document.querySelector('.cu-state[data-variant=\"error\"]').innerText",
    );
    expect(
      /reported a failure/.test(envelopeText),
      "{ok:false} did not surface as a service failure",
    );
    notes.push("{ok:false} envelope rendered the same error state");

    /* ---- 14. no bridge and no mock ------------------------------------ */

    await navigate(
      cdp,
      `${base}?bridge=none`,
      "!!document.querySelector('.cu-state[data-variant=\"unavailable\"]')",
      "unavailable state",
    );
    const absentText = await evaluate(
      cdp,
      "document.querySelector('.cu-state[data-variant=\"unavailable\"]').innerText",
    );
    expect(/needs the desktop app/.test(absentText), "unavailable state text is wrong");
    notes.push(`no bridge: "${absentText.replace(/\s+/g, " ").slice(0, 80)}…"`);
    await shoot(cdp, "08-no-bridge.png");

    /* ---- 15. console -------------------------------------------------- */

    if (consoleErrors.length > 0) {
      failures.push(`console error(s): ${consoleErrors.join(" | ")}`);
    } else {
      notes.push("no console errors across every state");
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
  console.log("\nPASS  control centre over file://: labelled mock data, named scope,");
  console.log("      aligned KPIs, sticky unclipped table, unwrapping actions at");
  console.log("      1662 and 1100, working filters, and every state rendered.");
  console.log(`      screenshots: ${shots}`);
}

await main();
