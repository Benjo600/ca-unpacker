# Improvement register

A permanent record of defects found by testing the engine with generated
documents, and what each fix changed in measurable terms.  Newest first.
Every entry names the regression test that pins the fix and, where a number
existed, what it was before and after.  Entries without a measured pair say
so plainly — no invented baselines.

Ground rules:

* Verification always uses **freshly generated** documents from the factory;
  a previous run's grade CSVs are history, never proof that new code works.
* Speed pairs are wall-clock A/B on the same machine and load, not profiler
  shares (see the 4 Dec correction below).

---

## 2026-12-09 — FIXED: a row whose amount *and* balance came from the neighbouring line

* **Found:** shard 001124, `Kotak_lowres_image_094_Jul2026.png`, 20 rows against
  18 with credit ₹35,106 → ₹38,520.50 and debit ₹12,415 → ₹15,829.50 — both high
  by ₹3,414.50, i.e. two bridges of ₹1,707.25.
* **Root cause:** the 19/07 row kept its correct amount (credit ₹3,414.50) but
  took the *previous* line's balance (₹24,23,266.00 instead of ₹24,26,680.50).
  No amount can tie a wrong balance, so the engine invented a bridge, then a
  second one at the next printed balance: a one-row column shift, not a misread
  number.
* **The fix:** the chain-checked re-read now evaluates **(amount, balance)
  pairs**, not amounts alone. The strip supplies both numbers with their
  horizontal centres, and the pair is accepted only when the amount is printed
  to the left of its balance, the pair ties the running balance exactly, and
  exactly one pair fits. The corrected balance is written to the audit beside
  the amount, with page and coordinates. Two plausible pairs still change
  nothing; nothing is derived from arithmetic alone.
* **Verified:** the document now parses as **18 rows** with debit ₹12,415 and
  credit ₹35,106 — exactly the manifest truth, no bridges, one recorded
  correction (amount unchanged, balance corrected). All five earlier fixtures
  still parse to 18 rows with exact totals. 18 tests (13 unit incl. the pair
  shift and the ambiguity guard, 6 real fixtures); targeted bank, OCR, balance
  and approval suites 90 passed; full suite **1,332 passed, 5 skipped, 201
  subtests**. Shard 001124 re-graded through the queue's own command; two earlier
  shards re-graded and compared row-for-row with their archives.
* **Honest limit:** the rule relies on printed column order — an amount sits to
  the left of its balance. A page that printed them the other way round would
  not be resolved here; it would surface as a statement-level balance mismatch
  rather than a silent swap.

## 2026-12-08 — OPEN (fixed 2026-12-09): amount and balance shift together on one low-res scan (shard 001124)

* **Found:** `Kotak_lowres_image_094_Jul2026.png` in shard 001124 graded
  **20 rows against 18**, credit ₹35,106 → ₹38,520.50 and debit ₹12,415 →
  ₹15,829.50 — both high by ₹3,414.50, which is **two** bridges of ₹1,707.25.
* **The shape:** the printed 19/07 and 22/07 rows have both their amount *and*
  their balance taken from the wrong neighbouring line, so each row contradicts
  the running balance and a bridge is invented. The parsed 19/07 row even lands
  back on the balance it started from (net zero after the bridge), which is the
  signature of a one-row column shift.
* **Why the chain-checked re-read cannot fix it:** that repair proposes
  *amounts* and accepts one only when it ties the row's **printed balance**. Here
  the printed balance is itself the wrong line's, so no amount can tie it — and
  inventing a balance from arithmetic is exactly what the rules forbid.
* **Not a regression:** parsing the same file with the re-read disabled produces
  the identical 20 rows and totals, so the fix neither caused nor worsened it.
* **Proposed direction (not started):** when a row's amount cannot tie *and* its
  stated balance equals the previous running balance while the row carries a
  non-zero amount, treat the pair as shifted: re-read both the amount and the
  balance from the strip and accept the pair only when it ties the previous
  balance *and* the next printed balance. Two-point verification, still no
  invented figures; anything else stays pending for a person.
* **Status: OPEN.** Document, shard and result row preserved; the batch is
  folded honestly with this one failure.

## 2026-12-08 — FIXED: a low-resolution row is re-read and confirmed by its own balance

* **What was wrong:** on five low-resolution scans the parser attached the
  *next* row's amount to a printed row. The row then contradicted its own
  printed balance, so `_implied_gap_row` invented a bridging transaction of
  exactly the difference: 19 rows against 18, both totals high by the same
  figure. The page-level OCR had read the right amount all along (for
  shard-000740: `1157.25` at 0.94), so this was never an OCR failure in the
  ordinary sense — it was the parser failing to ask the page again.
* **The fix (two files):** `ocr.reread_row_amounts` reads one printed row's
  full-width strip from the same prepared image at 4× with a band of ±1.2 row
  heights, returning every plain amount token with its confidence and position.
  A band narrower than that clips digits (measured: `2345.50` came back as
  `234`), and a wider one merely adds neighbours, which the arithmetic then
  rejects.
  `parser._chain_checked_amount` is called only when a row refuses to tie: it
  accepts a candidate only when OCR produced it *and* it makes the printed
  balance arithmetic tie exactly, records the original reading, the corrected
  reading, the token, the confidence, the page and the bbox on the row, and
  drops the stale break flags. Two near-tie readings (within the one-rupee
  tolerance) are ambiguous and change nothing. Genuine missing transactions —
  where no printed amount can tie — keep their bridge and their pending row.
  Arithmetic never produces a value; it only chooses among values the page
  printed.
