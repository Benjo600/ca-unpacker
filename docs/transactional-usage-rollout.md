# Transactional quota and device writes

Test the migration and the check-quota, record-usage, and heartbeat Edge
Functions together in isolated staging. The starter limit is 100 files per UTC
month. Organization plan updates and usage writes serialize in the database.
The record endpoint accepts the old request shape during rollout, but that
shape is not idempotent. The desktop attaches an operation UUID on new writes.
Do not retry a failed record call using a new UUID for the same operation.

The quota check is advisory, not a reservation. Concurrent imports can already
have used local resources before a usage write is rejected. Offline usage is
not a durable synchronized ledger. Do not claim server-enforced offline limits
or device revocation. Reconcile usage per installation with a durable outbox
and reserve/check usage before jobs in a separate release.

Validate role grants and two concurrent writers in real PostgreSQL; the local
synthetic suite checks the transaction routine and permissions with PGlite.
