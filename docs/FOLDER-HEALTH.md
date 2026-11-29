# Folder health

`apps/engine/folder_health.py` answers the questions a CA asks of a client folder
before touching a number: is everything here readable, what repeats, do the
documents belong together, does the arithmetic hold, what contradicts itself and
what is simply missing.

Two modules sit underneath it:

| Module | Job |
| --- | --- |
| `apps/engine/canonical.py` | Inventory: hash every file, read it, collapse duplicates, name the canonical copy. |
| `apps/engine/packs.py` | Judge it at the client's strictness: traits inferred from the documents, questions for what they cannot prove, one `RulePack` of tolerances. |

Every conclusion carries evidence — a file path, a period, a document code. No
figure is corrected silently.

Today this is engine-level. `analyse()` returns a dict, `format_report()` renders
it as Markdown, and only `apps/engine/tests/test_folder_health.py` calls it. There
is no desktop button and no persisted run yet.

## What runs when a folder is pointed at

| Step | What happens | Code |
| --- | --- | --- |
| 1. Inventory | Every file under the path is listed (`rglob`, sorted, dot-files ignored). Each one is sized, SHA-256 hashed, classified and read. A broken file becomes an item with an `error`, not an exception. | `plan_folder()` → `inspect_file()` |
| 2. Duplicate collapsing | Three passes: identical bytes, same invoice identity, near-identical text. Each loser keeps `duplicate_of` and a plain `duplicate_reason`. | `plan_folder()` |
| 3. Conversion | Formats with no direct reader are routed through the office reader (`read_via="office"`); Apple/Outlook/archive containers are refused with the sentence to say to the client. | `_read_text()`, `_KNOWN_UNREADABLE` |
| 4. Parsing | Only `plan.canonical` items are parsed — one per duplicate group. Bank, invoice and GSTR files become rows; `tally`/`zoho`/`sap` are skipped on purpose; everything else lands in `skipped`. | `analyse()`, `_parse_bank()`, `_parse_invoices()`, `_parse_gstr()` |
| 5. Traits and pack | Facts are counted from the parsed rows, traits inferred from those facts, open questions listed, one pack resolved. | `_facts()`, `infer_traits()`, `questions()`, `resolve_pack()` |
| 6. Checks | Five check families run in a fixed order, every comparison using the resolved pack's tolerances. | `_check_balance_chain()`, `_check_payment_matches()`, `_check_invoice_conflicts()`, `_check_gstr()`, `_check_coverage()` |
| 7. Report | `analyse()` returns summary, traits, pack, questions, months, links, findings, missing, duplicates, unreadable, converted, skipped and a plain-language `conclusion`. | `analyse()`, `_conclusion()`, `format_report()` |

Step 5 runs before step 6 because the pack decides the tolerances the checks use.
A ₹20-lakh proprietor and a company are judged by different numbers on the same
folder.

## How a duplicate is decided

"Duplicate" means "only one of these should be parsed", never "delete one". The
three passes run in this order, and a file already marked as a duplicate is left
out of the later passes.

| Pass | Key | Threshold | Reason written |
| --- | --- | --- | --- |
| Identical bytes | SHA-256 digest, so renames and moved copies still match | exact | `identical file content (same fingerprint) as …` |
| Same invoice identity | `(gstin(s), invoice number(s))` from `_invoice_identity()`, only for `invoice` and `vendor_statement` with text | exact match, at least one invoice number required | `same invoice identity (tax number and invoice number) as …` |
| Similar text | `_similar()` — word-set Jaccard overlap, words longer than two characters | `0.97` | `almost the same text as … (same document, different copy)` |

Two details matter when reading a report:

- The identity pass only compares files whose kind is `invoice` or
  `vendor_statement`. A statement scanned twice collapses on text, not identity.
- The text pass never compares across kinds, and never overrides an identity
  match: if both invoices have a readable number, an identity mismatch keeps them
  apart even when the wording is nearly identical.

### How the canonical copy is chosen

`_choose_canonical()` sorts the group by `FileItem.quality()` and takes the first:

```
quality() = (read rank, line count, size)
read rank = native 3, office 2, ocr 1, none 0     # _READ_RANK
```

So a real text layer always beats a scan of the same document, then the copy with
more non-blank lines, then the larger file. A complete tie falls back to
`path.name`, compared in reverse sort order, so the choice is deterministic across
runs but arbitrary between two truly equal files.

## Originals are never deleted or modified

Everything in `canonical.py` is read-only towards the client's folder:

- Hashing opens the file `"rb"`; readers open read-only; nothing in the module
  creates, renames, moves or truncates a file.
- Duplicates are annotated on the in-memory `FileItem`, not on disk. The folder
  looks exactly the same after a run, and running twice gives the same plan.
- A file the engine cannot read stays in the plan as `unreadable` with a reason.

A converted copy points back at the original's fingerprint. In practice that means:

- The `FileItem` keeps the original `path` and the original `sha256`; the
  converted text is held against that fingerprint, and `read_via="office"` marks
  how it was obtained.
- Every row, link and finding that comes out of the converted text can be traced
  back to the exact bytes the client sent, because the fingerprint is the
  original's, not a derived file's.
- A derived file can never be mistaken for a new document in the folder: it
  carries the original's fingerprint, so the next run recognises it as the same
  document rather than a second invoice.

Today no converted file is written to disk at all — the office reader returns text
in memory. If that changes, the derived artifact must keep the original `sha256`
and stay outside the inventoried folder.

## Rule packs

A pack is a frozen `RulePack` in `PACKS`: four numbers plus the documents the
client is expected to send.

| Key | Label | Amount tolerance | Date window | Materiality | Required documents |
| --- | --- | --- | --- | --- | --- |
| `micro_proprietor` | Micro proprietor | ₹25 | 10 days | ₹5,000 | bank, invoice, GSTR-3B |
| `small_regular` | Small registered business | ₹5 | 7 days | ₹2,000 | bank, invoice, GSTR-2B, GSTR-3B |
| `services_professional` | Professional / services | ₹5 | 15 days | ₹2,500 | bank, invoice, GSTR-2B, GSTR-3B |
| `company_regular` | Company (audit-ready) | ₹1 | 3 days | ₹1,000 | bank, invoice, GSTR-2B, GSTR-3B, GSTR-1, books |

`amount_tolerance` is the rupee slack on every amount comparison.
`date_window_days` is how late a payment may be and still count as that invoice's
payment. `materiality` is the minimum difference worth reporting on a total.
`cash_heavy` widens only the date window, by 7 days, and says so in the pack
description; the amount tolerance stays honest.

`DEFAULT_PACK = "small_regular"` is documentation today: `resolve_pack()` ends in
an explicit `small_regular` branch rather than reading that constant.

### How traits are inferred

`infer_traits(facts)` guesses from the documents and records why in
`Traits.evidence`. Nothing is guessed from the client's name in the database.

| Trait | Read from | Rule |
| --- | --- | --- |
| `entity` | invoice `supplier_name` values joined into `facts["names"]` | name contains a proprietor marker, or a company marker (`private limited`, `pvt ltd`, `limited`, `ltd`, `llp`) |
| `turnover_band` | `facts["invoice_total"]` | `< ₹20,00,000` micro, `< ₹2,00,00,000` small, else large (`_turnover_band()`) |
| `scheme` | counts of invoices with and without tax | only taxed → regular; only untaxed → composition; mixed → regular, exempt treated as exempt |
| `sector` | SAC versus HSN counts in `_facts()` | any code starting `99` is a service code (SAC); 2B `place_of_supply` counts do not affect it |
| `cash_heavy` | bank narrations containing `CASH_WORDS` (`cash`, `atm`, `self`, `wdl`, `withdrawal by`) | `>= 0.35` of bank rows |
| `state_count` | distinct `place_of_supply` in GSTR rows | recorded as evidence, not used to pick a pack |

`_GOODS_HINTS`, `_SERVICES_HINTS` and `SECTOR_BY_CODE_PREFIX` are declared in
`packs.py` but nothing reads them yet — they are placeholders for a text-based
sector guess. The live sector test is the `99` prefix in `_facts()`.