* **Verification, all five fixtures re-parsed through the real engine:**

  | Shard | Rows before → after | Totals before → after | Correction |
  |---|---|---|---|
  | 000721 | 19 → 18 | ₹1,148,936 debit → ₹9,552 | credit ₹239.25 → ₹2,345.50 |
  | 000740 | 19 → 18 | ₹13,742.25 → ₹12,607 | debit ₹2,292.50 → ₹1,157.25 |
  | 000756 | 19 → 18 | ₹19,782.25 → ₹12,949 | debit ₹8,142.50 → ₹1,309.25 |
  | 000798 | 19 → 18 | ₹13,043.25 → ₹11,350 | debit ₹2,831.50 → ₹1,138.25 |
  | 000813 | 19 → 18 | ₹13,058 credit → ₹33,521 | credit ₹723.25 → ₹11,217.50 |

  Every row count and both totals now equal the manifest truth exactly, no
  bridging row remains, and each document carries exactly one recorded
  correction with its coordinates.
* **Tests:** `test_chain_reread.py` — 11 unit tests (a confirmed reading is
  accepted; no tie changes nothing; arithmetic alone invents nothing; two
  near-tie readings are left for a person; the same reading twice is not
  ambiguous; a credit correction works; no printed balance or two populated
  columns are never rewritten; a genuine missing transaction keeps its bridge;
  a readable statement triggers no re-read) plus 5 tests against the real
  documents. Targeted bank, OCR, balance and approval suites: 90 passed.
* **Honest limit:** the re-read can only rescue a row whose printed balance is
  readable. A row whose balance is also unreadable still falls back to the
  bridge and the pending approval; nothing is guessed.

## 2026-12-07 — OPEN (fixed 2026-12-08): a low-resolution Kotak scan reads one balance 2,106.25 out and bridges it

* **Found by batch 000721** (first grading of that shard):
  `Kotak_lowres_image_094_Jul2026.png` graded **19 rows against a truth of 18**.
  Credit and debit totals match the truth exactly (₹36,882.00 / ₹9,552.00) and
  the closing balance matches, so no money moved — but the engine inserted one
  bridging row dated 10/07 (credit ₹2,106.25), which is the row it could not
  explain.
* **Not a regression.** The same file parsed with the code from before the
  one-approval-item change (`a3ac1e5`) produces the identical 19 rows and the
  same bridge, and two runs on current code are identical: deterministic and
  pre-existing.
* **What is established:** the running balance jumps by ₹2,106.25 between the
  07/07 and 10/07 rows while both printed rows are present and the totals tie.
  Either a printed balance on that page was read ₹2,106.25 out, or a printed row
  was lost and the bridge took its place. The bridge is flagged for the CA in
  either case.
* **Second instance (batch 000740):** the same shape on a different generated
  file of the same name. Here the arithmetic names the culprit: the running
  balance before the suspect row is ₹7,68,218.25 and the next printed balance is
  ₹7,67,061.00, which needs a debit of **₹1,157.25**, but the row was read as
  **₹2,292.50** — exactly ₹1,135.25 too much. The engine then invented a
  ₹1,135.25 bridge, so both totals came out ₹1,135.25 high while every printed
  row was present. The debit, the credit total and the bridge all differ from
  the truth by the same ₹1,135.25, which is what makes the diagnosis certain.
* **Why the existing repair missed it:** the row-strip re-read only re-reads
  numeric tokens below 0.95 confidence (the register's honest limit, recorded on
  2026-12-06). This token came back confident and wrong, so nothing re-checked
  it; the balance chain is the only witness, and today the engine answers a
  broken chain with a bridge instead of re-reading the row that broke it.
* **Proposed fix (not started):** when a printed row does not tie but its own
  printed balance does, re-read that row's amount from its row strip at the
  existing 4x upscale; accept the new value only when it makes the chain tie
  exactly. That repairs the figure from the page instead of inventing a
  transaction, and it never overrides a reading the balances already support.
* **Frequency so far:** 1,422 low-res documents graded, 2 failures, both this
  class — 0.14% of that family, and both honestly flagged to the CA rather than
  silently wrong.
* **More instances (23:00 IST):** a fourth, `Hdfc_lowres_image_095` again in
  batch 000756, and a fifth Kotak in batch 000798, each with credit and debit
  inflated by the same figure (₹6,833.25 and ₹1,693.25). The class is now
  four documents in roughly 1,600 low-res documents graded — recurring, not
  rare, and always a single amount read high with the bridge covering it.
* **Status: OPEN.** Next step is the proposed re-read, with these two documents
  as the fixtures. The document, shard and result rows are preserved.

## 2026-12-07 — FIXED: one approval item per unreadable transaction row

* **Found (owner review of the batch-321 evidence):** a row whose transaction
  amount could not be read was read as if its printed *balance* were the
  amount. The reader then invented a balance for that row and, at the next
  printed balance, invented a bridging transaction to close the gap it had
  created: **two approval items for one unreadable row**, and money that was
  never on the page. The pre-fix reading of the batch-321 statement credited
  ₹11,50,526.50 and debited ₹11,40,527.00 against a truth of ₹29,474 / ₹8,409.
* **Root cause:** the line reader takes the last amount on a line as the
  balance. When a row prints a single number because its amount is unreadable,
  there is nothing to take, so that balance was treated as the amount;
  `_align_to_running` then inferred a balance, and `_implied_gap_row` fabricated
  the bridge.
* **The fix:** before finishing rows, the *next* printed balance is used to
  decide whether a lone number is this row's balance. When it ties, the row is
  kept as a real printed row with its amount left unknown, flagged
  `amount_unreadable`, approval pending — and no bridging row is created for it.
  Nothing is filled in: the printed balance, date, narration, page and
  coordinates stay exactly as printed. Rows that carry a printed balance, and
  genuine missing-transaction gaps, are untouched.
