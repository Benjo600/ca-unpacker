# Pack publication recovery

Exports are staged in a sibling directory on the same volume. The journal
records the exact outputs and generation. The SQLite generation is committed
before the directory is switched. Opening a pack completes any committed
publication or discards uncommitted staging; it does not combine pack generations.
If state is inconsistent or an open Excel file prevents a rename, the app
stops and keeps recoverable copies.

Run synthetic recovery checks on a packaged Windows build, including an open
Excel file, abrupt process exit between renames, low disk space, and a local
disk restart. A process-level test is not proof of durability on every network
or synchronized folder; do not pilot those output destinations yet.
