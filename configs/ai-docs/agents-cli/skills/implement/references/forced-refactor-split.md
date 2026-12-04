# Batch-end - split forced refactors out of the feature PR

Read this only from the first step of `batch-end-review.md`'s Finalize section (§8.4).

## When it runs

Only when `pr.wanted: true`, because the split needs an open PR to move commits out of.

- **Every run with no PR skips it**, which includes a default-branch run such as `unix-utils`, where forced refactors stay as commits in the batch and get no extra PR.

- **Say the skip in the package**, as the other skips do, so the human sees the split was not attempted.

## Why it runs first in §8.4

- §8.2's metrics fixes can add `Gate: metrics` commits too, so the split must see the final tree.

- It rewrites the feature branch, so it must come before the re-push that follows.

## Invocation

Run `scripts/split-forced-refactors.py` (next to this skill's `SKILL.md`) with these flags.

- `--repo` the repo root, `--base` `origin/<base>` (the PR's base branch) after `git fetch origin`, since a stale local base recounts already-merged `Gate: metrics` commits, `--feature-branch` the unit's branch.

  - `<base>` is the bare branch name, so a confirmed base of `origin/main` passes `origin/main`, never `origin/origin/main`.

- The script names the split branches itself: `<feature-branch>a` holds the refactors and `<feature-branch>b` the behavior, so `PR1` splits into `PR1a` and `PR1b`.

  - Splitting a `b` branch again continues the letters, so `PR1b` splits into `PR1c` (refactors) and `PR1d` (behavior).

  - The feature branch itself never moves, so no push needs a lease.

- `--finding-out verdict_metrics-split_<branch>_<ts>.md` in CWD, with every `/` in `<branch>` replaced by `-` because a slash would name a missing subdirectory and crash the write, where a conflict writes its finding.

- `--plan <plan-file> --feature-pr <PR-N>` only on a PR-label run, because only then does the plan have a PR Breakdown for the script to extend.

  - The script then appends the refactor PR's entry, adds the feature PR's dependency on it, and points the feature PR's `**Branch**:` at the `b` branch.

The script does local git only and never pushes, so this run owns every push - permission prompts render only in the main session.

## Outcomes

Read `outcome` in the JSON.

- **`kept`** - nothing to do, because the forced refactors are within 2 files and 64 changed lines, or a split already ran from this branch.

- **`moved`** - the refactor commits now sit on `refactor_branch` (the `a` branch), and the behavior commits were rebased onto it as `behavior_branch` (the `b` branch).

  - Push each branch in `needs_push` with its own call, using the
    [commit-standards](../../commit-standards/SKILL.md).

  - Those pushes replace the next step's plain re-push for the feature branch.

  - Open a draft PR for each branch through the same `pr-creator` dispatch [`batch-end-pr.md`](batch-end-pr.md) owns.

  - Base the `a` PR on the feature PR's base and the `b` PR on the `a` branch, per the base rule in [`batch-end-pr.md`](batch-end-pr.md) and [`stacked-prs.md`](stacked-prs.md).

  - Close the original feature PR with a comment linking both new PRs, because GitHub cannot change a PR's head branch to the `b` branch.

  - Have the package list the moved commits and both new PRs, so the human reviews what left the feature PR.

- **`conflict`** - the script aborted the cherry-pick or rebase (`conflict_operation` names it), so nothing moved and nothing needs a push.

  - List the finding file in the package for the human, because the commits stay in the feature PR until someone resolves it.

Any push failure is a §5.5 halt, on §8.1's terms, as the next step's push failure is.