* **Approval sheet:** it now says which kind of row it is showing. An
  amount-unreadable row *is* printed in the statement; an inferred row is not.
  Both were previously described as "NOT printed in the statement", which was
  untrue for the unreadable case.
* **Before/after, same input, real engine:** 4 rows / 2 approval items, with a
  fabricated ₹10,25,000 credit and ₹9,99,500 debit → **3 rows / 1 approval
  item**, no fabricated money, printed balance ₹10,25,000 kept with its
  coordinates.
* **Regression tests:** `test_amount_unreadable.py` (8 tests): one unreadable
  row; two unreadable rows in one statement; readable rows unaffected; repeat
  processing keeps one fingerprint per row; approve, reject and resubmit.
  Full suite: **1,314 passed, 5 skipped, 201 subtests passed**.
* **Re-grade check through the real application:** shards 000321, 000448 and
  000455 re-graded after the change — rows, totals and failures identical to
  their archived runs (0 failures), so no previously passing document moved.
* **Honest limit:** a row whose amount is *misread* as a smaller number but
  which prints a valid balance is a different question (is a transaction
  missing, or is the amount wrong?) and still produces its own bridge item; it
  was not merged here, because the two items do not represent the same object.

## 2026-12-07 — VERIFIED CLOSED: the skewed-scan row/balance finding (batch 321)

* **The claim being checked:** the 18-row Axis scanned statement in batch 000321
  was first written up as "balance words band with the wrong rows", then
  reclassified as "one unreadable amount triggers a two-row balance bridge".
  The second diagnosis was the accurate one, and the misread itself was fixed
  on 2026-12-06 by the row-strip re-read.
* **Fresh verification (2026-12-07 11:37 IST, revision `45c4012`):** the
  document was re-read alone through the real engine, in an isolated sandbox,
  with current code — not taken from an old result file.
  * **before** (2026-12-05): 19 rows, credit ₹1,170,001.00, debit
    ₹1,148,936.00, flag `inferred_from_balance`, **failed**;
  * **after**: 18 rows, credit ₹29,474.00, debit ₹8,409.00, balance `match`,
    no flags, **passed**;
  * the engine logged "Re-read 1 weak numeric token(s) from their row strips",
    i.e. the designed repair path ran, found the printed amount, and the two
    bridge rows were never needed.
* **Evidence:** `11_REPORTS/evidence-shard321-before.csv` and
  `11_REPORTS/evidence-shard321-after.csv` in the factory root.
* **Status: CLOSED.** The band-association symptom does not reproduce: rows
  pair with their own balances and both totals equal the truth exactly.
* **Still open, and explicitly not a code defect:** when a printed row is
  genuinely unreadable, the gap bridge produces two pending approval rows
  rather than one. Whether that should collapse into a single approval row is
  a product-owner decision; nothing was changed unilaterally here.

## 2026-12-05 — a low-resolution scan misread one balance (found in the bank backlog)

* **Bug discovered (bank backlog batch, shard 146):** a 910x1287-pixel scan
  of a Kotak statement — small text, but *above* the engine's 1,200-pixel
  minimum, so it was OCR'd at native size — misread one balance token as
  `3998660` (confidence 0.64 while the rest of the page scored ~1.0).  The
  balance check then honestly reported a mismatch, so nothing was corrupted
  silently — but a true statement was graded wrong.  The grading run
  reported **99/100**.
* **Root cause:** the OCR variant ladder exists for images, but its quality
  signal is the page *mean* (which stays ~1.0 with one weak token), and
  nothing re-read the image at a larger working size: the 1,200-pixel
  minimum only upscales images *below* it.
* **Code change:** the image path now re-reads once at twice the minimum
  working size when any digit-bearing word comes back below 0.90
  confidence, and keeps whichever pass measures better (the same quality
  measure the variant ladder uses).  On the fixture, the 2x pass reads the
  balance as `399986.00` at ~1.0 confidence and the statement's arithmetic
  closes again.
* **Regression test:** `test_stage4_ocr.py::LowResolutionOcrTests`, backed
  by the real fixture committed at
  `apps/engine/tests/fixtures/kotak_lowres_statement.png` (39 KB); it also
  pins that a clean high-confidence page never pays for a second pass.
* **Before/after accuracy:** the same 100-document shard re-graded fresh:
  **99/100 → 100/100**.
* **Before/after speed:** the retry costs one extra OCR pass only on
  documents that trigger it (a weak numeric word below 0.90); clean pages
  are unchanged.
* **Verification result:** fresh re-grade of the whole shard through the
  real application; cumulative baseline re-folded to
  **16,767 documents, 0 failures**.

## 2026-12-05 — Round 6: duplicate identifiers, wrong types, nested archives, mixed sheets

* **Four format adversaries, all reasoned first, all handled correctly on
  the first grade (4/4):**
  1. *Duplicate voucher numbers in a Tally day-book* — two vouchers share
     `PUR-9001` with different amounts; dropping either would lose money.
     The engine read **both rows** (truth 2 rows, totals ₹3,540 / ₹3,000).
  2. *Portal numbers quoted as strings* — a GSTR-2B whose `val`/`txval` are
     `"1180.00"` strings instead of numbers; the reader coerced them and
     reported the exact truth.
  3. *Archive inside an archive* — refused by the intake's designed rule,
     with nothing stored under the name (`dropped_archive` convention).
  4. *One workbook, two disagreeing sheets* — the first sheet is the
     invoices export, the second an unrelated attendance layout; the engine
     read the first sheet only and left the second out of the totals.
