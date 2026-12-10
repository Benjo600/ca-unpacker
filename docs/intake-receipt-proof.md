# Interrupted intake: local receipt transaction proof

This branch adds a standalone SQLite primitive and an empty additive table.
No desktop, intake-worker, auth, quota, or network sender calls it. Existing
usage accounting and the read-only check are unchanged.

- A future trusted intake caller must bind verified account, organization,
  current UTC month, client, period and verified pending file **during original
  intake**. A reservation is not payable. Legacy abandoned copies have no
  reservation, so the proof refuses to infer or backfill a charge.
- A later, explicitly authorized recovery could verify the exact final managed
  artifact and register the file and activate its original receipt in **one
  SQLite transaction**. The proof never moves, deletes, parses or overwrites an
  artifact. A staging-only file is not sufficient for activation.
- Closing the UTC month, changing account/organization, or finding already
  cataloged identical bytes blocks new activation. Retrying a committed
  operation returns the original ID; acknowledgement does not erase it.

Before enabling any recovery: bind reservation and copy intent together in the
existing intake transaction; design separate guarded staging-to-final
publication; add one sender that verifies account/organization and month on
every replay; reconcile or quarantine legacy/old-month records explicitly;
keep the recovered file out of the aggregate usage recorder; include pending
receipts in quota without double counting; define retention/reset behavior;
and verify the actual signed Windows app plus isolated staging. Tests use fake
documents and forced local subprocess exits, not a hosted billing service.
