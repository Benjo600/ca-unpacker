# Evidence review v1

Build a pack for each client period, then open **Client follow-ups** on the
dashboard. Opening a period shows the question for the CA, the evidence
available, and the amounts compared. Existing profession checklists add the
essential documents they expected. A missing item is a follow-up, not a filing
determination. The new findings stay in the local library database; they are
not added to shared pack manifests or transmitted.

| Rule | What it actually checks | What it does not claim |
| --- | --- | --- |
| document_unverified | Source-file outcome indicates failed, unclassified or needs review | That a missing client document was never provided |
| statement_boundary | Same identified bank account and confirmed currency; compares explicit closing and opening for non-overlapping observed activity periods | That a gap proves a missing month, a fraud, or a loss |
| cash_deposit_support | Explicit deposit narrations and identified cash-to-bank Contra vouchers by account, currency and month; supports a narrow Tally export with identifiable ledger legs and explicit currency | That all cash postings were identified, or that a discrepancy is taxable income |
| card_payment_link | Explicit bank settlement and card payment credits by suffix, confirmed currency, amount and dates within three days | That purchases must equal payments, that an unmatched credit is suspicious, or that totals were adjusted |
| gst_purchase_support | Supported books/GSTR-2B reconciliation results, with source pointers and the observed amounts | ITC eligibility, statutory compliance, or an obligation to amend |

Known repeated cash records suppress the combined difference. Inferred bank
entries, ambiguous currencies, and records without matching account evidence
do not contribute to definitive comparisons. Some tax documents cannot be
read by this build and still need the CA to check them. More original bank
layouts and Tally formats need fixture and Windows testing. The dashboard
reflects the last pack built with the current imported records, not live
manual changes to a workbook.

## Before activating statutory rules

This branch adds advisory evidence checks, not tax-law thresholds. Keep
statutory rules separate from heuristics and profession checklists. For every
statutory rule, pin the official instrument and clause, applicable period,
amendments, covered taxpayer or reporting party, effective dates, a source
checksum, verified examples, and an independent CA sign-off. Publish the
rule identifier and version with every output; unknown or outdated coverage
must produce “not checked,” never a clean result.

For the two legal bases and official inputs, start with the Income Tax
Department’s [new Act scope FAQ](https://www.incometax.gov.in/iec/foportal/help/all-topics/e-filing-services/objective-and-scope-new-act-faq),
[statutory form downloads](https://www.incometax.gov.in/iec/foportal/downloads/income-tax-forms),
and [return downloads](https://www.incometax.gov.in/iec/foportal/downloads/income-tax-returns).
Do not equate an institution’s reporting requirement with the customer's tax
liability. No statutory rule was activated in this release.