* **Verification:** the four fixtures are now a permanent part of every
  corpus build (`build_format_adversaries`, wired into `build_standard`);
  the round-6 rows are folded into the cumulative baseline
  (**15,567 documents, 100.00%**).

## 2026-12-06 — FIXED: a repeated-digit amount is now re-read from its row strip

* **Found (bank backlog batch, shard 321):** an 18-row Axis scanned
  statement parsed as **19 rows** — the two extras are the engine's
  *designed* balance-gap bridge (flagged `inferred_from_balance`,
  `needs_approval=True`, approval pending), triggered because OCR read the
  10/07 row's printed amount `9999.50` as `95`, and the layout dropped the
  row (`incomplete_transaction_row`).  The bridge rows chained the
  balances correctly, so the money was bridged, not invented — but the CA
  saw two pending rows, and the graded truth (18 rows) could not match.
* **Root cause (isolated):** RapidOCR's recognition weakness on
  *repeated-digit* amounts at the 200 dpi page scale.  A tight crop of the
  token came back empty (detection lost it), but a 4x upscale of the
  token's **full-width row strip** read `9999.50` at confidence 1.0.  The
  same page read clean at 110/150 dpi; other amounts, including
  non-repeated neighbours, scored ~1.0 throughout.
* **The fix:** after each image OCR pass, every digit-bearing token below
  0.95 confidence is re-read once from its own row strip (a 4x upscale of
  the row band cut from the prepared, deskewed image, with the word's
  bottom-up y flipped into top-down pixels).  A replacement is accepted
  only for a well-formed plain amount whose horizontal centre matches the
  original within tolerance and whose confidence is higher.  The row-strip
  re-read costs one extra OCR call only on pages that have a weak numeric
  token, and leaves clean pages untouched.
* **Verification:** fresh end-to-end re-grade of shard 321 through the real
  application — **100/100 pass** (was 99/100 with 2 extra bridged rows).
  Regression test `test_stage4_ocr.py::RepeatedDigitOcrTests`, backed by
  the real statement fixture `axis_scanned_statement.png`, asserts
  `9999.50` survives extraction.  OCR, cache, probe, scanned-layout and
  bank suites all green (26 + 22 tests).
* **Baseline after folding:** **43,927 graded, 43,927 pass, 0 fail,
  100.00%** — the previous single honest failure is now a pass on the same
  document, and all earlier counts are intact.
* **Honest limits:** the re-read only rescues a token the detector kept at
  a wrong value; a token the detector never placed still relies on the
  page-level variant ladder.  Repeated-digit reads that come back at
  >= 0.95 confidence are not re-checked.

## 2026-12-07 — FIXED: a wrong second opinion replaced a clean reading

* **Found by:** the 22:36 grading batch (shard-000448).
  `Hdfc_broken_running_085_Jul2026.pdf` (7 printed rows, one deliberately
  broken running balance) produced **9 rows**.  The extra two were invented
  "Inferred from the balance gap" rows.
* **Root cause:** the printed lines and the word-column reading both gave the
  correct 6 printed rows plus the one expected gap row whose balance the
  statement itself breaks.  The pdfplumber second opinion split one amount's
  digits across two table cells ("266.2" | "5"), which misread two balances
  (777.13 as 5777.13, -231.12 as +231.12) and then "verified" itself by
  inventing two more gap rows.  Both readings ended on the printed closing
  balance, so the strategy chooser compared them on total row count and
  preferred the one with more rows — the incorrect one.
* **The fixes:**
  1. `_choose_rows` now ranks a reading by the printed rows it holds together
     and the rows it had to invent; fewer invented rows wins.  More printed
     rows still decides when neither reading invents any.  (Regression:
     `test_bank_strategy_choice.py`, 4 tests.)
  2. A table row with no mapped narration column no longer carries the money
     cells in its description ("... Withdrawal 266.25 777.13"); the amounts
     are stripped the way the line reader already strips them.
* **Verified:** the document now parses as exactly 7 rows (6 printed + 1
  flagged gap row) and matches the manifest; shard-000448 re-graded through
  the real application.
* **Honest limit:** the table split-cell misread itself is not repaired —
  when a table reading is the only one available, a grid line cutting
  through a number can still misread it.  The chooser now refuses to prefer
  that reading over a cleaner one, and the description no longer inherits
  the money, but a misread digit inside a balance cell is still possible and
  is caught by the grader's row comparison, not prevented.

## 2026-12-06 — Activating field-level facts: 100/100, and four more defects

* **What was done:** after fixing the manifest writer, a fresh 100-document
  bank shard (text PDFs, scans, rotated and stamped images) was graded end
  to end with the per-row facts actually active.
* **Result: 100/100 pass**, including every scanned image.  The comparison
  now asserts, per row, the date and the withdrawal/deposit (and, on text
  documents, the narration and balance); the `9999.50` → `95` class of
  misread can no longer hide behind matching totals.
