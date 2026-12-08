/**
 * Fails when the committed bundle and the fresh build disagree.
 *
 * `dist/ui-react.js` is gitignored, so the file the app actually loads is
 * `apps/ui/vendor/ui-react.js`. Without this check a source edit, a rebuild and
 * a forgotten copy would leave the shipped app running old code with no
 * visible symptom. Compares bytes, not timestamps, so a rebuild that produces
 * identical output still passes.
 */
import { existsSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const project = join(here, "..");
const built = join(project, "dist", "ui-react.js");
const vendored = join(project, "..", "ui", "vendor", "ui-react.js");

if (!existsSync(built)) {
  console.error(`check-vendor: no build at ${built}. Run: npm run build`);
  process.exit(1);
}
if (!existsSync(vendored)) {
  console.error(`check-vendor: no vendored bundle at ${vendored}. Run: npm run build`);
  process.exit(1);
}

const a = readFileSync(built);
const b = readFileSync(vendored);
if (a.length !== b.length || !a.equals(b)) {
  console.error(
    "check-vendor: apps/ui/vendor/ui-react.js is stale or different from the build.\n" +
      "               Run: npm run build  (which copies the bundle into the app).",
  );
  process.exit(1);
}

console.log(`check-vendor: in sync (${b.length} bytes)`);
