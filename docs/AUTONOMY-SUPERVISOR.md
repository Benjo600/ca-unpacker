# Durable supervisor - status and limits

Implemented `scripts/supervisor.py` with stub-agent tests only. It is **not
enabled** and the real queue has not been run unattended.

## Verified on disposable repositories (7 tests)

- A task is marked done only when the agent exits 0, HEAD changed, and the
  pushed remote equals local HEAD.
- An agent that ends without a commit is re-invoked twice with a continuation
  prompt, then recorded blocked with a backoff time.
- A live lock refuses a second supervisor (one task at a time).
- A timeout kills the whole process tree, including a grandchild.
- A branch other than the queue branch is refused and logged.
- A corrupt queue is set aside as `.corrupt-<timestamp>`, not crashed on.
- A stale `running` record with a dead PID is recovered and the task processed.

## Not yet verified

- Windows Task Scheduler registration and survival across a real reboot
  (`scripts/install_supervisor_task.ps1` is prepared, not executed).
- A real agent run through the supervisor (the earlier one-task runner run is
  the only real-agent evidence, and it ended without a commit).
- Reporting stays independent: scheduled shell reports already work; the
  supervisor writes only queue and state records.

## Known limits

- Retries are bounded (default 3 outer attempts, 3 in-attempt runs).
- Sensitive task ids are refused, but the list is a constant, not a policy file.
- A hung Windows process outside the agent tree (e.g. a detached service) would
  not be killed.
- The supervisor does not merge main; branch reconciliation stays a human task.

## Activation attempt, 15 Dec 2026

- Windows Task Scheduler registration failed with Access denied: creating a
  scheduled task needs elevation this session does not have.
- A user-level Startup entry was installed instead (docs/supervisor-startup.cmd).
- A controlled real-agent run through the supervisor succeeded: the agent
  created notes/hello.txt, committed 9c5dc07 and pushed to a disposable remote.
- Enabling the real queue exposed a defect: the file lock was check-then-create,
  so two wrappers could start two supervisors and two agents on the same task.
  Both were stopped within seconds; no application code was changed and the
  queue was restored to pending.
- Fixed: the lock is now created atomically with O_EXCL, and agent command
  quoting no longer breaks Windows paths. Seven supervisor tests pass.
- Unattended execution is therefore NOT enabled. The next activation must be
  watched, with exactly one startup wrapper, before the queue is left alone.

