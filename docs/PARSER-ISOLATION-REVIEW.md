# Parser isolation — review and plan

Reviewed 14 December 2026 on `darshan-branch` @ `34aedc1`. Read-only review; no
parsing behaviour was changed in this phase.

## What exists today

- Every document type except OCR is parsed **inside the desktop process**. A
  hostile or merely enormous PDF, spreadsheet, XML or archive shares the app's
  memory and CPU.
- Input is classified by magic bytes, not extension, so a renamed executable is
  not parsed as a document.
- Archive expansion is bounded: entry count, per-member size, total expanded
  size, header size, and safe Windows names (`apps/engine/archives.py`).
- XML entity expansion is refused for Tally and GST inputs; JSON and XML reads
  are bounded.
- OCR already runs as a **subprocess** with a 45-second timeout and no window
  (`apps/engine/ocr.py`).
- Import work is already fenced by a single-writer library lock and a stale
  worker check, so a second import cannot start over a live one.

## Why it matters here

ANTARDOC ingests documents from outside the firm — supplier invoices, client
statements, downloaded GST returns. A crafted file is a realistic input, not a
hypothetical. Today the worst case is the whole app hanging or dying mid-import,
possibly with a half-written pack. The existing bounded reads and size caps
reduce the chance but do not contain a crash inside a parser.

## Proposed change

Move each parse into a short-lived worker process with hard limits, reusing the
pattern OCR already proves:

| Control | Target |
|---|---|
| Wall clock | Per-file deadline (e.g. 90 s), killed on expiry |
| Memory | Job object / cgroup-style cap per worker; exceed => file fails, app survives |
| Disk | Worker writes only inside its own staging folder |
| Failure unit | One file fails; the batch continues and records a review row |
| Credentials | Worker receives no tokens, no auth files, no library path beyond its input copy |
| Output | Structured result back over a pipe; no shared mutable state |

Rollout: PDF first (largest share, most parser code), then spreadsheets, then
XML/JSON; keep the in-process path behind a flag until the worker path has run
on the Windows acceptance machine for one full regression cycle.

## Tests to add with that change

1. A malformed PDF, CSV, XLSX and XML each fail as a review row; the app stays
   responsive and the batch completes.
2. A decompression-bomb archive is refused by the existing budget before a
   worker starts.
3. A file exceeding the memory cap is killed and does not take the app down.
4. A worker that ignores its deadline is terminated and recorded.
5. Cancelling an import stops workers and leaves no partial pack.
6. An interrupted run (kill the app) resumes without duplicate usage.

## Honest limitation

Worker isolation on Windows is best-effort: a user with administrator rights can
still interfere. The goal is to contain malformed input, not to defend the
machine from its own administrator.
