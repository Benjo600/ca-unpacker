# Parser isolation — Phase 3 audit and implementation

Reviewed and extended 14 December 2026 on `darshan-branch`, base commit
`b54c816`. Read-only audit first, then one implementation: per-document process
isolation.

## 1. What the audit found

| Area | Before Phase 3 |
|---|---|
| Execution model | Every format except OCR parsed **inside the desktop process**, in the same memory and with the same credentials as the app |
| Time bounds | Cooperative deadline (`parse_budget.py`): checked between pages and rows. A parser stuck inside one call is not interrupted |
| Memory bounds | None per file; the whole import shares the app's address space |
| Archive handling | Bounded before extraction: entry count, per-member size, total expanded size, header size, Windows-safe names, fresh temp folder per run (`archives.py`) |
| PDF pages | Capped at 500 pages; reading is bounded |
| OCR | Already a subprocess with a 45-second timeout (`ocr.py`) |
| XML | Entity expansion refused; bounded reads for Tally and GSTR |
| Spreadsheets | Read as data by openpyxl; macros are not executed. Formula **output** is escaped (`pack/style.py`) |
| Paths | Archive members sanitised; storage keys resolved through the library, never joined from document text |
| Temp files | Import intermediates in app-private staging; archive work folders are per-run and created by the app |
| Cancellation | Cooperative, checked at the same points as the deadline |

## 2. What was implemented

`apps/engine/parse_worker.py` + `apps/engine/parse_sandbox.py`:

- **One document, one process.** Every parse now runs in a child process with a
  request file and a result file; the parent never executes parser code on the
  document. A crash, a hang or a corrupt result is one failed document, not a
  failed import.
- **Wall-clock limit.** 180 s default; the parent kills the child and the file
  goes to review with a plain sentence.
- **Memory cap.** On Windows the child is placed in a job object with a process
  memory limit (1.5 GB default) and kill-on-close, so an abandoned worker dies
  with the app.
- **Result cap.** 32 MB. An oversized result is refused rather than written to
  the database.
- **Private working directory.** A fresh `caunpacker-parse-*` folder is the
  child's working directory and TEMP, and is deleted afterwards.
- **Environment whitelist.** The child receives Windows basics and
  `LOCALAPPDATA`; no auth URL, token, Supabase key, API secret or arbitrary
  `CA_UNPACKER_*` variable. A test asserts this.
- **Installed builds.** The app re-executes its own executable with
  `--parse-worker`, handled in `frozen_entry.py` before any window code runs, so
  isolation also works where no Python interpreter is installed.
- **Default.** Always on in installed builds; opt-in for source runs
  (`CA_UNPACKER_ISOLATE_PARSERS=1`), so development stays fast while tests drive
  the real path.

Wiring: `pipeline._dispatch_stored` routes through the sandbox and converts a
sandbox refusal into the existing per-file parse error, so the review queue,
outcomes and Excel packs behave as before.

## 3. Evidence

- `apps/engine/tests/test_parse_sandbox.py` (16 tests): a real invoice parses to
  byte-identical rows and metadata in the child and in-process; a hanging child
  is killed inside the limit; a crash becomes a safe sentence with no absolute
  path; an oversized result is refused; a missing file is refused before a
  worker starts; the temp folder is removed; the child environment carries no
  secrets; the pipeline passes kind, filename and password and honours the
  refusal.
- The same bank and pack suites pass with isolation forced on (23 and 5 tests),
  with the expected extra process time.
- The installed executable was rebuilt from this tree and started as
  `CAUnpacker.exe --parse-worker <request> <result>`; it parsed a real invoice
  with no Python interpreter involved.
- Full regression suite: **1,936 passed, 0 failed, 10 skipped, 252 subtests**.

## 4. Unresolved risks (stated, not hidden)

1. **Same user, same files.** The child can read anything the Windows user can
   read. This contains malformed input and parser crashes; it is not an
   operating-system sandbox and not a tenant boundary.
2. **No per-file CPU quota.** The limit is wall-clock; a child that spins still
   consumes a core until the deadline.
3. **Windows memory cap is best effort.** If the job object cannot be created,
   the parse still runs with the time and result limits only.
4. **Password crosses to the child** in its private request file, which is
   deleted afterwards; it never appears in argv, logs or the result.
5. **Cooperative cancellation inside a call** is still limited; the deadline now
   has a hard backstop at process level.
6. **Macros** remain unexecuted by design, but embedded objects and unusual
   spreadsheet features are read by openpyxl/AnyDoc and should be exercised with
   a hostile corpus before a pilot.
