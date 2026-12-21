# Failed leg runs and the multi-run merge

Read this in §4 when a leg run fails or never returns, and in §4.1 when N is above 1 or a leg has no finished run.

## A failed leg run

- Count one failed run for an error, a usage or API rate limit, the subagent turn cap or 30 minutes without output.
  - Retry only that run, once.
    - Repeating finished legs spends time and tokens on findings already available.

  - When the retry finishes, its file joins the leg's other runs, and §4.1 merges all N.

- For repeated legs (the four code-review skills, `refactor-check`, `proof-review`), merge only completed runs if the retry also fails. Count only those runs in `found by <m> of <N> runs`.
  - Write the failed leg, its run number and why it failed into `<RUN_DIR>/leg-failures.md`, one line each.
    - Why: the human must see which run was lost, since its findings are missing from the count.

  - Every other leg that repeats still merges over all N runs.

- If a leg has no completed run after its retry, raise an Important finding naming the leg and stating that its checks went unreviewed.
  - This also applies at N=1 when a repeated leg's only run and its retry both fail.
    - Why: the leg's checks never ran, and a verdict without that finding would read as if they passed.

  - Every other leg's findings still count, and the review does not fail while any leg finished.

## Merge rules for several runs

When N exceeds 1, use each repeated worker's verdict as a source. Give the merge agent the following rules.
- Match findings across runs of the same leg by defect. Ignore line and wording differences.
  - One bug reported at two lines is one finding, and two defects at one line stay two.

- It records `found by <m> of <N> runs (run <i>[, <j>])` on each such finding, in the verdict and the inline comments.
  - m counts the runs that found it, and the parentheses name them.

  - A `refactor` finding only run 2 reports reads `found by 1 of 2 runs (run 2)`.

  - Why: the usage-audit yield report counts a finding as an extra run's catch only when run 1 is missing from that list.

- It shows no count for a finding from a leg that runs once (`compare-plan-and-tests`, `scout-review`, `metrics-review`, `agents-md-review`), and none when N is 1.

Give the merge agent the list of legs §4 found without completed runs. It writes one Important finding per leg, naming and tagging the leg and stating its checks went unreviewed.
- Why: the merge agent alone writes numbered findings, and the tag check below needs each one tagged.
