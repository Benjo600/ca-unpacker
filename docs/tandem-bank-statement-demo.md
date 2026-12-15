# Tandem demo: Bank statement to reviewable Excel

**Audience:** A small CA firm preparing a first pass of its client's bank transactions. **Goal:** Compare the PDF to the exported Excel and tell when the running balance adds up but has not been independently verified. Allow 5–10 minutes. Use only fictional data and a disposable demo client.

## Sample input

Download the [fictional SBI-style PDF](../apps/engine/tests/fixtures/01_SBI_style_small_25_transactions.pdf). It is marked as fictional and contains a masked sample account and demo IFSC. Do not add real contacts, client documents, or bank credentials.

## Walkthrough

1. In **Documents**, create a client named `Demo Trading Company (synthetic)` using **Add client**. Leave GSTIN and contact fields blank. Use **Create period** for July 2026.
2. In the period, choose **Add files** and select only the demo PDF. Wait for the bank Excel pack. If the file is listed as Unknown, correct its type to bank statement before building the pack.
3. Open the resulting Excel pack. In **Transactions**, compare the first UPI debit (₹2,292.08) and second NEFT credit (₹8,850.37) with the PDF, then find the last running balance. In **Balance Check**, note the result and the difference between inferred opening and stated closing.

## Expected result

| Check | Expected |
| --- | --- |
| Currency and date range | INR; 1–5 July 2026 |
| Transactions | 25; no inferred transaction rows |
| Debits | 15 totaling ₹51,770.04 |
| Credits | 10 totaling ₹2,64,778.20 |
| Net movement | +₹2,13,008.16 |
| Opening balance | ₹1,25,000.00, inferred from the first transaction |
| Last running balance and computed closing | ₹3,38,008.16 |
| Separately stated closing balance | Not supplied; **COULD NOT VERIFY** |

The tester should be able to find both amounts in the source PDF, reproduce the debit and credit totals, and explain why **COULD NOT VERIFY** is expected. This exercise does not certify a statement, file anything, or replace accounting sign-off.

**Verification scope:** An [end-to-end regression](../apps/engine/tests/test_stage3_gate.py) imports this exact fictional PDF through normal intake, reopens the published workbook, and checks its totals, source-page markers and unverified closing balance. No customer session or packaged Windows run was performed.
