# Why autonomous execution stopped — evidence, 14 December 2026

## What the evidence shows

| Question | Evidence | Conclusion |
|---|---|---|
| Did OpenCode exit or crash? | Seven `OpenCode` processes and `opencode-cli` are running, started 00:01; no crash dialog or restart seen. No log directory exists at `%LOCALAPPDATA%\opencode\log`, so there are no logs to contradict this. | No crash evidence. |
| Did the agent finish its turn and stop? | The conversation ends with a normal assistant summary after commit `f73fa52`; no background shell was left running; the working tree is clean apart from the colleague files. | **The agent ended its turn voluntarily.** That is the stop reason. |
| Did the scheduler keep working? | 14:15 and 15:45 reports fired at `14:15:00.007` and `15:45:00.004`, exit 0, and both have `DELIVERY-LOG.jsonl` entries with SHA-256 hashes. | Scheduler and delivery are session-independent and healthy. |
| Are model/API errors or timeouts the cause? | No error output in the session; the last commands succeeded. | Not the cause. |
| Was the continuous instruction followed? | It was followed for several checkpoints (previews, snapshots, batch), then the agent stopped after a checkpoint and explained a capacity limit. | Instruction partially followed; stop was a decision, not a fault. |
| Does a persistent external runner exist? | Automations are shell commands owned by the OpenCode application. They run while the app runs, with no chat session, as the 14:15 and 15:45 runs prove. There is no mechanism here that starts an agent to write code. | Reports are autonomous; code authoring is not. |

## The honest limitation

An automation can run tests, write reports and record checkpoints without a chat
session. It cannot author code, because that needs the agent. In this
environment there is no supported headless agent runner, so unattended
implementation stops when the session ends, no matter what the instructions say.

## What was made durable

- `docs/TASK-QUEUE.json` records the remaining tasks and their status, so a new
  session resumes without repeating finished work.
- The report generator already backfills missed slots, refuses duplicates and
  logs each delivery with a hash. Today's 14:15 and 15:45 reports are proof.
- A one-shot resume automation is scheduled for 20:30 IST to prompt the session
  to continue from the queue. It is **untested** until it fires; if the session
  is closed, its recorded outcome will show that rather than pretending success.

## What would be needed for real unattended execution

1. A headless agent runner that can be started by Windows Task Scheduler, with
   the repository path, the queue file and a hard stop condition.
2. A credential/authorisation story for that runner that does not expose tokens
   on the machine.
3. A review gate so an unattended agent cannot push a failing change.

None of these exists in this environment today. Claiming otherwise would be
false.
