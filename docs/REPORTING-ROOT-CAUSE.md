# Missed reports — root cause and repair, 14 December 2026

Evidence is from the automation list, the report folder and the delivery log,
read at 12:00–12:10 IST on 14 December.

## What happened

| Expected | Actual evidence | Verdict |
|---|---|---|
| 10:45 report | Automation fired at `2026-12-14T10:45:00.011+05:30`, outcome `fired`, run count 6, exit code 0; file `scheduled-morning-20261214-1045.md`, 5,049 bytes, written 10:45:18 | Scheduler and generator worked. **Delivery failed.** |
| 12:00 report | No automation exists for 12:00. The midday job was `30 12 * * *` (12:30 IST), and at 12:00 it had not been due | **Never scheduled** at 12:00. |
| Report content | Morning report measured the paused synthetic-document corpus (1,213,400 documents, grading backlog), not the security programme | **Wrong generator** for the current work. |

## Which component failed

1. **Delivery mechanism — failed.** Every scheduled job is a plain shell command
   that writes a Markdown file. There was no message, notification or delivery
   record, so a successfully generated report never reached the person. No
   `DELIVERY-LOG` existed to prove otherwise.
2. **Scheduler — worked, but bounded.** Jobs run only while the OpenCode
   application is running. Older jobs show `late` outcomes, which is catch-up
   after the app was closed. Closing the chat session alone does not stop them;
   closing the application does.
3. **Report generator — wrong subject.** It reported the paused synthetic corpus
   instead of the cybersecurity phases, so even a delivered report would have
   been misleading.
4. **Configuration — one slot missing.** Midday was 12:30, not 12:00.

## Repair

- `scheduled_report.py` rewritten: it reports repository state, latest commits,
  phase status, tests quoted from `docs/VERIFICATION-LOG.md`, and open items. It
  never invents a test number.
- **Delivery is now recorded**: every report gets a JSON line in
  `DELIVERY-LOG.jsonl` with time, slot, file name and SHA-256, plus a copy in
  `LATEST.md`.
- **Missed slots are recorded as missed**, never fabricated: a short `-MISSED`
  file explains that nothing was generated at the time.
- **Duplicate prevention**: a second run for the same slot and day refuses and
  says which file was already delivered. `--force` exists for deliberate reruns.
- **IST enforced**: scheduled time and generation time are written with
  `+05:30`; slots are 10:45, 12:00, 14:15, 15:45 and 01:00, with 21:00 kept.
- The 12:00 automation was created and the 12:30 one paused (not deleted).

## Test results (14 December, isolated folder)

| Check | Result |
|---|---|
| Full report for a slot | written, hashed, logged |
| Duplicate run for the same day | refused with the existing file name |
| Missing earlier slot | `-MISSED` record created, no invented content |
| IST timestamps | `+0530` in the file and the log |
| Delivery proof | `DELIVERY-LOG.jsonl` line with SHA-256 |
| Midday at 12:00 | real report generated and delivered |

## Limits, stated honestly

The scheduler still needs the OpenCode application to be running. A truly
independent schedule would use Windows Task Scheduler, which is a system change
and was not made. Reports are delivered as files plus a delivery log, not as
chat messages; a chat message needs a live session.
