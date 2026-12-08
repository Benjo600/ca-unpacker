import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

/**
 * The desktop shell loads `ui/index.html` as a `file://` URL inside WebView2,
 * and Chromium refuses to execute `<script type="module">` from that origin.
 * The build therefore has to be one classic script: IIFE, no import/export
 * statements, no dynamic import, no code-split chunk, no separate CSS asset
 * (styles are inlined through the `?inline` import in src/styles/index.css).
 *
 * `base: "./"` keeps every emitted URL relative, which is the only form that
 * survives a `file://` document. Nothing here fetches from a remote host.
 */
export default defineConfig({
  base: "./",
  plugins: [react()],
  // Library mode does not replace `process.env.NODE_ENV` on its own, so React
  // would be bundled as the development build (bigger, slower, and it logs
  // warnings the shell would surface to a CA). Pin it.
  define: {
    "process.env.NODE_ENV": JSON.stringify("production"),
  },
  build: {
    outDir: "dist",
    emptyOutDir: true,
    target: "chrome110",
    cssCodeSplit: false,
    modulePreload: false,
    sourcemap: false,
    reportCompressedSize: true,
    lib: {
      entry: "src/index.ts",
      name: "CAUiReact",
      formats: ["iife"],
      fileName: () => "ui-react.js",
    },
    rollupOptions: {
      output: {
        // One file. A second chunk over file:// would need a network-less
        // module loader we do not have.
        inlineDynamicImports: true,
      },
    },
  },
  server: {
    // Dev server is for iteration only; the shipping check is the file:// run.
    port: 5273,
    strictPort: false,
  },
});
