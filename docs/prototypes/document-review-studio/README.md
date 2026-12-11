# Document review workspace · design pilot
Open `index.html` from this directory in a browser. All four example records and source facsimiles are fictional. The office supplies row includes a synthetic original PDF on page 1; other rows explicitly use a facsimile. The visible preview is a raster generated directly from the original PDF, not an HTML facsimile or a browser PDF plug-in. The Open original PDF link points to the same page. There is no engine, network request, client data, approval, export, production integration, or deployment.

- Desktop: left workspace context, a compact right-aligned amount table, source preview beside the queue at wide sizes; at narrow widths the preview follows the queue.
- Select a row by clicking its document name or using Tab and Enter. The preview shows the corresponding source amount and page; a mismatch shows both amounts. An unreadable document never displays a guessed number.
- Toggle **Needs attention only** to narrow the queue to the two exceptions.
- Native buttons, explicit focus, status text independent of color, and support for reduced motion and forced colors are included in this pilot.

Run `node --test review.test.cjs` for interaction logic and basic accessibility checks. An optional browser test (`node --test preview.test.cjs`) requires Playwright and local Chromium; set `CHROMIUM_PATH` if using a system installation. `PILOT_SCREENSHOT=/path/to/preview.png` saves a screenshot with the browser test.

Review before approving: readability in the Windows shell at common display scales, long names and large values, keyboard and screen-reader behavior with realistic tables, and whether the fixed desktop split leaves enough room to compare real PDFs. Do not treat this isolated mockup as production sign-off.

Regenerate the preview from the checked-in PDF (page 1) with Poppler:

```sh
pdftoppm -f 1 -l 1 -r 130 -png -singlefile fixtures/office-supplies-invoice.pdf fixtures/office-supplies-invoice-page-1
```

The source page should read INV-DEMO-1045 and INR 4,790.00.

### Dec 11 prototype refinement

The review queue shows how many documents the attention filter leaves visible. The source pane distinguishes the original fixture PDF page from illustrative sample pages. The workspace retains the charcoal rail, aligned values and status labels, with fewer headings competing for attention. No production workflow or backend changed.

Verified in Linux Chromium: pointer and keyboard selection, true versus sample PDF labels, attention counts, readable source preview, reduced motion, forced colors, and no horizontal overflow from 320 to 1440 CSS pixels. The packaged Windows app and founder review were not tested.
