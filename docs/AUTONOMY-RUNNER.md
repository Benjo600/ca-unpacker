# Headless agent runner — findings and tested design

Investigated 14 December 2026 on OpenCode v2.0.32. This records what exists, what
was proven, and the limits. It does not claim that unattended coding is enabled
for this repository.

## 1. Does a supported headless mode exist?

Yes. `opencode run` executes one message with no interactive interface:

- `opencode run [message]` — positional message.
- `--auto` — auto-approve permissions that are not explicitly denied.
- `--format json|default`, `--model`, `--agent`, `--session`, `--continue`.
- `--standalone` runs with a private server instead of the background service.
- Credentials come from the existing `opencode auth` configuration; there is no
  separate service identity.

`--prompt` is a flag of the top-level command, **not** of `run`; passing it makes
the CLI print help, which was found and fixed during testing.

## 2. Proof on a disposable task

A throwaway repository with a local bare remote was used. No real repository,
credential or customer data was involved.

| Step | Result |
|---|---|
| Agent run | `opencode run --auto "<task>"` |
| Code change | created `counter.txt` containing `42` |
| Commit | `67a54be add counter.txt` |
| Push | reached the bare remote's `darshan-branch` (`git log` shows it) |
| Other files touched | none; working tree clean |
| Second run through the runner | task recorded `done`, commit and push verified |

A first attempt failed because the runner passed `--prompt`; the CLI printed
help and exited 1. The runner recorded `blocked: agent failed` instead of a false
success — which is the intended behaviour of the verification gate.

## 3. The runner (`scripts/autonomy_runner.py`)

- Reads `docs/TASK-QUEUE.json` and takes exactly one `pending`/`in_progress`
  task.
- Refuses to run on `main` (checked before and after).
- Writes a JSON lock; a stale lock is taken over, a live one is refused.
- Marks the task `in_progress` before starting, then verifies all three of:
  agent exit 0, HEAD changed, and `origin/<branch>` equals local HEAD.
- Only then marks `done` with the commit hash. Otherwise `blocked` with a
  reason (`agent failed`, `no commit`, `not pushed`) and a short log tail.
- Appends one JSON line per run to `<queue>.log`.
- One task per invocation, so a restart resumes from the queue without repeating
  completed work.

## 4. Limits that remain

1. **Same credentials.** The headless run uses the configured OpenCode account.
   It is not a separate, least-privilege service identity.
2. **Application dependency untested.** The proof ran while the OpenCode
   application was running and used the background service. Running after the
   application is closed needs `--standalone` and has not been tested.
3. **No independent review gate.** The runner verifies commit and push, not the
   quality of the change; a human or a second agent review is still needed
   before merging anything beyond `darshan-branch`.
4. **Cost and time.** Each task is a full agent session; the runner has a
   timeout but no budget accounting.
5. **Not enabled for this repository.** The runner has not been pointed at the
   real repository or queue. Doing so requires explicit approval and a watched
   first run.

## 5. Safest available alternative

Until a headless run is demonstrated on this repository with a watched,
disposable task, the supported pattern remains: scheduled shell automations for
reports and tests (proven at 14:15 and 15:45 today) plus a human-triggered agent
session for code changes, resuming from `docs/TASK-QUEUE.json`.
