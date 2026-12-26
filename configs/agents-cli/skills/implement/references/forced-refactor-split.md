# Batch-end - split forced refactors out of the feature PR

Read this only from the first step of [the batch-end procedure](../SKILL.md)'s Finalize section (§8.4).

## When it runs

Run only when `pr.wanted: true`. Split refactors into their own PR before Finalize opens any PR so none needs closing or retargeting.

- **Skip the split on every run without a PR**, including default-branch runs such as `unix-utils`. Keep forced refactors as commits in the batch.

- **Report the skip in the package** so the human knows the split never ran.

## Why it runs first in §8.4

- §8.2's metrics fixes can add `Gate: metrics` commits too, so the split must see the final tree.

- The split creates two branches and preserves the original feature branch. Run it before the re-push so Finalize can push the two new branches when the split succeeds.

## Invocation

Run `scripts/split-forced-refactors.py` (next to this skill's `SKILL.md`) with these flags.

- Pass the repo root as `--repo` and the unit's branch as `--feature-branch`. Run `git fetch origin` before using `--base` with `origin/<base>`, the PR's base branch.
  A stale local base would count merged `Gate: metrics` commits again.

  - `<base>` is the bare branch name, so a confirmed base of `origin/main` passes `origin/main`, never `origin/origin/main`.

- The script puts refactors on `<feature-branch>a` and behavior changes on `<feature-branch>b`. For example, `PR1` splits into `PR1a` and `PR1b`.

  - Splitting a `b` branch again continues the letters, so `PR1b` splits into `PR1c` (refactors) and `PR1d` (behavior).

  - The feature branch itself never moves, so no push needs a lease.

- Use `--finding-out review_metrics-split_<branch>_<ts>.md` in CWD to record a conflict. Replace every `/` in `<branch>` with `-` so the write cannot fail on a missing subdirectory.

- `--plan <plan-file> --feature-pr <PR-N>` only on a PR-label run, because only then does the plan have a PR Breakdown for the script to extend.

  - The script then appends the refactor PR's entry, adds the feature PR's dependency on it, and points the feature PR's `**Branch**:` at the `b` branch.

The script runs only local Git commands. Push from the main session because only that session displays permission prompts.

## Outcomes

Read `outcome` in the JSON.

- **`kept`** - nothing to do, because the forced refactors are within 2 files and 64 changed lines, or a split already ran from this branch.

- **`moved`** - the refactor commits now sit on `refactor_branch` (the `a` branch), and the behavior commits were rebased onto it as `behavior_branch` (the `b` branch).

  - Push each branch in `needs_push` with its own call, using the
    [commit-standards](../../commit-standards/SKILL.md).

  - Those pushes replace the next step's plain re-push for the feature branch.

  - Finalize's PR step then opens one PR per branch instead of the feature PR, through the same `pr-creator` dispatch [`batch-end-pr.md`](batch-end-pr.md) owns.

  - Base the `a` PR on the unit's base and the `b` PR on the `a` branch, per the base rule in [`batch-end-pr.md`](batch-end-pr.md) and [`stacked-prs.md`](stacked-prs.md).

  - Have the package list the moved commits and both new PRs, so the human reviews what left the feature PR.

- **`conflict`** - the script aborted the cherry-pick or rebase (`conflict_operation` names it), so nothing moved and nothing needs a push.

  - List the finding file in the package for the human, because the commits stay in the feature PR until someone resolves it.

Handle push failures as in [§8.1](../SKILL.md). Preserve pending split branches and their order.