* **Defects the activation exposed, all fixed:**
  1. the facts never reached the written manifest (entry above);
  2. the Dr/Cr suffix layout writes its facts as *amount, marker* rather
     than *withdrawal, deposit*, so the grader compared an amount to a
     marker — it now reads `Dr`/`Cr` as the direction;
  3. the grader excluded every `inferred_from_balance` row, but a stamped
     scan keeps a real printed row whose balance alone was inferred — it
     now excludes only the rows the engine itself invented (description
     "Inferred from the balance gap…"), so the stamped row is asserted and
     passes;
  4. `01 Jul 2026` dates leaked their year into the narration ("2026 NEFT
     CR …"), because the year token sat past the narration column's left
     edge — `layout.py` now drops a token that is the year of the row's own
     printed date.  Regression test in `test_stage3_bank.py`.
* **Baseline after folding:** **45,227 graded, 45,227 pass, 0 fail**
  (12 fresh shards + the 100-document facts pilot).
* **Honest limits:** the remaining 45,127 factory documents were graded
  before facts existed and cannot be upgraded (regeneration is not
  bit-identical); scans assert date and movement only, never narration or
  balance; the narration still carries the printed Type word
  ("… Deposit"), which is what the file prints on that line.

## 2026-12-06 — FIXED: the field-level facts never reached the written manifest

* **Found while auditing the corpus:** every one of the 12,000+ generated
  shard manifests carried **zero** per-row facts, so the field-by-field
  comparison added on 2026-12-05 (`corpus_run.py`) had never run on a single
  factory document.  `Entry` carried the facts, `build_banks` filled them in
  — but `Entry.manifest()` did not serialise them, and the grader reads the
  written manifest.  Rows were therefore still judged on counts, totals,
  balances and flags only.
* **Impact, stated plainly:** the cumulative baseline's per-row money, date
  and narration assertions applied to the pilot fixtures only.  The 43,927
  graded factory documents were graded on row counts and totals.  A single
  wrong digit that kept the totals intact could have passed unnoticed.
* **The fix:** `Entry.manifest()` now writes `facts` when an entry has them
  (and leaves the key out otherwise).  A regression test
  (`apps/engine/tests/test_corpus_facts.py`, 8 tests) pins both halves:
  the written manifest carries the rows verbatim, and the grader fails a
  wrong balance, date, narration or missing row while ignoring the bridge
  rows the engine inserts.
* **Verification, end to end:** a fresh bank shard generated through the
  real factory path (100 documents, 84 carrying facts) is graded through
  `corpus_run.py` with the field-level comparison active.
* **What this does not fix:** the 1.2 M already-generated documents cannot
  be given facts after the fact — regenerating a shard is not bit-identical
  (variant weights and generator code changed after generation), so a
  back-fill would describe different documents.  Old shards keep their
  honest, weaker grading; new shards carry the full facts.

## 2026-12-05 — Field-level facts now cover dates and narrations

* **The upgrade:** the per-row facts comparison in the grader now asserts
  every field of every printed bank row — date (normalised on both sides
  through the engine's own `normalize_date`, so `01/07/2026`, `01 Jul 2026`
  and `2026-07-01` all compare as ISO), narration (whitespace-collapsed and
  Dr/Cr-marker-stripped on both sides, case-folded), plus the money fields
  from the previous round.  Rows the engine inserts to bridge a balance gap
  are excluded from the alignment, since the manifest describes only what
  was printed.
* **Design input:** a survey of the engine's normalisation rules (bank and
  invoice date paths both funnel through `normalize_date` in
  `apps/engine/parsers/bank/money.py`; narrations are built by
  `strip_drcr_marker` + whitespace collapse) — the comparison uses the
  engine's own helpers so it can never drift from what the engine emits.
* **Verification:** a fresh 60-document bank pilot shard with the full
  facts graded end to end: **60/60 pass** with date and narration checks
  active (the shard also exercised `month_name_dates` dates, which
  normalised and matched).  Folded into the cumulative baseline
  (**42,327 documents**).
* **Honest limits:** image variants carry no facts (OCR narrations
  truncate at 24 characters, so narrations there remain unasserted);
  the `unsupported_layout` variant's facts may assert differently under
  the generic parse path — the first mismatch there gets triaged, not
  hidden.
* **Correction (2026-12-06):** the written-manifest defect above means the
  facts described here were never actually serialised at the time, so the
  60/60 pilot result above was a count/total result, not a field-level
  one.  The comparison itself was correct; it had no data.  Fixed in the
  entry above.

## 2026-12-05 — Round 10: field-level facts caught a stamped scan losing six rows

* **The upgrade:** bank-statement ground truth now carries the per-row money
  facts exactly as printed (date, narration, withdrawal/deposit, balance —
  mirrored from the file by `_bank_facts`), and the grader compares the
  engine's parsed rows **field by field**.  A wrong digit is now a finding
  even when the row count and totals happen to agree.
* **The defect it caught immediately:** on a stamped scan (a bank stamp over
  the balance column), six of ten rows lost their printed balance to the
  stamp — and the parser dropped those rows entirely ("incomplete
  transaction row"), so real money vanished from the totals (4 rows,
  ₹8,835 credit instead of ₹12,206).  Two layers of root cause:
  1. the row collector required a readable balance before keeping a row
     (`_row_ok`), and the word-layout path fell back to a blind
     amounts-guess that mangled the row when the balance was absent;
  2. the OCR variant picker could prefer a preprocessing variant that lost
     the hard rows entirely, because its *mean* confidence was higher.
* **The fix, in three parts:** a row with a date and a column-mapped amount
  is kept and flagged `balance_unreadable` (tables.py), the word-layout
  path keeps the mapped amounts instead of guessing when the balance column
  read nothing (layout.py), the running-balance pass infers the hidden
  balance from the ledger chain and flags it `inferred_from_balance`
  (parser.py), and the OCR ladder never accepts a variant that dropped
  more than a third of the page's words (ocr.py).
* **Regression test:** `test_scanned_bank_layout.py::StampedBalanceTests`
  (fails before the fix: the stamped rows were skipped).
* **Before/after accuracy:** the fresh stamped pilot shard: **59/60 →
  60/60**, with all 10 rows present and the balances honestly flagged as
  inferred.  Folded into the cumulative baseline (**23,067 documents,
  100.00%**).
