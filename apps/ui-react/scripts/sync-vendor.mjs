/**
 * Copies the built bundle into the desktop page's own folder.
 *
 * The desktop shell serves `apps/ui/index.html` over `file://`, and the
 * installer copies `apps/ui/**` into the packaged `ui/` folder. The React build
 * therefore has to end up *inside* `apps/ui/`, not in `apps/ui-react/dist/`,
 * which is a gitignored development directory and is never packaged.
 *
 * `npm run build` runs this as its last step, so the committed copy cannot be
 * forgotten after a source change. `check-vendor.mjs` then fails when the two
 * files differ, which is what stops a stale copy shipping.
 */
import { copyFileSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const project = join(here, "..");
const source = join(project, "dist", "ui-react.js");
const destination = join(project, "..", "ui", "vendor", "ui-react.js");

if (!existsSync(source)) {
  console.error(`sync-vendor: ${source} is missing. Run the build first.`);
  process.exit(1);
}

mkdirSync(dirname(destination), { recursive: true });
copyFileSync(source, destination);

const bytes = readFileSync(destination).length;
console.log(`sync-vendor: apps/ui/vendor/ui-react.js (${bytes} bytes)`);
