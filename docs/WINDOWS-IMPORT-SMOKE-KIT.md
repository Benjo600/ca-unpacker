# Synthetic inputs for the Windows import smoke test

Use this kit with a clean Windows test installation and a separate synthetic
firm, never with an existing client library. These are four copies of a single
fictional July 2026 ledger in different formats, plus one unreadable copy.
They measure basic behavior on known inputs, not bank coverage or production
OCR accuracy.

## Generate the kit

From a development checkout with `requirements-dev.txt` installed:

```powershell
python scripts/build_windows_import_smoke_kit.py windows-import-fixtures
```

Choose a new folder name. The generator refuses to overwrite an existing
folder. Copy only the five generated files to the test VM. Python and the
generator are not needed on the machine running the installed app.

## Test the installed app

1. Import one of **01, 02, 03 or 04** at a time. Use a fresh dummy client for
   each July 2026 run so repeats of the same statement cannot affect totals.
2. The app should prompt for the password on **02** (searchable PDF) and
   **03** (scan-only PDF). Check they don't yield transactions before they are
   unlocked. The password for both is `synthetic-test-password`.
3. Open the original from a reviewed row and confirm it points to page 1 of
   the correct file. Open the generated bank Excel workbook and compare its
   Transactions rows with the table below. A row inferred from a balance gap
   does not count as a correctly read row.
4. Import **05** into the same dummy client as **04**. The unreadable image
   should be flagged for review and must add no transactions. The workbook
   must still show exactly the three verified rows from **04**.

| Date | Debit | Credit | Closing balance after row |
| --- | ---: | ---: | ---: |
| 1 July 2026 | 2,500.00 | 0.00 | 147,500.00 |
| 3 July 2026 | 0.00 | 18,000.00 | 165,500.00 |
| 5 July 2026 | 1,000.00 | 0.00 | 164,500.00 |

Opening **150,000.00** + credits **18,000.00** − debits **3,500.00** =
closing **164,500.00**. Zero may appear blank in a debit or credit cell.
Record the Windows version, signed installer SHA-256 and app version, OCR
engine, per-file outcome, and any discrepancies. Leave Windows acceptance
open until the candidate actually passes on Windows.

Source-tree regression check:
`python -m pytest -q apps/engine/tests/test_windows_import_smoke_kit.py`.
The scan/photo cases require a working local OCR engine. A skip is not a pass.

## Verify ZIP selection via native File Explorer

Use the same VM and a new dummy client for July 2026. In File Explorer, copy
fixture **01** and fixture **05** into a new folder, select both files (not
the enclosing folder), and compress them into one ZIP. Confirm in Explorer
that the archive contains exactly those two entries. Do not use the app's
file picker or a browser-simulated drop for this check.

1. Drag the ZIP from File Explorer onto the installed app's import area.
   The chooser lists exactly two entries, both initially unchecked, and its
   import action is disabled. Press **Esc**. Verify the chooser closes, no
   documents or transactions appear, and no files were charged to the plan
   if isolated staging usage is available.
2. Drag the same ZIP again. Select only **01**, then import. Verify exactly
   one source document appears, that **05** is not listed or flagged, and
   that the original opens from a reviewed row. Export the workbook and
   confirm the three transactions and balances above.
3. Record the candidate version, commit, installer SHA-256, Windows and
   WebView2 versions, and the separate results for cancellation and selected
   import. If a clean VM or native Explorer drag is unavailable, record
   **Not run**. Picker or source-tree results are not a substitute.

## Test preservation across a Windows upgrade

Use a disposable Windows VM and the approved prior and candidate installers.
A signing or hosted staging limitation does not turn a rehearsal into signed
acceptance; record those checks as **Not run**. Never point this at production
or use a real client library. Verify artifact identity using the
[Windows candidate acceptance record](WINDOWS-CANDIDATE-ACCEPTANCE.md) before running
a signed acceptance test. If there is no trustworthy prior installer, record
the upgrade as **Not run**; reinstalling the candidate is not an upgrade.

1. **Prepare the baseline.** Install the prior version, record its installed
   version and installer SHA-256, and use an isolated staging test account
   where hosted sign-in is in scope. Create a synthetic client and import
   only fixture **04**. Open its retained original from the app, export the
   bank workbook, and verify all three rows and the closing balance above.
   Record the displayed source name, page, and totals.
2. **Isolate the retained copy.** Keep the input fixture out of the original
   import location (for example, detach the fixture transfer drive after
   baseline). Confirm the retained original still opens. Close the app
   and snapshot the VM, including its test-user data and local output folder.
3. **Upgrade in place.** Without uninstalling, deleting app data, manually
   copying output back, or re-importing the input, install the reviewed candidate
   over the baseline. Start the app and confirm the installed version changed.
4. **Check preservation.** Reopen the same client and July 2026 period. Confirm
   the same source and page still open without the input drive. Generate a new
   export and verify the three dates, debit and credit amounts, row balances,
   and closing total above. Compare the cells, not binary workbook hashes:
   a fresh export may have a different ID and timestamp. In signed staging,
   also confirm the existing session survives and the approved installed
   version is no longer offered as an update.
5. **Record and recover.** Record baseline/candidate versions and digests,
   whether each item in step 4 passed, and links to synthetic evidence. If the
   upgrade or preservation check fails, stop release approval, save the
   evidence, and restore the pre-upgrade VM snapshot to repeat the rehearsal.
   A VM snapshot restore does not verify the product's rollback workflow.

| Upgrade evidence | Before | After |
| --- | --- | --- |
| Installed version and installer SHA-256 | | |
| July 2026 rows / closing total (expected 3 / 164,500.00) | | |
| Retained source name / page (input location disconnected) | | |
| Existing session and offered version (signed staging only) | | |
