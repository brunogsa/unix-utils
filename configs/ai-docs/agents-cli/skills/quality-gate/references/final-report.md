# Final report contents

At §7, build the report from the ledger returned by `/address-verdicts`.

## Timing, files and measured results

- Every verdict file path this run produced: the merged file, the rendered metrics verdict and judge file (now in `<RUN_DIR>`), the source paths §4.1 moved, and the fallback when it happened.
  - Also any leg that failed to produce a file, and the `compare-plan-and-tests` leg when §2 resolved no plan.

- **A failed metrics leg reads `metrics: FAIL - leg failed (<reason>)`, never as clean.**

- **Each line of `<RUN_DIR>/leg-failures.md` reads `<leg> run <n>: FAIL (<reason>)`, never as clean.**
  - With no such file it reads `leg failures: none`.

- **A verdict file write that failed reads `verdict file: FAIL (write failed: <reason>)`, with the findings printed to stdout and the run's exit code non-zero, never as clean.**

- Any deferred tooling ask, with its reading: `pessimistic, tooling deferred` or `not measured: no language entry`, each reported as a failing score, never a neutral one.

- Metrics apply outcomes: each `[metrics]` judge finding fixed with its SHA, and each record still open, including rejected exceptions.

- Name the validation inventory and receipt directory. Count executed and
  reused checks by commit, and link every red or unavailable result.

- Report mutation from the metrics JSON's `mutation_estimates`: each file that ran, and each `mutation: not run, estimate N min` record as a failing finding with its test time and mutant count.

- Name each deferred integration suite with its final commit, outcome and
  receipt. Report blocked publication with the missing or failing proof.

- Report `Publication gate: clear` or `Publication gate: held (<reason>)`, with each failing finding or proof linked and the final local SHA when available.

- Report apply time, TDD batches, units and observed RED and GREEN rounds from
  the apply ledger. Report a missing measurement as unavailable.

- Count the judge's dismissed records and link its file. If absent, print `dismissed: not counted (no judge file)`.

- Report the full PR file count or its unavailability reason, including on re-review. Report local source metrics and omissions. Colleague PRs report static performance and coupling, with numeric measurement unavailable.

## Findings

- **Every finding below carries its `quality-gate#N [<lens>] (<file>:<lines>)` reference (`<lens>#N (...)` on the fallback) plus a one-line recap - never a bare id, count, or SHA alone.**

- Applied findings, with commit SHA.

- Count applied, skipped, invalid and unresolved findings per severity. Link the triage judge's reasons for exceeding a soft target.

- On report-only runs, list findings outside the planned-test route under `Not judged`.

  To act on them, mark `[AI!]` and run `/address-verdicts`, or re-run `/quality-gate --auto`.

- Report `judge: not run (no eligible findings)` after a successful empty
  preflight. Report `judge: FAIL (<reason>)` or
  `judge: not run (merge fell back)` when that happened.

- Report the apply ledger's `Fix verification` status and original or corrective SHAs with their evidence. If nothing landed, report `fix verification: not applicable`.

- The `compare-plan-and-tests` `Unplanned tests added by the branch` finding, its tests listed, never dispatched, for the human to mark `[Done]`.

- Findings `/address-verdicts` skipped, with the reason, and findings whose apply failed, with what it needs to retry.

- Findings ruled invalid, each with its reason and evidence.

- The Important intent finding when raised, with the unavailable sources and errors or the missing statement of intent.

- The §6.2 description refresh outcome, one of:
  - `pushed <old SHA>..<new SHA> to <branch>; description written (completed review: <REVIEWED>)`, after publication succeeds.

  - `description refresh: pending (<reason>)` if held with no local-only fix commits. Name the reason, including when an unattended report-only run leaves it pending.

  - `WARNING: <n> fix commits exist only on the local branch; merging the PR now ships without them (<reason>)`.
    - Reasons include a skill caller's run, an unattended report-only run, a declined prompt, a failed push, or an absent PR.

  - `WARNING: PR #<pr> merged (or closed) at <sha> without these <n> fix commits, which exist only on the local branch; offer: a follow-up PR from the base branch`.
    - It is §7's first line, used when §6.2's re-read finds the PR merged or closed.

  - Why: the developer reads this report and merges, so an outcome that leaves fixes off the PR must say so loudly, never as a neutral "pending".

  - The developer's own `--auto` on an auto-solve run authorizes publication, so this line records what reached the PR.

- The statement that unannotated findings are untouched; tagging them `[AI!]` works them via a later `/address-verdicts` run.

## Scout leg

Report the outcome that happened, and every bucket of ids that had members. Read the ids from `<RUN_DIR>/scout-outcomes.md`, never from memory.

- A run outcome, one of:
  - `scout leg: not run (no pending scout)`.
  - `scout leg: not run (no tasklist for session <SESSION_ID>)`.
  - `scout leg: FAIL (export exited <rc>: <stderr>)`, a failing outcome, never a clean one.
  - `scout leg: merge fell back, no scout task deleted`.
  - `compare-plan-and-tests: every plan task (no PR entry names <branch>)`.
  - `compare-plan-and-tests leg: FAIL (task scoping exited <rc>: <stderr>)`, a failing outcome, never a clean one.

- After a merge that passed, each of these that is not empty:
  - The in-goal ids deleted, with the merged verdict path where their findings live.
  - The in-goal ids completed as already fixed, with their evidence, never reported as dropped by the merge.
  - The ids kept because the merge dropped them or they failed the id check, each with its reason.
  - The off-goal ids left in the tasklist for the human, ids only, with no finding text.

- List TaskList IDs for new Scouts from triage, apply, fix review or correction. Their details live on the TaskList.

## Done marker rules

Read this in §8, with the marker's own line from `SKILL.md`.

- Add `scope=<base>..<head>` when the reviewed commit range is known; otherwise leave it out.

- The line shows in the terminal as one visible line, so print nothing after it: anything after it is outside the run.

- It names this skill, never a leg's: a run ends only at the marker of the skill that owns it.
