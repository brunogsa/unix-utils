# Leg dispatch details

Read this before preparing or assigning reviews. It covers available machine resources, task selection and shell portability.

## Machine headroom before each leg

Before starting each leg, retry or checker run, run `~/unix-utils/configs/agents-cli/scripts/check-machine-headroom.py --wait && <start the leg>`.

- Wait for exit 0 (GO) before starting. `--wait` pauses longer after each failed check. Allow up to 3 consecutive calls over 30 minutes. Start only on GO.
  - One foreground Bash call is killed at 10 minutes, so a single `--wait` (default 540 seconds) cannot cover the 30 minutes.

  - If the third `--wait` call still gives no GO, count the blocked leg or run as one failed run for §4.

  - A subagent that waited includes the script's stderr retry lines in its report. The main agent shows them to the user, who cannot see the subagent's Bash output.

  - Starting a leg on a saturated machine stalls both the run and the developer's work.

- A GO covers every leg spawned in the same turn.

- Tell every leg to run each heavy command (test runner, type checker, linter, build) under the same `<RUN_DIR>/heavy.lock`.
  - Hold the lock for one command only. Use one Bash call per heavy command. This form works on BSD and GNU.

    ```sh
    until mkdir <RUN_DIR>/heavy.lock 2>/dev/null; do sleep 15; done
    trap 'rm -rf <RUN_DIR>/heavy.lock' EXIT
    printf '%s %s ' '<leg label>' $$ > <RUN_DIR>/heavy.lock/owner; date -u +%Y-%m-%dT%H:%M:%SZ >> <RUN_DIR>/heavy.lock/owner
    <cmd> > <out> 2>&1
    ```

  - A headroom check measures one moment. The lock prevents overlap between heavy commands, and `trap` releases it even on failure.

- Tell every leg to wait for locks it did not create. Never remove another leg's lock based on age.
  - Only the main agent may clear a lock, and only after `kill -0 <pid>` fails for the PID in its `owner` file.

  - On 2026-11-26 a leg removed a 13-minute-old lock that Jest still held. The overlapping runs forced a machine reset.

- Tell every leg to report a stall in its return after waiting 30 minutes. Never take over the lock.
  - The main agent can check the owner's PID. Taking over the lock risks running two heavy commands at once.

## Scope the compare-plan-and-tests leg

**Scope the compare-plan-and-tests leg** when you have a plan and no `--tasks`.

The main agent runs `git branch --show-current` separately, then `~/unix-utils/configs/agents-cli/scripts/get-plan-tasks-for-branch.py <plan> <branch>` with the literal branch name.
- **Non-empty output**. Pass it as the leg's `--tasks`.
- **Empty output, exit 0**. Omit `--tasks`. In §7 report `compare-plan-and-tests: every plan task (no PR entry names <branch>)`.
- **Non-zero exit**. Skip the compare-plan-and-tests leg. In §7 report `compare-plan-and-tests leg: FAIL (task scoping exited <rc>: <its stderr>)` and count it as a failure.

## What to tell each leg about writes

The `check-reviewer-writes.py` hook enforces report-only mode. See [follow-up review](../../review-fix-diff/SKILL.md) for the rules.

Tell each leg it can write under `/tmp` as well as to `verdict_*`. Otherwise it may skip saving the `$work_dir` state it needs after compaction.

## Shell portability

Use only commands and flags available on both BSD (macOS) and GNU (Linux).
- The run must finish and write its verdict on both systems. GNU-only flags such as `date -d` or `readlink -f` fail on macOS.