* **Honest limits:** the first stamp geometry covered the amount column
  too; six unreadable amounts are unrecoverable by any reader, so the
  fixture now models a real stamp over the balance column only.  The
  field-level check also currently asserts money fields (date/narration
  comparison is deferred — the engine normalises dates and narrations, and
  asserting those needs the same evidence discipline).

## 2026-12-05 — Round 9: very large documents

* **Two size adversaries, both graded correctly on the first attempt
  (120/120 across two pilot shards):** a 1,500-voucher Tally day-book
  (previously only the very first full-corpus build ever produced one) and
  a 400-item, ten-page invoice.  Neither hit any resource or timeout limit;
  grading times stayed in the same band as ordinary documents
  (the two shards: 55 s and 98 s for 60 documents each).
* **Verification:** folded into the cumulative baseline (**20,607
  documents, 100.00%**).  Both shapes are permanent fixtures.
* **No engine defect.**

## 2026-12-05 — Round 8: a two-page invoice whose second page is lost

* **The adversary:** a 45-item invoice scanned into two pages where the
  second page (its final items and the totals footer) is lost in the
  scanner.  Ground truth written from the ledger: the 40 items on the
  surviving page are real money; their sum is the derived total.
* **Result:** the engine read the surviving page, derived the totals from
  the items it could see, and matched the ledger truth exactly
  (**60/60 across the pilot shard**, folded into the cumulative baseline at
  **19,287 documents, 100.00%**).  A lost page no longer loses the money
  that was scanned.
* **No engine defect** — the derived-totals path with its honest flag covers
  this; the shape is a permanent fixture of every invoice shard.

## 2026-12-05 — Round 7: skewed and stamped bank scans

* **Two new scan adversaries, both handled on the first grade (60/60 across
  the pilot shard):** a statement scanned at a 5-degree skew (the deskew
  path measured and levelled it), and a printout whose balance column is
  half-covered by a processing stamp (the OCR read through the stamp; the
  rows and closing balance came out exact).
* **Verification:** fresh 60-document bank pilot shard through the real
  engine; folded into the cumulative baseline (**18,027 documents,
  100.00%**).  Both shapes are permanent fixtures of every bank shard.
* **No engine defect** — the existing deskew and quality ladder covered
  both, which is itself worth recording: the low-res fix from the same day
  complements them.

## 2026-12-05 — Round 5 pilots: passwords and hidden rows

* **Password-protected invoices** (2 documents): the same readable invoice
  behind the corpus's known password.  The harness never types a password —
  a human does, in the app — so the honest truth is the bank corpus's:
  **held for review** until the password is supplied, and that is exactly
  what the engine did.  The first cut of the fixture expected a processed
  invoice and was corrected after triage (the app-level password flow is
  covered by `test_outcomes.py` / `test_stage4_*` with
  `set_file_password`).  No engine defect.
* **Hidden Excel rows** (2 documents): a Zoho export with two data rows
  hidden, not deleted.  Hidden rows are real money, so the truth includes
  them — and the engine read them: **60/60 across both pilot shards**.
  No silent data loss.  No engine defect.
* **Verification:** fresh shards `shard-000204` (invoices) and
  `shard-000205` (books) graded end to end; both folded into the baseline
  (**15,563 documents, 100.00%**).

## 2026-12-05 — cross-format consistency: one ledger, five renderings, 14/14

