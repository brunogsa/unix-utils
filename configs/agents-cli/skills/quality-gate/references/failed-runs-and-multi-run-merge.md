# Failed leg runs and the multi-run merge

Read this in §4 when a leg run fails or never returns, and in §4.1 when N is above 1 or a leg has no finished run.

## A failed leg run

- Count one failed run for an error, a usage or API rate limit, the subagent turn cap or 30 minutes without output.
  - Retry only that run, once.
    - Repeating finished legs spends time and tokens on findings already available.

  - Start [confirmation](confirmation-pass.md) as soon as a retry succeeds. Preserve its original run number. Count that run once.

- For repeated legs (the four code-review skills, `refactor-check`, `proof-review`), merge only completed runs if the retry also fails. Count only those runs in `found by <m> of <N> runs`.
  - Write the failed leg, its run number and why it failed into `<RUN_DIR>/leg-failures.md`, one line each.
    - The human needs to know which run was lost because the count omits its findings.

  - Every other leg that repeats still merges over all N runs.

- If a leg has no completed run after its retry, raise an Important finding naming the leg and stating that its checks went unreviewed.
  - This also applies at N=1 when a repeated leg's only run and its retry both fail.
    - The leg's checks never ran. Without this finding the verdict would look as if they passed.

  - Keep the other legs' findings. Merge completed runs with successful [confirmation](confirmation-pass.md). Exclude every failed confirmation from the merge.

  - Even a successful merge leaves the review [incomplete](../SKILL.md#41-merge-the-legs-files-into-one-verdict) while required evidence is missing.

## Merge rules for several runs

When N exceeds 1, use each completed run's verdict as a source. Count explicit no-findings verdicts in the denominator. Exclude confirmation attempts and failed runs. Give the merge agent the following rules.
- Match findings across runs of the same leg by defect. Ignore line and wording differences.
  - One bug reported at two lines is one finding, and two defects at one line stay two.

- Record `found by <m> of <N> runs (run <i>[, <j>])` on each such finding, in both the verdict and the inline comments.
  - m counts the runs that found it, and the parentheses name them.

  - If only run 2 reports a `refactor` finding, write `found by 1 of 2 runs (run 2)`.

  - The usage-audit yield report credits an extra run with a discovery only if the list omits run 1.

- Omit counts for legs that run once (`compare-plan-and-tests`, `scout-review`, `metrics-review`, `agents-md-review`). Omit all counts when N is 1.

Give the merge agent the list of legs §4 found without completed runs. It writes one Important finding per leg, naming and tagging the leg and stating its checks went unreviewed.
- Only the merge agent writes numbered findings, and each needs a tag to pass the check below.
