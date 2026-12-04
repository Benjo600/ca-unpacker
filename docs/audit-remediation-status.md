# CA Unpacker security and correctness remediation

This branch layers defensive fixes onto the bulk-import resilience branch. It
does not deploy, migrate any hosted database, or release a Windows installer.

## Included

- Reconcile split invoice amounts and all source evidence on both sides. Keep
  distinct invoices, separate recurring bank records by date/account/currency,
  avoid mixed-currency totals, and check opening and movement before claiming a
  full balance match.
- Check the portal return's declared filing GSTIN and month against the selected
  workspace before retaining its rows. A missing or mismatched identity goes to
  Needs Review, not to reconciliation. Update the client's GSTIN and/or import
  the original return for the correct month. Rebuild existing GST packs and rerun
  affected saved reconciliation reports; existing external Excel copies do not
  update themselves.
- Prevent stale workers from wiping a newly reset workspace or being replaced by
  a second live import. Keep import progress scoped to the viewed client period;
  prevent client ID reuse and fence off ambiguous legacy reconciliation records.
- Roll back a source removal if a remaining-files pack cannot be rebuilt. Journal
  pack restores and coordinate restore with an in-process pack writer; keep
  partial OCR and uncertain files out of accounting results.
- Bound archive budgets earlier, verify duplicate storage before skipping,
  retain only real import capacity after cancellation, and keep document
  intermediates in app-private staging. Redact new crash diagnostics.
- Reject stale account responses, revoke grace on explicit auth rejection,
  isolate password recovery from desktop sign-in, and reset browser views when
  the active identity changes. An authorized operator must configure the staging
  redirect and verify the email flow before rollout.
- Stop automatic public distribution of unsigned installers. Follow
  [verified-installer-release.md](verified-installer-release.md) for release gates.

## Still required before a real-client pilot

- Design and validate a non-destructive migration of local data into
  authentication-scoped vaults on shared Windows profiles. Separating web session
  data and client/period IDs does not isolate two desktop accounts on one Windows
  profile. Do not pilot this scenario using real client data.
- Replace in-place pack generation with immutable, atomically activated generations.
  A restore journal and in-process locking do not protect a rebuild from sudden
  power loss. Validate crash/restart, held Excel files, low disk, and signed
  update/rollback in a clean Windows test environment.
- Define and test deletion/retention for caches, snapshots, historic diagnostics,
  and exported copies. Keep private review metadata out of shared exports.
- Complete native OAuth PKCE/handoff, hosted admin MFA, immutable release
  revision enforcement and publisher provisioning, actual device revocation, and
  transactional usage accounting. Test on isolated staging before changing hosted
  policy.
- For large and malformed inputs, move parsing into isolated, deadline-bound
  workers and validate responsiveness under the supported limits. Not a
  commitment to process 500,000 documents in one import.
