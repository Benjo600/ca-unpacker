# React layer for the CA Unpacker desktop UI

The foundation for converting the desktop interface to React **one screen at a
time**, starting with Reconciliation. `apps/ui-react/` builds a self-contained
bundle, and the Reconciliation control centre is now wired into the real desktop
window **behind an opt-in switch** (§13): the legacy screen remains the default
and is what a user who has not opted in sees.

Apart from the switch, the loader and the packaging described in §9 and §13, no
existing file in `apps/ui/`, `apps/engine/`, `apps/desktop/` or `apps/web/` was
modified.

---

## 1. The three constraints, restated

1. **The shell loads a local file.** `apps/desktop/app.py` hands WebView2
   `(_bundle_root() / "ui" / "index.html").as_uri()` — a `file://` URL.
   Chromium refuses `<script type="module">` on that origin, which is why the
   current `index.html` uses classic script tags. The build must therefore emit
   **one classic script (IIFE)**, with asset URLs relative.
2. **The bridge is `window.pywebview.api`.** It is injected after page load,
   dispatches `pywebviewready`, may be absent in a plain browser, and rejects
   when Python raises. See `webview/js/api.js` in the installed pywebview:
   a Python exception is delivered as an `Error` whose `name` is the Python
   exception class and whose `message` is `str(exc)`.
3. **The UI must mount into the existing page, not replace it.** One element by
   id, no global style bleed, coexisting with the legacy app on every other
   screen.

## 2. Quick start

```powershell
cd apps\ui-react
npm ci                     # exact tree from package-lock.json
npm run build              # tsc --noEmit && vite build  ->  dist\ui-react.js
npm run check              # bundle inspector + WCAG contrast
npm run verify:file        # headless Chrome against the built demo over file://
npm run verify:recon       # control centre: states, filters, 1662/1100 screenshots
```

| Command | What it proves |
| --- | --- |
| `npm run dev` | iteration only. Serves the demo over `http://localhost`; **not** evidence. |
| `npm run build` | type-checks, then emits `dist/ui-react.js` (+ `dist/demo.html` and `dist/recon.html` copied from `public/`). |
| `npm run check` | the entry is one IIFE with no module syntax and no remote URL; every text token pair meets 4.5:1. |
| `npm run verify:file` | the built demo renders from `file://` with zero module scripts, zero remote requests, a sticky header, unclipped headers, unwrapped actions, and all three bridge behaviours. |
| `npm run verify:recon` | the control centre over `file://`: labelled mock data, named scope, eight aligned KPIs, a sticky unclipped table with unwrapping actions at 1662 and 1100, filters that narrow the figures, and every loading/empty/error/no-bridge state. Writes `dist/shots-recon/`. |

**Output:** `apps/ui-react/dist/ui-react.js` — 276 kB (81 kB gzip), plus
`dist/demo.html` and `dist/recon.html` for humans. There is no CSS file and no
second chunk. The build's last step copies the script to
`apps/ui/vendor/ui-react.js`, which is the committed file the desktop app loads;
`npm run check` fails if the two ever differ.

**To look at it:** open `apps/ui-react/dist/recon.html` or `dist/demo.html`
directly in Chrome, or run `npm run verify:recon` / `npm run verify:file` and
look in `dist/shots-recon/` and `dist/shots/`. `?theme=dark` and `?theme=light`
force a theme.

## 3. What is in the box

