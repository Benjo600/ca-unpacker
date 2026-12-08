# React layer for the CA Unpacker desktop UI

The foundation for converting the desktop interface to React **one screen at a
time**, starting with Reconciliation. Nothing here is wired into the shipped
app yet: this folder builds a self-contained bundle and proves that the bundle
survives the three constraints the desktop shell imposes.

Everything in this folder is new. No existing file in `apps/ui/`,
`apps/engine/`, `apps/desktop/` or `apps/web/` was modified.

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
```

| Command | What it proves |
| --- | --- |
| `npm run dev` | iteration only. Serves the demo over `http://localhost`; **not** evidence. |
| `npm run build` | type-checks, then emits `dist/ui-react.js` (+ `dist/demo.html` copied from `public/`). |
| `npm run check` | the entry is one IIFE with no module syntax and no remote URL; every text token pair meets 4.5:1. |
| `npm run verify:file` | the built file renders from `file://` with zero module scripts, zero remote requests, a sticky header, unclipped headers, unwrapped actions, and all three bridge behaviours. |

**Output:** `apps/ui-react/dist/ui-react.js` — 229 kB (71 kB gzip), plus
`dist/demo.html` for humans. There is no CSS file and no second chunk.

**To look at it:** open `apps/ui-react/dist/demo.html` directly in Chrome, or
run `npm run verify:file` and look at `dist/shots/`. `?theme=dark` and
`?theme=light` force a theme.

## 3. What is in the box

```
src/
  index.ts              entry: exports the API, auto-mounts on load
  bridge.ts             typed promise adapter for window.pywebview.api
  mount.tsx             injects the scoped stylesheet, mounts one screen by id
  screens/index.tsx     the screen registry (one entry today: "demo")
  components/
    StatCard.tsx        stat card + StatRow
    DataTable.tsx       data table (sticky header, fixed actions column)
    StateBlock.tsx      empty / loading / error / unavailable
    icons.tsx           authored 24px inline SVG, 1.5px stroke
  styles/
    tokens.css          the design system, as CSS custom properties
    primitives.css      component styles, every selector under .cu-root
  demo/
    Demo.tsx            the human-judgeable demo screen
    mock-data.ts        synthetic rows (labelled on screen)
  format.ts             en-IN money / count / date formatting
scripts/
  inspect-bundle.mjs    fails the build on module syntax or a remote URL
  contrast.mjs          WCAG AA check for both themes
  verify-file-url.mjs   driven Chrome smoke test over file://
public/demo.html        copied to dist/demo.html by the build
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
a thrown handler into a `BridgeCallError`, so demo and real paths are identical.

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

1. **Write the screen** in `src/screens/Recon.tsx`. Read through `connectBridge`
   and the four known methods (`get_recon_control_centre`,
   `get_recon_exceptions`, `list_recon_runs`, `export_recon_run`), and render the
   three primitives. Payload types go in `bridge.ts` next to the method name —
   they belong with the call that produces them, not in the component.
2. **Register it** in `screens/index.tsx`: add `recon: Recon` to `SCREENS` and
   `"recon"` to `ScreenName`.
3. **Mark the pane** in `index.html`: put
   `data-ca-react-screen="recon"` on the element that should be React-owned, and
   add `<script src="ui-react.js" defer></script>` before `app.js`. Keep the
   legacy markup and legacy script in place: `mountScreen` renders into the
   element, and anything the legacy code still does there keeps working until it
   is removed in a later commit.
4. **Bridge calls are not a rewrite.** `recon-centre.js` already talks only to
   `window.pywebview.api`; the React screen calls the same methods with the same
   arguments. The Python side does not change.
5. **Delete the legacy pane** in a separate commit once Ben has signed off, and
   drop its CSS. Do not delete `recon-centre.js` while any legacy code still
   references it.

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

## 9. Packaging: what must change (written out, **not applied**)

Today `CAUnpacker.spec` copies `apps/ui/**` into the bundle's `ui/` folder and
`build_installer.bat` runs PyInstaller and then Inno Setup. The React output is
not in `apps/ui/`, so three files must change. **None of these edits were made.**

### 9a. `CAUnpacker.spec` — add the built bundle, and fail if it is missing

```python
def _react_bundle():
    """The built React entry, mapped to ui/ beside the legacy scripts."""
    dist = ROOT / "apps" / "ui-react" / "dist"
    if not dist.is_dir():
        return []
    return [
        (str(path), "ui")
        for path in sorted(dist.rglob("*"))
        if path.is_file() and path.name == "ui-react.js"
    ]

datas = _ui_assets() + _react_bundle() + [
    (str(ROOT / "apps" / "config.json"), "."),
]
```

and, after `ROOT` is defined, a hard stop so a stale or missing bundle can never
be shipped:

```python
if not (ROOT / "apps" / "ui-react" / "dist" / "ui-react.js").is_file():
    raise SystemExit(
        "React bundle missing. Run: npm --prefix apps/ui-react ci && "
        "npm --prefix apps/ui-react run build"
    )
```

Only `ui-react.js` is copied. `dist/demo.html` and `dist/shots/` are development
artefacts and must not ship.

### 9b. `build_installer.bat` — build the bundle before PyInstaller

Insert after the `APP_VERSION` block and before `pip install` / PyInstaller
(around the `echo App version …` line):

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
if not exist "%~dp0apps\ui-react\dist\ui-react.js" (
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
test and is better kept local until the conversion reaches a screen.

### 9d. What does *not* change

- `apps/desktop/app.py` keeps loading `ui/index.html` — the bundle is a script
  the page loads, not a new document.
- `installer/ca-unpacker.iss` is unchanged: it installs `dist\CAUnpacker\*`.
- Inno Setup, the updater and the version file are untouched.
- No new runtime dependency: React and React DOM are compiled into the bundle;
  the Python side is not involved.

## 10. Risks in the screen-by-screen plan

1. **Two UI stacks in one document is the main risk, not React.** Bridges,
   stylesheets, keyboard shortcuts and the `hidden` class all live in one page
   for as long as the migration lasts. `apps/ui/app.js` is 6,500 lines and owns
   global state; nothing stops it re-rendering or replacing the DOM inside a
   React-owned pane. The first conversion must find every write `app.js` makes
   to `#pane-recon` and route it to React, or the pane will fight itself.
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
6. **Bundle weight.** 229 kB (71 kB gzip) with production React. Acceptable for
   a local file, but it is 229 kB parsed at every cold start, and the current
   shell's whole `app.js` is 258 kB. Watch `boot_bench.py` after the first
   screen converts: eager-mounting every React screen would regress cold start,
   so mount lazily per pane.
7. **No test runner yet.** The three scripts are real checks, but there is no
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
- No change to `apps/ui/index.html`. The one-line wiring is described in §8 and
  belongs to whoever converts the first screen.