### Which questions are asked, and why they are remembered

`_QUESTIONS` holds exactly three, each with its options:

| id | Prompt | Settles |
| --- | --- | --- |
| `scheme` | Is this client under the composition scheme? | `scheme` |
| `entity` | How is this client registered? | `entity` |
| `cash` | Does the client routinely deal in cash above ₹10,000? | `cash_heavy` |

`questions()` asks only what the documents could not settle: a trait is skipped
when it is already answered, or already inferred (`not in (None, "unknown")`).
Each open question carries a `guess` (a company is guessed as regular) and a `why`
taken from `Traits.evidence`, so the CA sees the reasoning that produced the
question rather than a bare form.

`resolve_pack()` then gives the answers priority over the inferred traits, in this
order — the first branch wins:

1. `composition`, or a micro turnover band → `micro_proprietor`
2. company entity, or a large turnover band → `company_regular`
3. services sector → `services_professional`
4. otherwise → `small_regular`

The answers are remembered per client because the same three questions would
otherwise be asked on every folder. `analyse()` accepts `answers` (a dict keyed
by trait: `scheme`, `entity`, `cash`) and never writes it. The desktop bridge
stores it against the client: `get_folder_answers()` / `save_folder_answers()`
write `pack_key` and `pack_answers` into the client's `profile_json`, beside the
`books`/`banks`/`broker`/`notes` extras `docs/CLIENT-PROFILES.md` describes. The
profile editor merges rather than replaces that JSON, so editing a client's
profile does not drop the saved answers. At the next run the same dict comes
back and `questions()` returns nothing for those traits.

## The checks

Five families, in the order `analyse()` runs them.

| Code | Function | What it compares | Tolerance | Severity |
| --- | --- | --- | --- | --- |
| `balance_chain` | `_check_balance_chain()` | opening + credits − debits versus the stated closing balance | `amount_tolerance` | high |
| `statement_gap` | `_check_balance_chain()` | closing of one statement versus opening of the next, same account | `amount_tolerance` | high |
| `unpaid_invoice` | `_check_payment_matches()` | invoice value versus any bank debit | `amount_tolerance`, `date_window_days` | low |
| `invoice_conflict` | `_check_invoice_conflicts()` | one GSTIN + invoice number carrying two values | exact, rounded to 2 decimals | high |
| `invoice_not_in_2b` / `supplier_not_in_2b` | `_check_gstr()` | invoice key versus the 2B keys | exact | medium |
| `gstr_total_mismatch` | `_check_gstr()` | book total versus 2B total per GSTIN | `materiality` | high |
| `missing_document` | `_check_coverage()` | required pack documents versus kinds present | — | medium for 2B/3B, low otherwise |

### Balance chain

For each parsed statement, `opening + credits − debits` must land within
`amount_tolerance` of the stated closing balance. A failure means rows were not
read, a page is missing, or the statement was edited. The check needs both
figures: a statement whose opening balance is zero or unreadable is skipped,
because the comparison would test nothing.

### Statement boundary

Statements are grouped by account number and ordered by their earliest transaction
month. Each adjacent pair must meet: the earlier closing versus the later opening,
within `amount_tolerance`. A gap is reported as unexplained money and a probable
missing statement — the commonest real defect in a client dump. Statements with no
readable account number are not grouped at all.

### Payment matching

Every invoice with a value and a date is matched against the pooled debits of every
statement: amount within `amount_tolerance` and a payment date from 0 to
`date_window_days` after the invoice date. A hit becomes a strong `invoice_paid`
link; a miss becomes a low-severity `unpaid_invoice` finding quoting the tolerance
and window used.

### Invoice number conflict

Invoices are keyed by `(supplier_gstin, invoice_number)`, both upper-cased. If one
key carries two different values rounded to 2 decimals, that is a `invoice_conflict`
at high severity with both values and both file paths. There is no tolerance here:
a rupee of difference is a real disagreement about one invoice, usually a retyped
duplicate or a misread digit.

