# First CA firm profile: supervised bank statements to Excel

**Target hypothesis, not a verified customer.** Start with one small Indian CA or bookkeeping practice: a working owner/partner, roughly 2–10 staff, and one preparer who regularly turns client bank statements into Excel. The owner can approve a paid trial and a separate reviewer checks the output. Size is a screening guide, not a product limit.

## Best fit

- They use Windows and Excel, repeat this workflow each month, and spend meaningful time copying rows or cleaning converted sheets before reconciliation.
- Start with one client and one closed month of searchable, unencrypted bank PDFs on a layout proven on sample data. The firm reviews the output on its own Windows PC. Raw statements and exported workbooks stay with the firm.
- The preparer imports statements and checks flagged items. The reviewer compares Excel against the originals and records corrections before using the file downstream. Any accounting or filing decisions remain with the firm.

**Not a first-pilot fit:** no supported Windows setup or no named reviewer; predominantly unreadable scans or untested layouts; only a one-off conversion; or expecting automatic filing, automatic posting to accounting software, unattended processing, or perfect extraction. These are pilot exclusions, not claims about all supported inputs.

## What counts as a completed paid pilot

1. **Paid and scoped:** The owner approves a fixed fee and one-client/one-month scope, assigns a preparer and reviewer, and payment is confirmed. A free demo or a verbal yes does not count.
2. **Run on their setup:** Verify install, ordinary sign-in and an end-to-end run on their Windows machine. Record the manual baseline and the app-assisted time for the same work, including review and correction. Agree a minimum time-saving target in advance; do not count minutes shifted onto the reviewer as savings.
3. **Excel accepted by the reviewer:** Verify row count, dates, debit and credit directions and totals, and opening/closing balances when the source provides them. Explain any discrepancies, log all corrections, and leave no ambiguous rows in the approved workbook. If an input is unreadable, flag it and record what was excluded.
4. **Decision recorded:** The reviewer can use the workbook without rekeying the whole statement, the timing meets the agreed target, and the owner records whether to continue or stop. Capture only an anonymized scorecard outside the firm: counts, timings, exception types and decision.

**Evidence on hand:** The [synthetic HDFC gate test](../apps/engine/tests/test_stage3_gate.py) exercises a generated PDF and checks the resulting Excel workbook. It supports a narrow demo, not an accuracy, compatibility or time-saving claim for client data.

**Evidence still needed:** The firm's actual volume and manual time, its bank/layout mix, Windows installer and sign-in behavior on that PC, reviewer correction time and error rates, and the owner's willingness to pay again. No real firm, payment or production result is claimed here.
