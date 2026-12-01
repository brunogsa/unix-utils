# Leg dispatch details

Read this in §3, before spawning the legs: the machine-headroom wait, the change-coupling, AGENTS.md compliance and verification-evidence legs, and the shell-portability rule.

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

## Change-coupling, compliance and evidence legs

- Run `../code-review-pipeline/scripts/find-change-coupling.py --repo . --base <BASE_REF>` in this session, in parallel with the other legs; it is the change-coupling leg and needs no agent.
  - Each `change-coupling:` line names a file that usually changes with a changed file but is missing here.

  - Its findings are report-only, since a coupling signal is not a code fix.

  - Exit 3 means the repo has no usable git history. Report it as `change-coupling leg: no usable git history`, never as a clean pass.

  - Exit 2, or any exit other than 0 and 3, is a failed leg: report `change-coupling leg: FAIL (<stderr>)`, never as a clean pass.

- `agent(subAgent=code-reviewer, title=AGENTS.md compliance check)` - follows [`agents-md-compliance-leg.md`](../../code-review-pipeline/references/agents-md-compliance-leg.md), with `<RUN_DIR>`, `<BASE_REF>`, and `<REVIEWED>` pushed in.
  - Its findings are judged and applied like the other legs' findings.

- `agent(subAgent=code-reviewer, title=Verification-evidence check)` - follows [`verification-evidence-leg.md`](../../code-review-pipeline/references/verification-evidence-leg.md), with `<RUN_DIR>`, `<BASE_REF>`, the branch name and the risk tier pushed in.
  - Spawn it N times per "Run count by tier", each run its own agent, after the rating.

  - Give all runs the shared inventory and receipt locations. Route baseline
    reproductions and new checker requests through the main executor.

  - Each run writes its own `verification-evidence_<ts>.md` and `evidence-section_<ts>.md`.

  - Its findings are report-only, since a missing run or a red checker is not a code fix.

  - The leg writes its evidence section to `<RUN_DIR>/evidence-section_<ts>.md`, because the `code-reviewer` agent cannot write the CWD.
    - Main waits for all N runs to return, then writes their sections into the CWD `evidence_<branch-slug>.md`, where `<branch-slug>` is the branch name with each `/` turned into `-`.

    - Main writes the runs' sections once, as one write, never one write per run.

    - Main writes only the leg's own sections, naming the commit the leg ran at, replacing them on each review and keeping every other section, such as manual scenarios.

    - A run with `--report-only` that a `/pr-review` caller started writes no evidence file: the evidence stays in the verdict.

- A `[Pre-Existing]` finding from any leg never enters the apply list, whatever the run's auto-solve setting.

## Scope the test-sdd leg

**Scope the test-sdd leg** (plan resolved, no `--tasks`): main runs `git branch --show-current` as its own call, then `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-plan-tasks-for-branch.py <plan> <branch>` with the branch name written literally.
- **Non-empty output** → pass it as the leg's `--tasks`.
- **Empty output, exit 0** → no `--tasks`; §7 reads `test-sdd: every plan task (no PR entry names <branch>)`.
- **Non-zero exit** → dispatch no test-sdd leg; §7 reads `test-sdd leg: FAIL (task scoping exited <rc>: <its stderr>)`, a failing outcome, never a clean one.

## What to tell each leg about writes

The `check-reviewer-writes.sh` hook backs report-only; its terms are in [`code-reviewer-tail-pair.md`](../../code-review-pipeline/references/code-reviewer-tail-pair.md).

Tell each leg the `/tmp` half too: a leg that believes only `verdict_*` is writable skips the `$work_dir` persistence its compaction-resume needs.

## Shell portability

Run only shell commands whose flags exist in both the BSD (macOS) and GNU (Linux) versions, and none that only one OS ships.
- Why: the run must finish and write its verdict on both, and a GNU-only flag such as `date -d` or `readlink -f` fails on macOS.
