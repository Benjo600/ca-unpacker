# Document review studio — prototype review

Reviewed 2026-12-15 against the isolated files in this folder (latest prototype commit `145c159`). This is a code and non-browser test review by an agent, **not Ben's personal visual sign-off**. This review changed only this `REVIEW.md`; the prototype implementation, production workflow and backend were left unchanged. The prototype is unwired from the app, has no network references, and its four commits touch only this folder.

## What the screen does

A static, offline desktop mockup: charcoal workspace rail, a "Document review" heading, a four-row extracted-records table, and a source pane. Selecting a row (click, or Tab to its document button and press Enter) shows its status finding and a source view. "Needs attention only" filters the queue to the mismatch and unreadable rows. The Office supplies invoice row displays a raster page rendered from a fictional source PDF plus an "Open original PDF" link; the other three rows show explicitly labelled HTML facsimiles ("ILLUSTRATIVE FACSIMILE · NO SOURCE PDF AVAILABLE", "Sample page N").

## Requirement checklist

| Requirement | Result | Evidence |
| --- | --- | --- |
| Dense aligned tables | Pass for the demo dataset; scale unverified | Three compact columns; amount column right-aligned with `tabular-nums` and `nowrap`; 8px/10px cell padding; 11px muted headers. Only four short records. |
| Original PDF beside selected row | Pass at wide desktop for one fixture; partial overall | CSS grid puts the source pane to the right of the ledger above 900px and below it at 900px and narrower. Only the selected row's source is shown. Only Office supplies has a real PDF fixture (single page 1, shown as a PNG raster + PDF link); the mismatch row — the key comparison case — uses a facsimile, not a PDF page. |
| Unreadable / mismatch prominence | Pass | Both rows carry text status pills plus bordered finding callouts: mismatch names both amounts ("₹45,000.00 vs. source ₹42,500.00"); unreadable shows `—`, "Total not legible", and "no amount assumed". Summary states "2 need attention"; filter narrows to 2 of 4. Status is never colour-only. |
| Subtle motion | Pass | Only motion is a 120ms `border-color` transition on the source pane; `prefers-reduced-motion: reduce` disables transitions and animations. |
| Keyboard navigation | Pass for basic flow | Native buttons and checkbox; Tab/Enter selects, Space toggles filter; `aria-pressed` marks the selected row; `role="status"` announces selections/filter state; 2px focus-visible ring. No arrow-key row navigation, and no screen-reader pass was run. |
| Contrast | Pass on declared CSS colours | Computed WCAG ratios: body text 13.27–14.89:1; muted text 6.12–6.87:1; state pills/callouts 6.52–7.40:1; focus ring 5.55–6.23:1; PDF link 9.01:1; rail text 7.88–13.51:1. Decorative tag border is 1.64:1 but its text label carries the meaning. Ratios are calculated from hex values, not sampled from rendered pixels. |

## Test evidence

- `node --test review.test.cjs`: **5/5 pass**. Covers mismatch amounts and sample-page label, unreadable handling with no assumed amount and accessible amount label, attention filter counts and selection handoff, offline/accessibility CSS presence, and the real-PDF row (PNG signature, `%PDF-` header, page link, image alt text).
- `node --test preview.test.cjs`: **could not run here** — `Cannot find module 'playwright'`. No browser test was re-executed in this review. The README already reports a prior Linux Chromium pass (pointer/keyboard selection, desktop beside / narrow stacked layout, attention counts, reduced motion, forced colors, no horizontal overflow from 320 to 1440 CSS px), but no screenshot or log is committed and the Windows build was not tested.
- Manually inspected `fixtures/office-supplies-invoice-page-1.png`: shows "FICTIONAL SOURCE - NOT A REAL INVOICE", Office supplies invoice, `INV-DEMO-1045`, `INR 4,790.00`, page 1 of 1 — matching the README and tests.

## Risks and gaps

- **One real PDF fixture only, one page.** The mismatch and unreadable cases use hand-built facsimiles, so real scanned-invoice geometry, multi-page selection and a real mismatch comparison against a PDF page are not demonstrated.
- **Windows/shell and browser behaviour unverified in this review.** Layout, focus styling, reduced motion, forced colours and overflow rest on a prior Linux Chromium note; Windows WebView2, display scaling (100–200%), and real fonts were not tested.
- **Small fictional dataset.** Long document names, large/crore amounts, many rows, sticky headers and sorting are untested; the README flags the same.
- **Narrow scope of interaction.** No arrow-key roving focus, no PDF zoom/pan or page controls, and no real review/approve actions. The source pane gives the PDF roughly half the workspace width; small print on real invoices may need zoom.
- **Minor drift risk.** The summary "2 need attention" is hard-coded in HTML while rows come from the JS fixture array, so changing fixtures can desynchronise the summary.

## Recommendation

**Hold for Ben visual check.** The prototype covers the requested checklist convincingly at code and non-browser-test level, and no blocking implementation defect was found. However, only one page of one fictional PDF is actually shown as a source document, browser checks could not be reproduced here, and the packaged Windows readability that the README asks to review is untested. This agent review is not Ben's personal visual sign-off. If Ben approves the screen visually, expansion can proceed in a later task, prioritising real-PDF previews for mismatch/unreadable rows and scale/long-content checks first. Production workflow and backend stayed unchanged.
