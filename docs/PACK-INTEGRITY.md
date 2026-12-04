# Pack identity and review

- New exports use a per-library namespace and stable client and period
  identities, even when different display names collapse to the same Windows
  folder name. The same rule applies to removal, reports and reconciliation
  exports. The display names still appear in the desktop app and on cover sheets.
- Existing name-based export folders and snapshots are not changed, adopted, or
  deleted. An older export has no reliable owner marker: rebuilding a period
  from its stored originals is the safe way to create a new verified copy.
- A pending inferred transaction is visible for review, but is excluded from
  Transactions, totals, and both pack and workspace reconciliation. Rejected
  transactions do not appear in the pending sheet. Saving an approval or
  rejection marks the existing current pack as needing a rebuild. Rebuild from
  the workspace to apply the decision. An Excel window already open outside
  the app will not be rewritten until the pack is rebuilt.
- Restoring an earlier pack restores its Excel and saved pack summaries, not
  the current extracted rows in SQLite. Historical packs are labelled, and the
  app hides the live preview and reconciliation drill-down while displaying one.
  Rebuild from source files to return to the current view.
