# Final report contents

At §7, build the report from the ledger returned by `/address-verdicts`.

## Timing, files and measured results

- List every verdict path, including the merged file, the rendered metrics verdict and judge file in `<RUN_DIR>`, the source paths §4.1 moved and any fallback.
  - Name any leg that produced no file. Include `compare-plan-and-tests` if §2 found no plan.

- **A failed metrics leg reads `metrics: FAIL - leg failed (<reason>)`, never as clean.**

- **Each line of `<RUN_DIR>/leg-failures.md` reads `<leg> run <n>: FAIL (<reason>)`, never as clean.**
  - Without that file it reads `leg failures: none`.

- **A verdict file write that failed reads `verdict file: FAIL (write failed: <reason>)`, with the findings printed to stdout and the run's exit code non-zero, never as clean.**

- For each deferred tooling request, report `pessimistic, tooling deferred` or `not measured: no language entry` as a failing score. Never score either as neutral.

- List each `[metrics]` finding from the judge that received a fix, with its commit SHA. List each record still open, including rejected exceptions.

- Name the validation inventory and receipt directory. Count checks run and reused per commit. Link every failed or unavailable result.

- Report each file that ran and its estimated workload from `mutation_estimates`. Separate policy exemptions in `mutation_skip_reason` from budget skips in `mutants_not_run`.
  Budget skips are advisory and leave measurements incomplete. Include reasons, test times and mutant counts when available. Report survivors and tool failures separately.

- Name each deferred integration suite with its final commit, outcome and receipt. Report blocked publication with the missing or failing proof.

- Report `Publication gate: clear` or `Publication gate: held (<reason>)`, with each failing finding or proof linked and the final local SHA when available.

- Use the apply ledger to report time spent applying fixes, TDD batches, units and observed RED and GREEN rounds. Mark missing measurements as unavailable.

- Count the judge's dismissed records and link its file. If absent, print `dismissed: not counted (no judge file)`.

- Report the full PR file count or explain why it is unavailable, even on re-review. Report local source metrics and omissions.

  For colleagues' PRs, report static performance and coupling, and mark numeric measurement unavailable.

## Findings

- **Give each finding a one-line recap and its `quality-gate#N [<lens>] (<file>:<lines>)` reference, or `<lens>#N (...)` on fallback. Never give only an ID, count or SHA.**

- Give the commit SHA for each applied finding.

- Count applied, skipped, invalid and unresolved findings per severity. Link the triage judge's reasons for exceeding a soft target.

- On report-only runs, list findings outside the planned-test review under `Not judged`.

  To act on them, mark `[AI!]` and run `/address-verdicts`, or re-run `/quality-gate --auto`.

- If selection succeeds with no candidates, report `judge: not run (no eligible findings)`. For failure or fallback, report `judge: FAIL (<reason>)` or `judge: not run (merge fell back)` as applicable.

- Report the apply ledger's `Fix verification` status and original or corrective SHAs with their evidence. If nothing landed, report `fix verification: not applicable`.

- List the tests in the `compare-plan-and-tests` finding `Unplanned tests added by the branch`. Never dispatch it. Only the human can mark it `[Done]`.

- Explain each `/address-verdicts` skip and what each failed fix needs for a retry.

- Give the reason and evidence for each finding ruled invalid.

- If the review raised an Important intent finding, include it with the unavailable sources and errors or the missing statement of intent.

- Report the §6.2 description refresh using the applicable outcome below.
  - `pushed <old SHA>..<new SHA> to <branch>; description written (completed review: <REVIEWED>)`, after publication succeeds.

  - `description refresh: pending (<reason>)` if held with no local-only fix commits. Name the reason, including when an unattended report-only run leaves it pending.

  - `WARNING: <n> fix commits exist only on the local branch; merging the PR now ships without them (<reason>)`.
    - Reasons include a skill caller's run, an unattended report-only run, a declined prompt, a failed push, or an absent PR.

  - `WARNING: PR #<pr> merged (or closed) at <sha> without these <n> fix commits, which exist only on the local branch; offer: a follow-up PR from the base branch`.
    - It is §7's first line, used when §6.2's re-read finds the PR merged or closed.

  - The developer uses this report to decide whether to merge. A neutral "pending" can hide fixes missing from the PR.

  - The developer's own `--auto` on an auto-solve run authorizes publication, so this line records what reached the PR.

- State that unannotated findings remain untouched. A later `/address-verdicts` run handles any you tag `[AI!]`.

## Scout leg

Report the run outcome and each nonempty group of IDs. Read IDs from `<RUN_DIR>/scout-outcomes.md` each time.

- Use the applicable run outcome below.
  - `scout leg: not run (no pending scout)`.
  - `scout leg: not run (no tasklist for session <SESSION_ID>)`.
  - `scout leg: FAIL (export exited <rc>: <stderr>)`, a failing outcome, never a clean one.
  - `scout leg: merge fell back, no scout task deleted`.
  - `compare-plan-and-tests: every plan task (no PR entry names <branch>)`.
  - `compare-plan-and-tests leg: FAIL (task scoping exited <rc>: <stderr>)`, a failing outcome, never a clean one.

- After a successful merge, report each nonempty group below.
  - List deleted in-goal IDs with the merged verdict path where their findings appear.
  - List in-goal IDs completed as already fixed, with their evidence. Never report them as dropped by the merge.
  - List IDs kept because the merge dropped them or they failed the ID check. Give each reason.
  - For off-goal items left in the tasklist for the human, list only IDs. Omit the finding text.

- List TaskList IDs for new Scouts from triage, application, fix review or correction. Keep the details in the TaskList.