```
src/
  index.ts              entry: exports the API, auto-mounts on load
  bridge.ts             typed promise adapter for window.pywebview.api
  mount.tsx             injects the scoped stylesheet, mounts one screen by id
  screens/index.tsx     the screen registry ("demo", "recon")
  screens/recon/
    ReconControlCentre.tsx  the reconciliation screen
    columns.tsx         every runs column, grid-agnostic (value + render)
    FilterSelect.tsx    the one native-select adapter
    mock.ts             synthetic runs and filters, labelled on screen
  components/
    StatCard.tsx        stat card + StatRow
    DataTable.tsx       data table (sticky header, fixed actions column)
    StateBlock.tsx      empty / loading / error / unavailable
    icons.tsx           authored 24px inline SVG, 1.5px stroke
  styles/
    tokens.css          the design system, as CSS custom properties
    primitives.css      component styles, every selector under .cu-root
    screens.css         screen layout, every selector under .cu-root
  demo/
    Demo.tsx            the human-judgeable demo screen
    mock-data.ts        synthetic rows (labelled on screen)
  format.ts             en-IN money / count / date / percent formatting
scripts/
  inspect-bundle.mjs    fails the build on module syntax or a remote URL
  contrast.mjs          WCAG AA check for both themes
  verify-file-url.mjs   driven Chrome smoke test over file://
  verify-recon.mjs      control centre states, filters and screenshots
public/
  demo.html             copied to dist/ by the build
  recon.html            copied to dist/ by the build
```

## 4. The `file://` contract, and the evidence