### 2B presence

Invoices are keyed the same way against the GSTR-2B rows. Present → strong
`invoice_in_2b` link. The supplier is in 2B but the number is not →
`invoice_not_in_2b`. The supplier is absent from 2B entirely →
`supplier_not_in_2b`. Invoices without both a GSTIN and a number are skipped
rather than guessed at.

### 2B totals

Per supplier GSTIN: the 2B side sums `invoice_value`, falling back to
`taxable_value`; the book side sums invoice values from the folder. A difference
above `materiality` is a high-severity `gstr_total_mismatch`. Because the fallback
mixes taxable value with invoice value, a 2B file that only carries taxable value
will differ by the tax amount — materiality is what keeps that from becoming
noise on small suppliers.

### Missing-document coverage

`required_documents` from the pack is compared with the kinds actually present
among canonical files. Each absent type is listed in `missing` with the pack that
expected it, and one `missing_document` finding is raised per month seen in the
folder. The month list itself comes from bank row dates, invoice dates and each
GSTR file's first period (`_first_period()`), so an empty month inside the range
is not invented.

## Tax rules (`tax_rules.py`)

The pack decides how strictly documents are checked; `tax_rules.py` decides what
the law expects of that client. The two are deliberately separate, so a change in
matching tolerance never changes a tax threshold and vice versa.

`analyse()` builds a `TaxProfile` from the resolved pack, the inferred traits and
the CA's answers — scheme, registration threshold (goods or services, state),
composition limit and rate, whether e-invoicing applies — and reports it under
the result's `tax` key with `rules_as_of` and its sources.

Every number is data, dated:

| Constant | Value | Basis |
| --- | --- | --- |
| `REGISTRATION["goods"]` | ₹40 lakh | s.22, Notification 10/2019-Central Tax |
| `REGISTRATION["goods_low_state"]` | ₹20 lakh | states that did not adopt the ₹40 lakh exemption |
| `REGISTRATION["services"]` | ₹20 lakh (₹10 lakh in four states) | s.22 and its proviso |
| `COMPOSITION["limit"]` | ₹1.5 crore (₹75 lakh in eight states) | s.10, Notification 14/2019 |
| `COMPOSITION["service_limit"]` | ₹50 lakh, 6% | s.10(2A), Notification 2/2019 (Rate) |
| composition rates | 1% goods/traders, 5% restaurants, 6% services | Rule 7 |
| `E_INVOICING["threshold"]` | ₹5 crore, any year since 2017-18 | Notification 13/2020 as amended by 10/2023 |
| `PURCHASE_TDS` | ₹50 lakh, 0.1% | s.194Q |

Advisory findings `assess()` can return: `composition_charges_tax` (high),
`composition_interstate` (high), `composition_over_limit` (high),
`composition_no_credit` (medium), `registration_likely_required` (high),
`tax_charged_below_threshold` (low), `e_invoicing_missing` (medium),
`blocked_credit` (medium, matched against `BLOCKED_CREDIT_WORDS` for s.17(5)
heads), `reverse_charge` (medium, matched against `REVERSE_CHARGE_WORDS`),
`purchase_tds` (low), and `mixed_tax_treatment` (info).

None of them rewrites an amount, changes a status or blocks a pack. `RULES_AS_OF`
is printed with every result; when a notification changes a figure, update the
constant and the test that pins it in the same commit.

## Honest limits

- **Matching is by amount and date only.** A payment match never looks at the
  party name in the narration, the first qualifying debit wins, and a debit is not
  consumed — two invoices of the same value inside the window can both claim one
  payment. Payments made before the invoice date never match, because the window
  is one-sided.
- **No fuzzy party names.** 2B identity is an exact string match on GSTIN and
  invoice number. A transposed digit produces two findings — one "not in 2B", one
  "supplier not in 2B" — instead of a probable match. The same holds for the
  duplicate identity pass: a misread number splits one invoice into two groups.
