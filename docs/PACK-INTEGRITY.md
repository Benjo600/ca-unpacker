# Pack identity and review

- New exports use a per-library namespace and stable client and period
  identities, even when different display names collapse to the same Windows
  folder name. The same rule applies to removal, reports and reconciliation
  exports. The display names still appear in the desktop app and on cover sheets.
- Existing name-based export folders and snapshots are not changed, adopted, or
  deleted. An older export has no reliable owner marker: rebuilding a period
  from its stored originals is the safe way to create a new verified copy.
- Pending inferred transactions are visible only in the app's review queue.
  New client workbooks omit pending and rejected rows from every sheet and
  total. The cover may report the pending count, without any row details.
  Changing an approval marks the current pack for rebuild. If a saved
  reconciliation includes a row whose approval was withdrawn, rerun it before
  exporting. Already-exported files are not automatically rewritten.
- Restoring an earlier pack restores its Excel and saved pack summaries, not
  the current extracted rows in SQLite. Historical packs are labelled, and the
  app hides the live preview and reconciliation drill-down while displaying one.
  Rebuild from source files to return to the current view.