`vite.config.ts` pins: `base: "./"`, `lib.formats: ["iife"]`,
`inlineDynamicImports: true`, `cssCodeSplit: false`, and
`process.env.NODE_ENV = "production"` (library mode does not define it, which
would otherwise ship React's development build).

Styles are **not** imported as `.css`. They are imported with `?raw` and
injected as one `<style>` element by `mount.tsx`. That is deliberate: a normal
CSS import makes Vite emit a second file, and the CSS-asset path is exactly
where a `url(...)` font reference sneaks back in. One script file, one style
block, no subresource.

`node scripts/inspect-bundle.mjs` reports:

```
bundle: D:\CA idea\apps\ui-react\dist\ui-react.js
size:   224.0 KiB
head:   "var CAUiReact=(function(Mt){\"use strict\";var ku={exports:{}},Oe={};/**\n * @license React\n * reac"
tail:   "Ef,Mt.whenBridgeReady=Bd,Object.defineProperty(Mt,Symbol.toStringTag,{value:\"Module\"}),Mt})({});"
note:   IIFE wrapper present; global assigned as window.CAUiReact
note:   5 URL string(s), all identifiers not requests: https://react.dev/errors/,
        http://www.w3.org/2000/svg, http://www.w3.org/1998/Math/MathML,
        http://www.w3.org/1999/xlink, http://www.w3.org/XML/1998/namespace
PASS  classic single-file bundle, no module syntax, no remote fetch.
```

The five URL strings are SVG/MathML namespace identifiers and React's
error-lookup format string. None is fetched; the inspector allows those three
prefixes and fails on anything else, and it separately fails if `fetch(`,
`XMLHttpRequest`, `sendBeacon`, `WebSocket`, `EventSource`, `importScripts` or a
service worker appears at all.

`node scripts/verify-file-url.mjs` then loads `dist/demo.html` from a real
`file://` URL in headless Chrome and reports:

```
note: protocol file:, module scripts 0, CAUiReact object
note: 2 network requests, 0 of them remote
note: 12 rows rendered, mount attribute "demo"
note: sticky header held at 0px with scrollTop=200
note: actions: "Review+Hold" on one line, 42px row, nowrap, unclipped
note: every header cell fits in both axes
note: error state: "ValueError: Purchase register has no GSTIN column…"
note: late bridge: pywebviewready seen, connection flipped to ready
note: {ok:false} envelope threw and rendered its own error state
note: ?theme=dark forced the dark token set
note: no console errors
PASS
```

The two network requests are the document and `ui-react.js`, both `file://`.

## 5. The bridge adapter (`src/bridge.ts`)

```ts
import { connectBridge } from "./bridge";

const bridge = await connectBridge({ timeoutMs: 10_000, mock: devHandlers });
if (bridge.mode === "absent") {
  // render StateBlock variant="unavailable"; the page is in a browser
}
const result = await bridge.call<{ rows: Row[] }>("get_recon_exceptions", { status: "open" });
```

| Situation | What the adapter does |
| --- | --- |
| **Bridge already there** | resolves immediately with `mode: "ready"`. |
| **Bridge arrives late** | listens for `pywebviewready` *and* polls every 60 ms; resolves as soon as `window.pywebview.api` appears. A screen mounted before the shell is ready simply waits. |
| **Bridge never arrives** | resolves with `mode: "mock"` when a mock was supplied, otherwise `mode: "absent"` — it never throws from `connectBridge`. An `absent` connection still rejects every call with `BridgeUnavailableError`, so a screen that forgets to check fails loudly instead of hanging. |
| **Python raises** | pywebview rejects with `Error(name = "ValueError", message = str(exc))`. The adapter re-throws a `BridgeCallError` with `code: "python-error"`, `pythonName: "ValueError"`, and message `"ValueError: <text>"`. `instanceof Error` works; `instanceof BridgeCallError` distinguishes it. |
| **Method returns `{ok:false, error}`** | the DesktopApi convention for a handled failure. `call()` throws a `BridgeCallError` with `code: "service-error"`, so screens have one failure path. `raw()` bypasses the envelope for methods with a different return shape. |
| **Method does not exist** | `BridgeUnavailableError` naming the method — the old build, not a crash. |

Negative results are not cached: a screen that gave up can call again and will
see a bridge that arrived meanwhile. Arguments are JSON-serialised by
pywebview, so only plain data crosses the bridge.

`createMockBridge(handlers)` gives a browser the same shape, including turning
a thrown handler into a `BridgeCallError` and preserving an `Error` whose `name`
is a Python class exactly as the shell delivers it (`RuntimeError: <text>`), so
demo and real failure paths render identically.

## 6. Design tokens (`src/styles/tokens.css`)

Three tiers, in priority order:

1. **The live shell.** `--cu-ink: var(--color-text, …)` and friends. Inside the
   app the React layer inherits whatever theme `skin/studio.css` currently has,
   in both light and dark, with no coupling and no fight. This is why the
   tokens are declared on `.cu-root` rather than `:root`.
2. **DESIGN.md** as the fallback when there is no shell: the graphite frontmatter
   for dark (`#0b0d0f` ground, `#111417` panel, `#171b1f`/`#1c2126` steps,
   `#eceef1` ink, `#4c7dff` accent, `#3fb950`/`#e0a33e`/`#f85149` state) and the
   documented light counterparts (`#2a5bd7` accent, `#1a7f37`→`#177a33` ok,
   `#9a6700`-family warn, `#cf222e`-family bad) on the cream/white surfaces the
   app actually uses.
3. **Forced themes** via `data-cu-theme="light|dark"` for the demo and for any
   screen that must sit on a light sheet inside a dark shell.

Type scale: 17 display / 13 headline / 12 title / 13 body / 11 label, 11px
floor, figures in the mono face with `font-variant-numeric: tabular-nums`.
Spacing: 2/6/8/10/12/14/16/18/20/22/28/32. Radii: 2/3/4/6, 6px ceiling. Row
height 42px, compact control 28px, control 34px. No gradient, no blur, no
transition on hover, one shadow token used nowhere yet.

`npm run check:contrast` measures every pair that carries text and fails below
4.5:1. All 13 pairs pass in both themes (4.69:1 … 16.75:1).

One deliberate deviation from DESIGN.md: the light `ok` ink is `#177a33`, not
`#1a7f37`, because the documented green measures 4.49:1 on the `ok` wash — one
hundredth under AA at 11px. The darker step measures 4.80:1. The reason is
recorded in the token file and enforced by the script.

## 7. The three primitives

**`StatCard`** — 11px label with an 8px state square, one mono figure, a hairline
rule, a meta line and an optional delta. No sparkline, no icon badge, no
gradient: DESIGN.md explicitly rejects the KPI-card SaaS dashboard.

**`DataTable`** — fixes the three things the legacy reconciliation table gets
wrong, by construction rather than by override:

- **Headers never clip.** `table-layout: fixed` plus a `min-width` floor means a
  narrow pane scrolls horizontally instead of squeezing a header into an
  ellipsis; header cells wrap to a second line instead.
- **The header is sticky.** `border-collapse: separate` is required for
  `position: sticky` on a `<th>` in Chromium — the collapsed model silently
  drops it — and the header cell carries an opaque fill so rows cannot show
  through. Verified: the header held at a 0px offset with `scrollTop = 200`.
- **The action column never wraps.** It is last, `nowrap`, with its own width.

Column widths are the caller's job and there is a trap worth recording. Give
**every** column a percentage and make them sum to exactly 100, including the
action column. A fixed-pixel action column pushes the total past 100%, and a
fixed-layout table then shrinks every column to compensate — which is how
headers start clipping again. `calc()` in a `<col>` width is not honoured either;
Chromium silently falls back to distributing all columns equally. The demo uses
18 / 11 / 13 / 8 / 10 / 10 / 9 / 9 % with a 12% action column, and a `minWidth`
of 1240px as the floor below which the wrapper scrolls.

**`StateBlock`** — `empty`, `loading`, `error`, `unavailable` in one box, so a
screen does not jump when data lands. The skeleton is opacity-only and stops
under `prefers-reduced-motion`.

## 8. Converting a screen later (Reconciliation first)

The Reconciliation screen lives at
`<main class="sheet practice-sheet recon-sheet hidden" id="pane-recon">` in
`apps/ui/index.html` (around line 772), inside a flex/grid sheet. The path is:

1. **The screen is written** at `src/screens/recon/ReconControlCentre.tsx` (see
   §12). It reads through `connectBridge` and calls `get_recon_control_centre`,
   `list_recon_runs` and `export_recon_run`. Payload types live in `bridge.ts`
   next to the method name — they belong with the call that produces them, not
   in the component.
2. **It is registered** in `screens/index.tsx` as `recon`.
3. **It is wired, behind a switch** (applied — see §13). `apps/ui/index.html`
   loads `react-recon.js`, and `app.js` asks it for the pane whenever
   Reconciliation opens. The bundle is only fetched at that moment. The legacy
   header, tabs and `#recon-centre` body stay in `index.html` and are what run
   unless `CA_UNPACKER_REACT_RECON` (or `?recon=react`) is set.
4. **Bridge calls are not a rewrite.** `recon-centre.js` already talks only to
   `window.pywebview.api`; the React screen calls the same methods with the same
   arguments. The Python side does not change.
5. **Delete the legacy pane** in a separate commit once Ben has signed off, and
   drop its CSS. Do not delete `recon-centre.js` while any legacy code still
   references it — `showReconciliation` still falls back to it.

Two rules that keep the conversions reversible:

- `mountScreen` replaces a previous React root in the same element instead of
  stacking a second one, so the legacy app may call it repeatedly.
- `autoMountScreens` skips elements that already carry
  `data-ca-react-mounted`, and warns rather than throwing on an unknown screen
  name, so a typo cannot stop the page booting.

### Verified in the shell's own conditions

- `mountScreen("pane-recon")` resolves the element by id, injects the stylesheet
  once, and renders. The pane is `hidden` until the legacy app shows it — React
  renders fine into a `display:none` element and paints when it is shown.
- Every selector in both stylesheets starts with `.cu-root`, and every class is
  prefixed `cu-`. The legacy stylesheets have no `.cu-` class, so neither layer
  can match the other's markup, in either direction.

## 9. Packaging: where the bundle lives and what must change

The bundle is **vendored inside the page's own folder**:

```
apps/ui/vendor/ui-react.js        <- committed; this is what the app loads
apps/ui-react/dist/ui-react.js    <- gitignored build output; never packaged
```

`npm run build` writes `dist/ui-react.js` and then runs
`scripts/sync-vendor.mjs`, which copies it to `apps/ui/vendor/ui-react.js`.
`npm run check` runs `scripts/check-vendor.mjs`, which byte-compares the two and
fails when they differ. That pair is what stops a stale copy shipping: the build
cannot forget the copy, and the check catches a rebuild that was never copied.

Because the file is inside `apps/ui/`, `CAUnpacker.spec` needs **no new data
entry** — it already copies `apps/ui/**` to `ui/`, and the vendored bundle rides
along. Only the one generated file is committed there; `dist/demo.html`,
`dist/recon.html` and `dist/shots*/` stay development artefacts and are not
installed.

### 9a. `CAUnpacker.spec` — fail loudly if the vendored bundle is missing

Add after `ROOT` is defined:

```python
if not (ROOT / "apps" / "ui" / "vendor" / "ui-react.js").is_file():
    raise SystemExit(
        "React bundle missing. Run: npm --prefix apps/ui-react ci && "
        "npm --prefix apps/ui-react run build"
    )
```

### 9b. `build_installer.bat` — build the bundle before PyInstaller

Insert after the `APP_VERSION` block and before `pip install` / PyInstaller:

```bat
where npm >nul 2>&1 || (
  echo Node.js and npm are required to build the React UI.
  goto fail
)
echo Building the React UI bundle ...
call npm --prefix "%~dp0apps\ui-react" ci --no-audit --no-fund
if errorlevel 1 goto fail
call npm --prefix "%~dp0apps\ui-react" run build
if errorlevel 1 goto fail
if not exist "%~dp0apps\ui\vendor\ui-react.js" (
  echo The React bundle was not produced.
  goto fail
)
```

`npm ci` (not `install`) so the build uses the committed `package-lock.json`
and two machines produce the same bundle. Note that this makes Node 20+ a build
dependency of the installer, not a runtime dependency of the app: nothing is
fetched at runtime, and the shipped bundle is a static file.

### 9c. `.github/workflows/build-installer.yml` — give the build job Node

The `build` job runs PyInstaller directly, so the spec's hard stop would fail CI
without this. Add before `Build CAUnpacker.exe`:

```yaml
      - uses: actions/setup-node@<pinned-sha> # v4
        with:
          node-version: "20"
          cache: npm
          cache-dependency-path: apps/ui-react/package-lock.json

      - name: Build the React UI bundle
        working-directory: apps/ui-react
        run: |
          npm ci --no-audit --no-fund
          npm run build
```

Optionally add to the `test` job, so a bundle regression is caught before the
build job:

```yaml
      - name: Check the React bundle and contrast
        working-directory: apps/ui-react
        run: |
          npm ci --no-audit --no-fund
          npm run build
          npm run check
```

`npm run verify:file` needs Chrome; `windows-latest` has it, but it is a slower
test and is better kept local until the conversion reaches more screens.

### 9d. What does *not* change

- `apps/desktop/app.py` keeps loading `ui/index.html` — the bundle is a script
  the page loads, not a new document. The only addition is the opt-in
  `ui_react_recon` field in `get_state()` described in §13.
- `installer/ca-unpacker.iss` is unchanged: it installs `dist\CAUnpacker\*`.
- Inno Setup, the updater and the version file are untouched.
- No new runtime dependency: React and React DOM are compiled into the bundle;
  the Python side is not involved.

## 10. Risks in the screen-by-screen plan

1. **Two UI stacks in one document is the main risk, not React.** Bridges,
   stylesheets, keyboard shortcuts and the `hidden` class all live in one page
   for as long as the migration lasts. `apps/ui/app.js` is 6,500 lines and owns
   global state. The two writes it makes into `#pane-recon`
   (`showReconciliation` loading the legacy module, and `refreshCurrentView`
   calling its refresh) are now gated on the React screen being active (§13);
   any *new* writer added later must do the same.
2. **Event handlers attached by the legacy script to elements React replaces.**
   `recon-centre.js` binds to ids inside the pane. The moment React owns those
   nodes, those bindings die silently. Conversion order should be
   leaf-to-root, or the pane should be React-only from the first commit.
3. **The bridge contract is wider than the four methods typed today.** Payload
   shapes are untyped `Record<string, unknown>` until the screen that consumes
   them exists. Expect a round of "the field is called `total_value`, not
   `value`" once Reconciliation is built. That is normal, but it means the first
   screen is a bigger job than the primitives suggest.
4. **Python methods mostly swallow exceptions** and return `{ok:false, error}`.
   That is convenient but it means a genuine bug arrives as a friendly string
   with no stack. If a converted screen has to be debuggable, the Python side
   needs to keep logging, or some methods need to let exceptions through so the
   adapter's `python-error` path carries the class name.
5. **Token drift between the two layers.** This layer inherits the shell's
   colours, which is why it cannot look foreign — but it also means the shell's
   own token values decide contrast. Measured today: the shell's light `ok` pill
   is **4.44:1**, marginally under AA (the layer's own default is 4.80:1). That
   is a one-line change in `skin/studio.css`, which another agent owns right
   now, so it was reported rather than fixed.
6. **Bundle weight.** 276 kB (81 kB gzip) with production React, this screen and
   its mock. Parsed at every cold start if loaded eagerly, so the screen is
   fetched only on the first Recon open (§13) and `boot_bench.py` is unaffected
   for a legacy user. The mock data and handlers still ship inside the bundle
   because a second file is not allowed; a dev-only entry point would be the
   clean way to drop them once the screen is live.
7. **No test runner yet.** The four scripts are real checks, but there is no
   unit-test harness for components. Adding one (Vitest) is the natural next
   step and is deliberately out of scope here.
8. **`file://` behaviour is a Chromium property, not a standard.** It was
   verified against the installed Chrome; WebView2 follows the same engine, but
   if pywebview's window flags ever change (`--allow-file-access-from-files`,
   `--disable-web-security`), the guarantee should be re-measured, not assumed.

## 11. Not done, on purpose

- No router. Each screen is an island. Routing inside the pane is a later
  decision and would fight the legacy tab state.
- No state library. `useState` plus the bridge is enough for one screen.
- No component library. The primitives exist so that a prebuilt component can
  later be adopted *against these tokens* rather than introducing a second
  visual language.
- No route parameter handling. The React screen reads the newest run by itself;
  `showReconciliation({ runId })` still opens that run on the legacy screen. The
  seam for opening a specific run from the React table is the cancelable
  `ca:recon-run` event described in §12 — nothing claims it yet.

## 12. The Reconciliation Control Centre

The first real screen, at `src/screens/recon/ReconControlCentre.tsx`. It mounts
like any registry entry: an element carrying `data-ca-react-screen="recon"`, or
`CAUiReact.mountScreen({ target: "pane-recon", screen: "recon" })`. The built
`dist/recon.html` is the same screen without the desktop app. That page sets
`window.__CA_REACT_DEMO__ = true` before the bundle runs, and that flag is the
**only** thing that enables the mock: the real pane never sets it, so a slow
shell leaves the screen saying "needs the desktop app" rather than showing
invented figures.

```powershell
npm run build
start dist\recon.html                     # mock data, labelled as mock
start dist\recon.html?theme=dark
start dist\recon.html?state=error         # Python-shaped rejection
start dist\recon.html?state=envelope      # {ok:false}
start dist\recon.html?state=empty
start dist\recon.html?state=slow          # 1.4s read, shows the skeleton
start dist\recon.html?bridge=none         # no shell, no mock
```

### The defect it exists to fix

The legacy header says "Practice / Reconciliation" while the figures underneath
belong to whichever client ran last. This screen makes the scope a **first-class
row of four named values** — Client, Period, Reconciliation type, Financial year
— and the defaults narrow themselves to the newest run's client and period, so
the first thing on screen is a named set of books. Widening to "All clients" is
possible, and then the strip turns amber and says, in words, that the figures
combine every client. That state cannot be mistaken for a scoped view. The
verification script asserts both states.

### Structure

- **Scope strip** (`cu-scope`) — a `<dl>` of the four scope values plus an
  applied-filter count and, when it applies, the all-clients warning.
- **Filter bar** — seven native `<select>`s through `FilterSelect`, plus Clear.
  The applied state is shown three ways: an accent mark on the label, an accent
  edge on the control, and a removable chip per applied filter. Nothing here is
  a custom listbox or popover; `FilterSelect.tsx` is the only file to rewrite
  when Base UI's Select replaces the native control.
- **KPI cards** — eight `StatCard`s in a fixed four-column grid (two below
  1000px). Fixed columns matter: matched sits directly above unmatched, and
  every card in a column has the same width and figure baseline, so the figures
  can be compared vertically. All eight carry a real figure once data lands; the
  first paint shows the same eight boxes with a skeleton bar in the figure slot,
  so the layout never jumps.
- **Runs table** — `DataTable`, with the columns defined in `columns.tsx`. Each
  column has a `value` (the datum a grid sorts on) and a `render` (the cell), so
  a TanStack Table wrapper can consume the same definition without touching the
  screen. `toDataTableColumns()` and the local `RunsTable` are the only two
  places the grid primitive is named. Widths sum to exactly 100% including the
  action column; the floor is 1360px, so a narrow pane scrolls instead of
  squeezing a header. Open / Audit / Export never wrap.
- **States** — skeleton on first paint (real labels, skeleton figures), empty
  with a Clear action, error for both failure paths (`BridgeCallError` and the
  `{ok:false}` envelope), and `unavailable` when there is no bridge at all. In
  mock mode the screen carries a banner, a header pill and a footer note saying
  the data is synthetic; that triple labelling is deliberate.

### Bridge calls

| Call | When | Why |
| --- | --- | --- |
| `get_recon_control_centre(filters)` | on mount, every filter/page change | KPI metrics and the filter options (clients, periods, years, types, sources, statuses) |
| `list_recon_runs(filters, page, page_size)` | same time, in parallel | the runs table, paged and newest first |
| `export_recon_run(runId)` | Export on a row | writes the workbook and reports the file name |

The two reads share one filter dictionary (`ReconRunFilters`), so the KPIs and
the table can never disagree about the scope. Payload types live in `bridge.ts`
beside the method names, read from `recon_service.py`; `totals` is treated as
free-form JSON, so a figure an older run never wrote renders as "—", never 0.

Open and Audit do not own a workbench yet. They emit a cancelable
`ca:recon-run` `CustomEvent` (`detail: { action, runId, runUuid }`) on `window`;
a listener claims the request with `preventDefault()`. If nothing claims it, the
screen says so in a live region instead of silently doing nothing. That is the
seam the legacy shell or a future workbench pane plugs into.

### What is still needed before this becomes the default

1. **A product decision, then a default flip.** Wiring, packaging, the fallback
   switch and lazy mounting are done (§13). Making React the default is now a
   one-line change in `react-recon.js` (`return "legacy"` → `return "react"` in
   `resolveChoice`), but it should wait until a CA has used the screen on real
   books.
2. **The legacy pane removal, in its own commit.** `#pane-recon`'s header, tabs
   and `#recon-centre` container, the `recon-centre.js` wiring in `boot.js`'s
   deferred manifest, `app.js`'s `showReconciliation` fallback, `recon-centre.css`
   and the `reconcile`-related ids in `app.js` all go together. Do it after the
   default flip has been in a release, so a rollback is still possible.
3. **The workbench seam.** Open/Audit still only announce `ca:recon-run`; nothing
   claims it. Until a workbench pane exists, those two buttons cannot navigate.
4. **Installer/CI** still need the Node build step and the vendored-bundle stop
   from §9a–§9c. The vendored file is committed, so a release built without
   Node ships the last committed bundle — correct but possibly old; the hard stop
   turns that into a build error.

## 13. How the screen is wired into the desktop app

### The loader and the switch

`apps/ui/react-recon.js` is a small classic script, loaded with `defer` in
`index.html`. It decides which screen to show and is the only file that ever
mentions `vendor/ui-react.js`:

| Flag | Where | Effect |
| --- | --- | --- |
| (none) | — | **legacy** — the bundle is never fetched |
| `CA_UNPACKER_REACT_RECON=1` | environment, read in `app.py`; surfaced as `ui_react_recon` in `get_state()` | React |
| `?recon=react` | page URL | React (plain browser only — see below) |
| `?recon=legacy` | page URL | legacy, even if the shell or storage says otherwise |
| `ca.react.recon` = `on`/`off` | `localStorage` | remembered per machine |

The desktop flag is **not** put in the window URL. pywebview percent-encodes a
query string in a local file path — `index.html?recon=react` arrives as
`index.html%3Frecon=react` and WebView2 shows "File not found", which was caught
by launching the real window. `get_state()` is the channel instead: it is
already called by the page on boot, it is cheap to read again, and it is the
same place other launch state lives. `?recon=…` still works when the built page
is opened directly in a browser.

The query string wins over storage, and both win over `get_state`, so support
can force either screen without editing the library. An unrecognised value is
ignored, never guessed at.

To try the new screen:

```powershell
$env:CA_UNPACKER_REACT_RECON = "1"
python -m apps.desktop
```

Remove the variable and relaunch to return to the legacy screen. The decision is
cached for the session, so flipping the flag needs a restart.

### Lazy loading, precisely

`app.js`'s `showReconciliation()` asks `window.CAReactRecon.open()` before it
loads the deferred legacy module. `open()` settles `false` for a legacy user —
no script tag, no parse cost, nothing on `boot_bench.py`'s path; the only thing
it reads is one `get_state()` field, cached for the session. When React is on,
the first open injects `<script src="vendor/ui-react.js">`, waits for
`window.CAUiReact`, and then:

1. builds a `.ca-react-holder` **detached** from the pane;
2. calls `CAUiReact.mountScreen({ target: holder, screen: "recon" })`;
3. only after that returns, calls `pane.replaceChildren(holder)` and sets
   `data-ca-react-pane="recon"`.

A bundle that 404s, a mount that throws, or an old build with no `mountScreen`
therefore resolves `false` and leaves the legacy header, tabs and body exactly
where they were; `showReconciliation` falls through to them. The failure is
logged once. A failed load is not cached, so the next open retries.

`react-recon.css` is the same opt-in: every rule is qualified by
`[data-ca-react-pane="recon"]`, so the legacy pane never matches. It removes the
ruled-paper `.sheet` chrome and supplies the shell aliases the React tokens
expect (`--surface-card`, `--surface-head`, `--surface-hover` and the three
washes) — without those, the token file's documented fallbacks are a *light*
palette and the screen would paint cream inside the dark studio skin.

### Two writes that were stopped

`refreshCurrentView()` used to call `CAReconCentre.refresh()` whenever Ctrl+R
fired on the pane; with React mounted that legacy node is detached. It now
returns early when the React screen owns the pane. `showReconciliation()`
returns before loading `recon-centre.js` on a successful React mount, which is
the other writer into the pane. Nothing else in `app.js` writes to `#pane-recon`.

### Seen in the real window

Both captures are the desktop window at its real size (1660×1045 client area),
dark studio skin, signed in, real library:

- `apps/ui-react/dist/shots-integration/01-recon-react-dark.png` —
  `CA_UNPACKER_REACT_RECON=1`, Reconciliation opened, React control centre
  mounted, "Desktop service connected", real runs and KPIs.
- `apps/ui-react/dist/shots-integration/02-recon-legacy-dark.png` — the same
  launch path with the variable removed: the legacy pane, its tabs and its
  buttons, unchanged.

They live under `dist/` because they are evidence, not product assets.