- **Cash-flow timing is not modelled.** The payment window measures invoice date
  to debit date, so a client who pays on account, in advance, or in a lump sum
  covering several invoices will show `unpaid_invoice` findings that are not
  defects. A statement with no readable account number cannot be boundary-checked,
  and a folder holding only part of a month produces a boundary gap rather than a
  count of missing days.
- **A folder with no shared keys can only be grouped by period and amount.** If
  invoices carry no GSTIN or number and statements carry no account number, the
  only surviving comparisons are the payment amount-and-window match and the
  period list from `_months_present()`. Nothing joins a document to a party.
- **Coverage is per document type, not per month.** A bank statement for July
  satisfies "bank" for the whole folder, so an August statement that never arrived
  is not reported. Only document types absent altogether raise findings.
- **Text similarity is O(n²) and kind-scoped.** Every pair of text-bearing files is
  compared. On a large dump this is the slowest part of a run, and it cannot
  collapse two copies of the same invoice filed under different kinds.
- **OCR text feeds identity.** A scan whose invoice number is misread will not
  group with its clean copy, and will not match 2B. The report says what it read;
  it does not repair it.
- **`skipped` is a catch-all.** Anything that is not bank, invoice, vendor
  statement or GSTR — including office documents the classifier could not place —
  lands there. A document the CA thinks is present may be sitting in `skipped`.

## Adding a check

1. Write `_check_<name>(...) -> list[Finding]` in `folder_health.py`, taking only
   parsed rows and the resolved `pack`. Never re-read a file: parsing already
   happened, and a second read is a second opinion.
2. Use `Finding(code=..., severity=..., title=..., detail=..., evidence=[...])`.
   Put the number that triggered it in `detail` and the file path or period in
   `evidence`. Severity is one of `high`, `medium`, `low`, `info`.
3. Call it from `analyse()` inside the findings block, before
   `_check_coverage()`. Order matters only for reading the report; each check is
   independent.
4. If it produces a link rather than a problem, append to `links` with a `kind`,
   `from`, `to`, a plain-language `reason` and `confidence`.
5. Add a test to `apps/engine/tests/test_folder_health.py`, in
   `FolderHealthTests` if it needs a parsed folder, alongside a clean-folder case
   that must stay silent.

If the check needs a document type the engine does not classify yet, the work
starts earlier: the kind goes into `KINDS` in `apps/engine/kinds.py`, into the
`classify_path()` rules, and into `DOC_LABELS` in `folder_health.py` so the report
names it in plain words.

## Adding a pack

1. Add a `RulePack(...)` entry to `PACKS` in `apps/engine/packs.py` with a unique
   lowercase `key`, a `label` a CA would recognise, a one-line `description`, the
   four numbers, and `required_documents` using the kind names from
   `apps/engine/kinds.py`.
2. Add a branch to `resolve_pack()`. Branch order is the precedence order, so put
   the more specific case first and leave `small_regular` as the fallthrough.
3. If the pack depends on something the documents cannot prove, add an entry to
   `_QUESTIONS` and read the answer in `resolve_pack()` — the key used there is the
   trait name, not the question id.
4. If the traits should be inferred instead of asked, extend `infer_traits()` and
   write the reasoning into `Traits.evidence`, using the trait name as the key so
   `questions()` can quote it as `why`.
5. Run `python -m pytest apps/engine/tests/test_folder_health.py`.

Keep `required_documents` limited to kinds `folder_health.py` can actually parse.
Listing `books` means a Tally/Zoho/SAP export, which `analyse()` currently skips,
so the pack will report it missing even when the file is there.

## Tests

`apps/engine/tests/test_folder_health.py`:

| Class | Pins |
| --- | --- |
| `InventoryTests` | exact duplicate collapse, rescan grouped by identity, unreadable format says what to ask for, report shape |
| `FolderHealthTests` | a clean folder links invoice to bank and 2B, a broken balance is high severity, two values for one invoice number, invoice missing from 2B, pack chosen from the documents, answers override the guess, report renders as text |
| `PackTests` | turnover bands, company name settling the entity question, unproven traits becoming questions with a guess, proven traits not asked, composition answer picking the tolerant pack |
