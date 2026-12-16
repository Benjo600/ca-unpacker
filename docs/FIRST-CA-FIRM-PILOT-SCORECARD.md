# First CA firm pilot: blank scorecard

Copy this sheet once per attempt. Start with the [pilot profile](FIRST-CA-FIRM-PILOT-PROFILE.md), then rehearse the steps with the [fictional SBI demo](tandem-bank-statement-demo.md). **A rehearsal is not a customer trial or a paid pilot.** This is a blank template, not evidence that any firm used, approved or paid for CA Unpacker.

Share only this anonymized summary outside the firm. Use a random pilot code and role labels. Do not record firm or client names, contact details, account numbers, transaction dates or amounts, statement layouts that could identify the firm, file paths, screenshots, invoices, or original/exported documents. Keep working papers and how the findings were checked on the firm's PC.

## 1. Lock the comparison before starting

| Record before running | Fill in |
| --- | --- |
| Pilot code; exercise type | ____ / Fictional rehearsal or firm pilot: ____ |
| Scope | One client, one closed month; number of statements: ____ |
| Approved Windows candidate/version, Windows version | ____ |
| Fixed fee approved and payment confirmed? (yes / no / not applicable; no payment details) | ____ |
| Preparer and a separate reviewer assigned? (yes / no) | ____ |
| Minimum reduction in combined staff effort agreed in advance (%) | ____ |
| Order (manual first or app first) | ____ |

Use the same input packet, expected output and checks in both runs. Work separately: do not reuse transcribed rows, corrections or the other run's workbook. If the same preparer runs both, record the order and note any practice effect. Start after onboarding; record install/sign-in time separately so it is visible, not mixed into recurring effort. If there is no manual comparison on the same task, label the speed result **not measured**.

## 2. Time the path to a reviewer-ready workbook

| Minutes, including fixes and rechecks | Manual | With CA Unpacker |
| --- | ---: | ---: |
| Preparer's active work (including import/export setup or preparing the manual workbook) | ____ | ____ |
| Reviewer's active work (checking original evidence, resolving exceptions and rechecking) | ____ | ____ |
| Combined active minutes (sum of the two rows above) | ____ | ____ |
| Elapsed minutes to a reviewer-accepted workbook (includes machine waiting) | ____ | ____ |

- Measure both staff members' active work through approval. Do not count machine-only waiting as staff time, or double-count a person's correction time. Two staff working together each contribute their own time.
- Record one-time install/sign-in minutes: ____. Failed install or sign-in? ____.
- **Active minutes saved** = manual combined active minutes − app combined active minutes. **Percent saved** = active minutes saved ÷ manual combined active minutes × 100; if manual time is absent or zero, record **not measured**. Negative savings mean the app cost time. If a workbook was not accepted, record the attempt time and blocker, but leave the claimed savings unmeasured.

### Optional offline arithmetic check

From the repository root, this fictional example returns 20 active minutes saved (50%). The helper returns `null` (“not measured”) for incomplete timing or when either workbook was not accepted. It does not decide whether a pilot passed. Use count-only timing values; never add client information.

```sh
node --input-type=module -e "import {measurePilotTiming} from './scripts/pilot-timing.mjs'; console.log(measurePilotTiming({accepted:true,preparerMinutes:30,reviewerMinutes:10},{accepted:true,preparerMinutes:14,reviewerMinutes:6}));"
```

## 3. Record count-only quality results

The reviewer checks against originals on the firm's PC. “Not supplied” is not “passes”; a running balance alone does not prove an independently stated closing balance.

| Check | Fill in |
| --- | --- |
| Source transaction rows / exported rows / reviewer-approved rows | ____ / ____ / ____ |
| Missing rows / extra or duplicate rows / corrected rows | ____ / ____ / ____ |
| Dates and debit/credit directions match after review? | Pass / fail / not verifiable: ____ |
| Debit and credit totals match after review? | Pass / fail / not verifiable: ____ |
| Opening and closing balance status, separately | Opening: ____ / Closing: ____ (pass / fail / not supplied) |
| Unreadable or excluded files; remaining ambiguous rows | ____ / ____ |
| Exception types and counts only (no row content) | ____ |
| Reviewer accepted final workbook without rekeying the whole statement? | Yes / no: ____ |

## 4. Record the outcome

- **Decision:** Continue / repeat with agreed changes / stop / not yet decided: ____.
- **Primary reason and next action:** ____ (role only, no identifying details).
- **Completed paid pilot?** Mark yes only if payment is confirmed, the agreed Windows flow ran on the firm's PC, the reviewer accepted the workbook with no unresolved ambiguity, the pre-agreed staff-time target was met, and the owner recorded a decision. If any is missing, record the missing item rather than counting it as complete: ____.

This summary measures one workflow at one firm. It does not establish support for all statement layouts, downstream accounting approval, or general customer results.
