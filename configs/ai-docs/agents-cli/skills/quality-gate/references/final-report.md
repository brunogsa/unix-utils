# Final report contents

What `SKILL.md` §7 closes the run with, read at §7 so the list loads fresh after any compaction. Compose it from the ledger `/address-verdicts` returned, not from a second reading of the verdict files.

## Timing, files and measured results

- Every verdict file path this run produced: the merged file, the rendered metrics verdict and judge file (now in `<RUN_DIR>`), the source paths §4.1 moved, and the fallback when it happened.
  - Also any leg that failed to produce a file, and the `test-sdd` leg when §2 resolved no plan.

- **A failed metrics leg reads `metrics: FAIL - leg failed (<reason>)`, never as clean.**

- **Each line of `<RUN_DIR>/leg-failures.md` reads `<leg> run <n>: FAIL (<reason>)`, never as clean.**
  - With no such file it reads `leg failures: none`.

- **A verdict file write that failed reads `verdict file: FAIL (write failed: <reason>)`, with the findings printed to stdout and the run's exit code non-zero, never as clean.**

- Any deferred tooling ask, with its reading: `pessimistic, tooling deferred` or `not measured: no language entry`, each reported as a failing score, never a neutral one.

- Metrics apply outcomes: each `[metrics]` judge finding fixed with its SHA, and each record still open, including rejected exceptions.

- Name the validation inventory and receipt directory. Count executed and
  reused checks by commit, and link every red or unavailable result.

- Report `mutation testing: disabled`.

- Name each deferred integration suite with its final commit, outcome and
  receipt. Report blocked publication with the missing or failing proof.

- Report apply time, TDD batches, units and observed RED and GREEN rounds from
  the apply ledger. Report a missing measurement as unavailable.

- The judge's dismissed-record count with the judge file path, since the merged file omits dismissals: ``awk '/^## /{p=/^## Dismissed records/} p && /^- `/' <judge file> | wc -l``.
  - With no judge file it reads `dismissed: not counted (no judge file)`, never 0.

## Findings

- **Every finding below carries its `quality-gate#N [<lens>] (<file>:<lines>)` reference (`<lens>#N (...)` on the fallback) plus a one-line recap - never a bare id, count, or SHA alone.**

- Applied findings, with commit SHA.

- Count Fix, Skip, INVALID and unresolved findings per severity. Link each
  recorded reason the judge gave for exceeding a soft target.

- Findings the judge ruled Skip, with their `**Standards check**` line - they stay open in the merged file.

- **On a report-only run, every `refactor`, `auto-review`, `metrics` and `scout` finding, under a heading naming them as never judged.**
  - Close it with both ways to work them: tag headings `[AI!]` and run `/address-verdicts`, or re-run as `/quality-gate --auto`.

- Report `judge: not run (no eligible findings)` after a successful empty
  preflight. Report `judge: FAIL (<reason>)` or
  `judge: not run (merge fell back)` when that happened.

- `fix review: disabled` while §6.1's notice stands; once deleted, the fix-review findings, "reported, never applied", or "fix review: clean", and on a failed check `fix review: FAIL (<reason>)`.

- The `test-sdd` `Unplanned tests added by the branch` finding, its tests listed, never dispatched, for the human to mark `[Done]`.

- Findings `/address-verdicts` skipped, with the reason, and findings whose apply failed, with what it needs to retry.

- Findings the fix judge ruled INVALID, each with its why.

- The §6.2 description refresh outcome, one of:
  - `pushed <old SHA>..<new SHA> to <branch>; description written (Reviewed commit: <REVIEWED>, <n> unreviewed commits)`, on the developer's own `--auto` or a confirmed prompt.
  - `description refresh: pending (<reason>)`, for a later stamp already on the description, or an absent PR with no fix commit.

  - `WARNING: <n> fix commits exist only on the local branch; merging the PR now ships without them (<reason>)`.
    - It covers a skill caller's run, a declined prompt, a failed push, or an absent PR.

  - `WARNING: PR #<pr> merged (or closed) at <sha> without these <n> fix commits, which exist only on the local branch; offer: a follow-up PR from the base branch`.
    - It is §7's first line, used when §6.2's re-read finds the PR merged or closed.

  - Why: the developer reads this report and merges, so an outcome that leaves fixes off the PR must say so loudly, never as a neutral "pending".

  - The push and the write publish to the PR with no prompt under `--auto`, so this line is the developer's only record of what reached the PR.

- The statement that unannotated findings are untouched; tagging them `[AI!]` works them via a later `/address-verdicts` run.

## Scout leg

Report the outcome that happened, and every bucket of ids that had members. Read the ids from `<RUN_DIR>/scout-outcomes.md`, never from memory.

- A run outcome, one of:
  - `scout leg: not run (no pending scout)`.
  - `scout leg: not run (no task directory for session <SESSION_ID>)`.
  - `scout leg: not run (no git)`.
  - `scout leg: FAIL (export exited <rc>: <stderr>)`, a failing outcome, never a clean one.
  - `scout leg: merge fell back, no scout task deleted`.
  - `test-sdd: every plan task (no PR entry names <branch>)`.
  - `test-sdd leg: FAIL (task scoping exited <rc>: <stderr>)`, a failing outcome, never a clean one.

- After a merge that passed, each of these that is not empty:
  - The in-goal ids deleted, with the merged verdict path where their findings live.
  - The in-goal ids completed as already fixed, with their evidence, never reported as dropped by the merge.
  - The ids kept because the merge dropped them or they failed the id check, each with its reason.
  - The off-goal ids left in the tasklist for the human, ids only, with no finding text.

## Done marker rules

Read this in §8, with the marker's own line from `SKILL.md`.

- Add `scope=<base>..<head>` when the reviewed commit range is known; otherwise leave it out.

- The line shows in the terminal as one visible line, so print nothing after it: anything after it is outside the run.

- It names this skill, never a leg's: a run ends only at the marker of the skill that owns it.
