# Leg dispatch details

Read this before preparation and dispatch for headroom, task scoping, and portability.

## Machine headroom before each leg

Before starting each leg, retry or checker run, run `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-machine-headroom.py --wait && <start the leg>`.

- Start nothing while it does not exit 0 (GO); `--wait` blocks with backoff, so re-run it up to 3 consecutive times (30 minutes total), then start the held leg or run.
  - One foreground Bash call is killed at 10 minutes, so a single `--wait` (default 540 seconds) cannot cover the 30 minutes.

  - Still not GO after the 3rd `--wait` call: count the held leg or run as one failed run, so §4 records it.

  - A subagent that waited relays the script's stderr retry lines in its report, and main shows them to the user, because the user cannot see a subagent's Bash output.

  - Why: this runs on the developer's daily-driver machine, and a leg started on a saturated one stalls their work and the run alike.

- A GO covers every leg spawned in the same turn.

- Put in every leg's dispatch: run each heavy command (test runner, type checker, linter, build) under the one `<RUN_DIR>/heavy.lock`.
  - Hold the lock for one command only, as one Bash call per heavy command, in this shape portable to BSD and GNU:

    ```sh
    until mkdir <RUN_DIR>/heavy.lock 2>/dev/null; do sleep 15; done
    trap 'rm -rf <RUN_DIR>/heavy.lock' EXIT
    printf '%s %s ' '<leg label>' $$ > <RUN_DIR>/heavy.lock/owner; date -u +%Y-%m-%dT%H:%M:%SZ >> <RUN_DIR>/heavy.lock/owner
    <cmd> > <out> 2>&1
    ```

  - Why: a headroom GO checks one moment, so parallel legs still overlap their heavy runs; the `trap` frees the lock even when the command fails.

- Put in every leg's dispatch: never remove a lock you did not create, however old it looks; wait for it instead.
  - Only main may clear a lock, and only after `kill -0 <pid>` fails for the PID in its `owner` file.

  - Why: on 2026-11-26 a leg removed a 13-minute-old lock a Jest run still held, and the overlap force-reset the machine.

- Put in every leg's dispatch: after 30 minutes waiting on the lock, report a stall in your return, never steal the lock.
  - Why: main can check the owner's PID and decide, while a stolen lock restarts the overlap the lock exists to prevent.

## Scope the compare-plan-and-tests leg

**Scope the compare-plan-and-tests leg** (plan resolved, no `--tasks`): main runs `git branch --show-current` as its own call, then `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-plan-tasks-for-branch.py <plan> <branch>` with the branch name written literally.
- **Non-empty output** → pass it as the leg's `--tasks`.
- **Empty output, exit 0** → no `--tasks`; §7 reads `compare-plan-and-tests: every plan task (no PR entry names <branch>)`.
- **Non-zero exit** → dispatch no compare-plan-and-tests leg; §7 reads `compare-plan-and-tests leg: FAIL (task scoping exited <rc>: <its stderr>)`, a failing outcome, never a clean one.

## What to tell each leg about writes

The `check-reviewer-writes.sh` hook backs report-only; its terms are in [follow-up review](../../review-comment-fixes/SKILL.md).

Tell each leg the `/tmp` half too: a leg that believes only `verdict_*` is writable skips the `$work_dir` persistence its compaction-resume needs.

## Shell portability

Run only shell commands whose flags exist in both the BSD (macOS) and GNU (Linux) versions, and none that only one OS ships.
- Why: the run must finish and write its verdict on both, and a GNU-only flag such as `date -d` or `readlink -f` fails on macOS.