* **What was tested (the blueprint's section-4 design, now real):** eight
  purchase invoices from one ledger were rendered as text PDFs, scanned PDF
  twins (OCR), Tally XML vouchers, a SAP purchase-register CSV and a
  GSTR-2B JSON.  Every rendering's ground truth is computed from the ledger
  itself — never from another rendering, never from the engine.
* **Result:** the engine read the same facts from every format — **14/14
  pass**, folded into the cumulative baseline (now 14,243 documents,
  100.00%).  The scanned twins agree with their text-PDF twins to the
  paisa, and Tally agrees with GSTR-2B agrees with SAP agrees with PDFs.
* **One fixture lesson, not an engine defect:** the first cut of the SAP
  register omitted the Company Code column, and the classifier correctly
  refused to call a bare header-CSV an SAP export (any ledger CSV could look
  like that).  Real SAP exports always carry it; the fixture was corrected
  and the file then classified and parsed exactly like the ledger says.
* **Verification:** `build_cross_format` in `build_corpus.py` (the ledger
  generator, added for this round and part of the pending review); fresh
  round-4 corpus + cross-format scenario graded end to end.

## 2026-12-05 — Round 4 triage: two disagreements, both fixture errors

* **Context:** the round-4 format-adversary corpus (629 documents: damaged
  and password-protected PDFs, broken containers, junk formats, awkward
  names, mixed folders) first graded 627/629. Both mismatches were triaged
  against the engine's actual behaviour before anything was changed.
* **`unknown_bank_document.pdf` — the fixture lied about its own content.**
  The file is a byte-copy of a source invoice with 8 line items; the junk
  manifest claimed 1.  The engine extracted the same 8 items it extracts
  from the source invoice (which passes its own grade).  Verdict: fixture
  corrected to 8.  **No engine defect.**
* **`attendance.xls` — the fixture expected retired behaviour.**  It
  expected the engine to refuse the whole selection over one legacy .xls;
  the engine now stores what it cannot classify and reports it in the file
  review, so nothing is dropped silently and one odd file no longer blocks
  others.  Verdict: the designed behaviour is better than the old one;
  fixture corrected to "stored and reported as unclassified".  **No engine
  defect.**
* **Verification:** the round-4 corpus was regenerated from its seed with
  the corrected ground truth and re-graded fresh: **629/629 pass** (13.1
  minutes, ~2.9 documents/minute including the OCR and 200-folder mixed
  batch).  Baseline folded: 14,229 documents, 100.00%.

## 2026-12-05 — unequal CGST/SGST halves passed every arithmetic check

* **Bug discovered (Phase 2 adversarial pilot, 00:50 IST):** an intra-state
  invoice whose CGST and SGST halves are both wrong — but wrong in opposite
  directions, so their sum still equals the printed total tax — was accepted
  with no defect flag.  Every existing check (taxable_plus_tax,
  line_items_total, line_items_taxable, line_items_tax, tax_components) is a
  sum check, and all five sums were correct.
* **Root cause:** `_checks` in the invoice parser never compared the two
  halves to each other, although an intra-state supply at a single rate must
  split its tax equally.
* **Code change:** `_checks` now runs a `tax_halves` comparison (CGST vs
  SGST, ₹1.00 tolerance like every other check) whenever both halves are
  present; a mismatch raises `invoice_math` like the other checks.
  Inter-state invoices (IGST only) and zero-tax reverse-charge invoices are
  untouched.
* **Regression test:** `test_invoice_general.py` —
  `test_unequal_tax_halves_are_flagged_even_when_the_sum_is_right` (fails
  before the fix: all five sums "ok", no flag) and
  `test_equal_tax_halves_stay_unflagged` (guards against false positives).
* **Before/after accuracy:** fresh 60-document adversarial invoice shard
  through the real application: **58/60 pass before the fix** (both
  `Invoice_broken_tax_halves_*.pdf` failed with "missing flags
  ['invoice_math']"), **60/60 pass after**, with the engine raising
  `invoice_math` on exactly those two documents and nothing else.
* **Before/after speed:** not applicable.
* **Verification result:** factory pilot shard `03_FAMILIES/shard-000201`
  graded before and after; full invoice suite 19 passed, 1 skipped.

## 2026-12-05 — possibly-exempt sales were dropped quietly

* **Bug discovered:** a sale row with a taxable value but no stated tax was
  excluded from GSTR-1/3B with a generic reason ("no tax split and no total
  tax amount on the row").  Exempt, nil-rated or reverse-charge supplies —
  exactly the rows a CA must review — left no trace beyond one line in a
  long list.
* **Root cause:** the strict no-guessing contract correctly refuses to put
  such rows in a statutory return, but nothing distinguished "maybe exempt"
  from "data missing a rate".
* **Code change:** `build_gstr_report` now counts these rows separately
  (`maybe_exempt_or_reverse_charge`) and the pack's notes explain why they
  are not in the return.
* **Regression test:** `test_gstr_json.py::GstrExclusionTests::
  test_rows_that_may_be_exempt_or_reverse_charge_are_reported_not_silently_dropped`
  (also keeps the two exclusion reasons distinct).
* **Before/after accuracy:** unchanged by design — the return must not grow a
  guess; the improvement is in what the report *says*.
* **Before/after speed:** not applicable (a dictionary count).
* **Verification result:** full `test_gstr_json.py` 27 passed. Commit `7153905`.

## 2026-12-04 — pack styling re-hashed every cell's style objects

* **Bug discovered:** not a correctness bug — a large books pack spent most of
  its write time re-hashing Font/Border/Alignment objects into openpyxl's
  per-workbook indexes, once per cell.
* **Root cause:** `style_body` assigned style *objects* cell by cell; each
  assignment walks openpyxl's style lists.
* **Code change:** `style_body` captures five style-array templates from the
  original styling loop on a scratch row and copies openpyxl's internal style
  array per cell, carrying over every property the slow loop left alone
  (number format on right/wrap/body columns, fills, quote prefixes) and
  keeping bold fonts.
* **Regression test:** existing `test_pack_style.py` (37 tests) plus a
  cell-by-cell A/B pack comparison (values, number formats, fonts, borders,
  alignment, fills, widths, heights) — identical apart from the timestamp.
* **Before/after accuracy:** identical output (see above).
* **Before/after speed:** same books shard, same load: 368.9 s → 339.8 s
  (~8%).  The profiler had claimed pack styling was ~160 s of the shard; the
  wall-clock pair proved that was tracing distortion (~35 s real).  Lesson
  recorded in `docs/PERF-NOTES-2026-12-03.md`: rank hotspots by an A/B
  wall-clock pair, never by a profiler share.
* **Verification result:** equality check + tests; commit `41fa7f0`.

## 2026-12-04 — PDF extractions read twice for every document

* **Bug discovered:** classification reads a file, then the parser reads the
  same file again moments later; the extraction cache held only 4 results,
  so in a 20-file folder file 1 was evicted before the parse pass arrived —
  36 extractions for 18 PDFs, every engine run twice.
* **Root cause:** cache sized for a file pair, not a folder.
* **Code change:** cache holds 32 results with a 32 MB estimated-byte
  ceiling (right-sized again the same day for a 7 GB shared machine; the
  first cut of 256 entries / 64 MB undercounted dataclass memory).
* **Regression test:** `test_pdf_cache.py` (3 tests: folder-sized reuse,
  changed-file invalidation, ceiling bounds).
* **Before/after accuracy:** unchanged (same extractions).
* **Before/after speed:** 115.1 s → 104.9 s on the same 20 bank documents.
* **Verification result:** commits `8e6e8a4`, `dcef228`.

## 2026-12-04 — bank statements printed newest-first parsed backwards

* **Bug discovered:** statements whose printed running balances only support
  newest-first reading produced invented rows and swapped debit/credit.
* **Root cause:** the row reader assumed one physical order.
* **Code change:** rows are read in whichever direction the balances
  support, always written oldest-first, and the reorder is named on the
  balance-check cover.  Dr/Cr markers next to an amount are used as
  direction evidence and stripped from the narration.
* **Regression test:** `test_newest_first_statement.py` (13 tests),
  `test_annotated_direction.py` (14 tests).
* **Before/after accuracy:** bank shards before the fix could fail
  balance/totals assertions; after the fix the first 8,000+ bank documents
  graded 100% — no per-shard number existed before, so no honest pair.
* **Before/after speed:** not applicable.
* **Verification result:** full suite green; commit `278b943`.

## 2026-12-04 — the "is OCR available?" probe built the OCR engine

* **Bug discovered:** asking whether OCR was possible constructed the
  RapidOCR engine (models loaded, ~10 s) even when no document needed OCR.
* **Root cause:** the probe was not an existence check.
* **Code change:** the probe is a module lookup and never builds the engine.
* **Regression test:** `test_ocr_probe.py` — the probe must not call the
  engine builder, and must answer the same twice.
* **Before/after speed:** 14 s of a profiled 84 s books-only run removed.
* **Verification result:** commit `a6a0509`.

## 2026-12-04 — a full disk recorded every queued shard as failed

* **Bug discovered:** near the disk reserve, multi-worker generation
  recorded each remaining shard as an individual failure and kept grinding.
* **Root cause:** the worker caught every exception; disk-full is not one
  shard's fault.
* **Code change:** a space error is a stop signal: the pool terminates and
  the reason prints once; no shard is recorded.
* **Regression test:** `test_docfactory.py::test_a_worker_that_runs_out_of_disk_asks_the_pool_to_stop`.
* **Verification result:** commit `8e86a9c`.

## 2026-12-04 — the folder inventory kept the wrong copy and merged different documents

* **Bug discovered:** the canonical-copy chooser preferred whatever name
  sorted last (`Copy of statement.pdf` could win), an unreadable file could
  win over a readable one, text-similarity could merge two statements whose
  printed amounts differ, and identical unreadable files were reported as
  one duplicate of the other.
* **Root cause:** no tests existed for the inventory at all.
* **Code change:** keep a readable copy, then better text, then a plain
  short name; the similarity merge now requires the same set of printed
  amounts; identical unreadable files stay listed as unreadable.
* **Regression test:** `test_canonical.py` (12 new tests).
* **Verification result:** commit `ba6b512`.

## 2026-12-04 — one slow shard killed the whole grading batch

* **Bug discovered:** a shard missing its timeout raised out of the worker
  thread; every queued shard after it was skipped and the batch exited with
  a traceback (a 20-shard batch lost its last 15).
* **Root cause:** the timeout was not handled inside the worker.
* **Code change:** the subprocess is managed directly; on timeout the whole
  process tree is killed (`taskkill /T`), the shard reports exit 124 with no
  result written, and the batch continues.  Any other worker exception is
  reported the same way.
* **Regression test:** `test_grade_parallel.py` (4 tests, including orphan
  cleanup).
* **Verification result:** commit `2707955`.

## 2026-12-04 — memory thrashing: 8 generation workers + grading + tests

* **Bug discovered:** four hours were lost to swapping: 15–30 s shards took
  14,312 s and grading slowed from ~4 to ~90 min per shard.
* **Root cause:** free RAM fell to ~0.2 GB on a 7.3 GB machine.
* **Code change:** none in code — a standing operational rule (4 generation
  workers whenever grading or tests share the machine; 8 only when alone)
  and a smaller extraction cache.
* **Regression test:** the cache ceiling test (`test_pdf_cache.py`).
* **Before/after speed:** 14,312 s → seconds per shard after the restart.
* **Verification result:** recorded in `docs/PERF-NOTES-2026-12-03.md`.

## Open items being tracked

* **M-2 (updater signing)** — needs a signing-key decision from the product
  owner; nothing else in the 3 Dec security review is open.
* **pdfplumber table finding** — still the largest real cost in books shards
  (per the corrected 4 Dec profile); needs the same A/B + equality discipline.

## 2026-12-05 — SAP header-alias matching walked the whole alias list

* **Bug discovered:** not a correctness bug — `_segment_header_tokens` and
  `field_for_header` scanned every field alias per header token; the profiler
  attributed ~62 s of a 717 s books-shard run to these two functions.
* **Root cause:** linear scans where the match is decided by the header's
  first (or last) word.
* **Code change:** both scans are now indexed by the decisive word — the
  tokeniser looks up aliases by first token, and `field_for_header` looks up
  aliases that are whole-word prefixes or suffixes of the header, visiting
  candidates in the original order.
* **Regression test:** existing SAP parser suite (34 tests) + an exhaustive
  function-level equivalence check: 1,263 header variants (every alias with
  realistic decorations and edge cases), 0 mismatches against the previous
  implementation.
* **Before/after accuracy:** the same 60-document SAP shard graded before
  and after: 60/60 pass both ways, **0 field differences** across all
  result rows.
* **Before/after speed:** wall-clock A/B on the same shard, same load:
  **80.1 s / 79.0 s (old) vs 69.4 s / 68.2 s (new)** — about 13% faster.
* **Verification result:** commit `7c3d3cd`; A/B completed 00:58 IST 5 Dec
  (the earlier "NOT VERIFIED" marker is now discharged).
* **Family-level field accuracy** — grade CSVs carry per-file rows/kinds/
  totals/balance evidence; family coverage is banks-heavy so far.  Fresh
  diverse-family shards are generated into the factory's `03_FAMILIES` root
  and graded to widen the base before claiming per-family numbers beyond
  what the baseline shows.
