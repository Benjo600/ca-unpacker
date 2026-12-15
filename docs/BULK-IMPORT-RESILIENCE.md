# Bulk import boundaries

The Document Workspace must remain responsive when a folder is bigger than a
single import. Folder discovery and archive expansion run in the existing
background job. Discovery stops on document 401 instead of collecting the
rest of the folder. A directory walk also stops after 12,000 visited entries
or 64 levels, and skips nested links and Windows junctions.

Current per-workspace defaults (not a throughput guarantee):

- Up to 400 documents and 1 GiB in one import.
- Up to 2,000 file records and 2 GiB of original documents in one client period.
- A file above the existing 100 MiB limit gets a file warning.
- An oversized selection is refused before changing the period. Split the work
  into client periods and smaller batches. Do not drag an entire firm's library
  into one period.
- If a selected file moves or a file cannot be classified, other files carry on.
  Look in the file list for the problem. A source that already copied is kept;
  choose its type and retry when appropriate. Cancellation stops between files
  and scan checkpoints, not in the middle of a native parser call.
- When a crash interrupts an import, File Review explains which files were
  not added. Re-add an available original if copying never finished, or use
  the read-only local-copy check where a copy was recorded but not registered.
  That check does not add files, resume a job or record usage. A failed file
  with no registered copy now offers the normal file picker rather than a
  broken preview. Choosing an original starts a new import; it does not
  silently replace or delete the interrupted record.
- Each archive is expanded once per import; the job releases its temporary
  copies even when the import is rejected or cancelled.

A virtual 500,000-entry folder test checks that enumeration stops after 401
entries. For Windows validation, try a large real directory, cancel a running
import, move a queued file during intake, and confirm the other files finish.
Use synthetic documents and observe app responsiveness, RAM, and disk space.
The virtual test does not prove that the app can process 500,000 documents or
remain responsive while a native parser is stalled. A half-million-document
library needs indexed and paginated views, durable resumable queueing, and
isolated parser workers tested on the target Windows hardware.

## Measured real Windows nested-folder run — 2026-12-15

Executed on this Windows machine (Microsoft Windows 11 Home Single Language,
build 26300, 64-bit; AMD Ryzen 5 5600H, 6 cores / 12 logical processors, 7.3 GB
RAM) from the source checkout on commit `a3fd2d4`, with the real filesystem and
the opt-in command:

```powershell
$env:CA_UNPACKER_RUN_BOUNDED_INTAKE = '1'
python -m pytest -q -s apps/engine/tests/test_bulk_resilience.py
```

Result: **11 passed in 576.37 s**. The real nested-folder test created 400
distinct tiny synthetic bank statements in four nested folders and ran normal
intake, copy verification, parsing and pack generation: **268.65 s for 400
files**, all 400 stored and processed with 400 local usage. Dropping the same
folder again took **144.10 s** and reported 400 duplicates, kept their valid
output pack and **0 additional usage**. Adding a physical 401st file made the
whole selection fail before writes (the existing pack and its summary digest
were unchanged and usage stayed at 400); importing that file separately then
added exactly one record and one usage unit (401 total). This is a synthetic
document benchmark on one Windows workstation, not packaged-installer timing,
throughput for large real PDFs, hosted billing or a 500,000-document import.
The separate virtual half-million-entry rejection check passed in the same
run.
