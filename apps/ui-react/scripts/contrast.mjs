#!/usr/bin/env node
/**
 * WCAG AA contrast check for the token pairs that actually carry text.
 *
 * The shell is a numbers-first product at 11–13px, so every pair is checked
 * against the normal-text threshold (4.5:1). Large-text relief is never used:
 * nothing in the layer is large enough to qualify except the screen title, and
 * checking it at 4.5 as well costs nothing.
 *
 * Run: node scripts/contrast.mjs
 */

const THRESHOLD = 4.5;

const parse = (value) => {
  const hex = value.trim().replace("#", "");
  if (hex.length === 6) {
    return {
      r: parseInt(hex.slice(0, 2), 16),
      g: parseInt(hex.slice(2, 4), 16),
      b: parseInt(hex.slice(4, 6), 16),
      a: 1,
    };
  }
  throw new Error(`unsupported colour: ${value}`);
};

const rgba = (r, g, b, a) => ({ r, g, b, a });

/** Flattens a translucent colour onto an opaque base. */
const over = (front, back) => ({
  r: front.r * front.a + back.r * (1 - front.a),
  g: front.g * front.a + back.g * (1 - front.a),
  b: front.b * front.a + back.b * (1 - front.a),
  a: 1,
});

const channel = (value) => {
  const v = value / 255;
  return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
};

const luminance = (colour) =>
  0.2126 * channel(colour.r) + 0.7152 * channel(colour.g) + 0.0722 * channel(colour.b);

const ratio = (a, b) => {
  const la = luminance(a);
  const lb = luminance(b);
  const [light, dark] = la > lb ? [la, lb] : [lb, la];
  return (light + 0.05) / (dark + 0.05);
};

const themes = {
  light: {
    ground: parse("#fffdf8"),
    surface: parse("#ffffff"),
    surface2: parse("#f3efe5"),
    ink: parse("#1c2a3a"),
    ink2: parse("#5b6b7c"),
    ink3: parse("#5f6c78"),
    accent: parse("#2a5bd7"),
    accentInk: parse("#ffffff"),
    ok: parse("#177a33"),
    okWash: parse("#e7f4ec"),
    warn: parse("#8a5a12"),
    warnWash: parse("#fff0dd"),
    bad: parse("#b3261e"),
    badWash: parse("#fbe9e9"),
    paper: parse("#e9ebed"),
    paperInk: parse("#22262b"),
  },
  dark: {
    ground: parse("#0b0d0f"),
    surface: parse("#111417"),
    surface2: parse("#171b1f"),
    ink: parse("#eceef1"),
    ink2: parse("#98a2ad"),
    ink3: parse("#7c8794"),
    accent: parse("#4c7dff"),
    accentInk: parse("#0b0d0f"),
    ok: parse("#3fb950"),
    okWash: rgba(63, 185, 80, 0.14),
    warn: parse("#e0a33e"),
    warnWash: rgba(224, 163, 62, 0.14),
    bad: parse("#f85149"),
    badWash: rgba(248, 81, 73, 0.14),
    paper: parse("#e9ebed"),
    paperInk: parse("#22262b"),
  },
};

/** [label, foreground, background] — background may be transparent-over-base. */
const buildPairs = (theme) => [
  ["body ink on screen ground", theme.ink, theme.ground],
  ["body ink on card surface", theme.ink, theme.surface],
  ["secondary ink on card", theme.ink2, theme.surface],
  ["secondary ink on ground", theme.ink2, theme.ground],
  ["table header label on header fill", theme.ink2, theme.surface2],
  ["tertiary ink (kicker) on card", theme.ink3, theme.surface],
  ["tertiary ink on header fill", theme.ink3, theme.surface2],
  ["primary button label on accent", theme.accentInk, theme.accent],
  ["ok pill label on ok wash", theme.ok, over(theme.okWash, theme.surface)],
  ["warn pill label on warn wash", theme.warn, over(theme.warnWash, theme.surface)],
  ["bad pill label on bad wash", theme.bad, over(theme.badWash, theme.surface)],
  ["mono figure on card", theme.ink, theme.surface],
  ["paper log ink on paper ground", theme.paperInk, theme.paper],
];

let failed = 0;
for (const [name, theme] of Object.entries(themes)) {
  console.log(`\n${name.toUpperCase()}`);
  for (const [label, fg, bg] of buildPairs(theme)) {
    const value = ratio(fg, bg);
    const pass = value >= THRESHOLD;
    if (!pass) failed += 1;
    console.log(
      `  ${pass ? "PASS" : "FAIL"}  ${value.toFixed(2)}:1  ${label}`,
    );
  }
}

if (failed > 0) {
  console.error(`\nFAIL  ${failed} pair(s) below ${THRESHOLD}:1`);
  process.exit(1);
}
console.log(`\nPASS  every text pair meets WCAG AA (>= ${THRESHOLD}:1) in both themes.`);

/* ---- reference: what the shell currently ships --------------------------
 * Inside the desktop shell these tokens are inherited from
 * apps/ui/skin/studio.css rather than taken from the values above, so the
 * pill colours in the running app are the shell's, not ours. Reported here
 * only, never failed: that file belongs to the app shell, not to this layer.
 * ---------------------------------------------------------------------- */

const hostPairs = [
  ["shell light: ok pill", parse("#1a7f4b"), over(parse("#e7f4ec"), parse("#ffffff"))],
  ["shell light: warn pill", parse("#8a5a12"), over(parse("#fff0dd"), parse("#ffffff"))],
  ["shell light: bad pill", parse("#b3261e"), over(parse("#fbe9e9"), parse("#ffffff"))],
  ["shell light: body ink on sheet", parse("#14181b"), parse("#ffffff")],
  ["shell dark: ok pill", parse("#3ecf8e"), over(rgba(62, 207, 142, 0.16), parse("#151718"))],
  ["shell dark: body ink on card", parse("#eceef0"), parse("#151718")],
];

console.log("\nREFERENCE (inherited from the shell, reported only)");
for (const [label, fg, bg] of hostPairs) {
  const value = ratio(fg, bg);
  console.log(
    `  ${value >= THRESHOLD ? " ok " : "low "}  ${value.toFixed(2)}:1  ${label}`,
  );
}
