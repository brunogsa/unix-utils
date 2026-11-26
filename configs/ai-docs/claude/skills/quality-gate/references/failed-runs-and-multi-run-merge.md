# Failed leg runs and the multi-run merge

Read this in §4 when a leg run fails or never returns, and in §4.1 when N is above 1 or a leg has no finished run.

## A failed leg run

- A leg run that fails counts as one failed run: an error, a usage or API rate limit, the subagent turn cap, or no output for 30 minutes (never returned).
  - Re-dispatch that run once, alone: no other leg and no other run reruns.
    - Why: a rerun of the legs that finished spends time and tokens for findings already held.

  - When the retry finishes, its file joins the leg's other runs, and §4.1 merges all N.

- A leg that repeats N times (defect-hunting, `refactor`, verification evidence) whose retry fails too merges its finished runs, and `found by <m> of <N> runs` counts only those.
  - Write the failed leg, its run number and why it failed into `<RUN_DIR>/leg-failures.md`, one line each.
    - Why: the human must see which run was lost, since its findings are missing from the count.

  - Every other leg that repeats still merges over all N runs.

- A leg with no finished run, its retry included, is an Important finding in the verdict naming the leg and saying its checks were not reviewed.
  - This is also the case at N=1 for a leg that repeats whose one run and retry both fail.
    - Why: the leg's checks never ran, and a verdict without that finding would read as if they passed.

  - Every other leg's findings still count, and the review does not fail while any leg finished.

## Merge rules for several runs

When N is above 1, each run's `auto-review`, `refactor` and verification-evidence file is a source, and the merge agent also gets this rule:
- It matches findings of a leg that repeats across runs by defect, never by line or wording.
  - One bug reported at two lines is one finding, and two defects at one line stay two.

- It records `found by <m> of <N> runs (run <i>[, <j>])` on each such finding, in the verdict and the inline comments.
  - m counts the runs that found it, and the parentheses name them.

  - A `refactor` finding only run 2 reports reads `found by 1 of 2 runs (run 2)`.

  - Why: the usage-audit yield report counts a finding as an extra run's catch only when run 1 is missing from that list.

- It shows no count for a finding from a leg that runs once (`test-sdd`, `scout`, `metrics`, `agents-md-compliance`), and none when N is 1.

Give the merge agent each leg §4 found with no finished run too: it writes one Important finding for each, naming the leg and saying its checks were not reviewed, tagged with that leg's tag.
- Why: the merge agent alone writes numbered findings, and the tag check below needs each one tagged.
