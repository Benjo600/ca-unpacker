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
