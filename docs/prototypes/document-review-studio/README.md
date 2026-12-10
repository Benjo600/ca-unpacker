# Document review workspace · design pilot
Open `index.html` from this directory in a browser. All four example records and source facsimiles are fictional. The office supplies row includes a synthetic original PDF on page 1; other rows explicitly use a facsimile. If the browser cannot embed the PDF, the Open source PDF link remains available. There is no engine, network request, client data, approval, export, production integration, or deployment.

- Desktop: left workspace context, a compact right-aligned amount table, source preview beside the queue at wide sizes; at narrow widths the preview follows the queue.
- Select a row by clicking its document name or using Tab and Enter. The preview shows the corresponding source amount and page; a mismatch shows both amounts. An unreadable document never displays a guessed number.
- Toggle **Needs attention only** to narrow the queue to the two exceptions.
- Native buttons, explicit focus, status text independent of color, and support for reduced motion and forced colors are included in this pilot.

Run `node --test review.test.cjs` for interaction logic and basic accessibility checks. An optional browser test (`node --test preview.test.cjs`) requires Playwright and local Chromium; set `CHROMIUM_PATH` if using a system installation. `PILOT_SCREENSHOT=/path/to/preview.png` saves a screenshot with the browser test.

Review before approving: readability in the Windows shell at common display scales, long names and large values, keyboard and screen-reader behavior with realistic tables, and whether the fixed desktop split leaves enough room to compare real PDFs. Do not treat this isolated mockup as production sign-off.
