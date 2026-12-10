const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const { test } = require("node:test");
const ui = file => readFileSync(join(__dirname, "..", file));

test("startup, login, and desktop marks agree with the app icon source", () => {
  const html = ui("index.html").toString();
  const stripTheme = svg => [...svg.matchAll(/<rect ([^>]+)\/>/g)].map(
    ([, attrs]) => attrs.replace(/ fill="[^"]+"/, "").trim()
  );
  const marks = [...html.matchAll(/<svg class="(?:boot-shell-mark|brand-mark)"[^>]+>[\s\S]*?<\/svg>/g)];
  assert.equal(marks.length, 5);
  const source = ui("app-mark.svg").toString();
  assert.ok(source.includes('viewBox="0 0 32 32"'));
  for (const [mark] of marks) assert.deepEqual(stripTheme(mark), stripTheme(source));
  assert.match(html, /<link rel="icon" href="app-icon\.png"/);
});

test("app icon variants have valid PNG dimensions and multi-size ICO directory", () => {
  const png = ui("app-icon.png"), ico = ui("app-icon.ico");
  assert.deepEqual([...png.subarray(0, 8)], [137,80,78,71,13,10,26,10]);
  assert.equal(png.readUInt32BE(16), 256);
  assert.equal(png.readUInt32BE(20), 256);
  assert.equal(png[25], 6, "PNG supports transparency");
  assert.equal(ico.readUInt32LE(0), 65536);
  const count = ico.readUInt16LE(4);
  const sizes = [];
  for (let i = 0; i < count; i++) {
    const entry = 6 + 16 * i;
    const width = ico[entry] || 256;
    assert.equal(ico[entry + 1] || 256, width);
    const length = ico.readUInt32LE(entry + 8), start = ico.readUInt32LE(entry + 12);
    assert.ok(start >= 6 + 16 * count && length > 0 && start + length <= ico.length);
    sizes.push(width);
  }
  assert.deepEqual(sizes, [16,24,32,40,48,64,128,256]);
});
