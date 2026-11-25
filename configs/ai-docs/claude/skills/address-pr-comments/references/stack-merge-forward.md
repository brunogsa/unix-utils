# Stack merge-forward - carry this run's fixes down every child PR

Step 9c loads this file. Main runs every step here, since subagents can't create tasks, commit or push.

It never asks: the developer's "marks are in" message (or the `--auto-solve` flag) approved the merges and pushes along with this PR's own push.

## Detect

Run `~/.claude/scripts/check-stack-merged-forward.py <n> --repo <owner/repo> --json` and persist its stdout to the run-state file.

- Exit 0: nothing to merge. Step 10's line reads `all merged`, or `not stacked` when `pairs` is empty.

- Exit 2: merge nothing, and put its stderr on step 10's line.
  - A failed lookup never reads as merged, so the run never guesses the stack from branch names.

- Exit 1: walk `merge_order`, which lists every pair to merge, top of the stack first.
  - It holds every unmerged pair plus every pair below one, since each merge moves the next pair's parent.

## How far to walk - layer by layer

Before the first merge, find the first child in `merge_order` with fixes pending, and walk only up to and including it.

- A fix is pending on a branch when any of these holds:
  - A pending TaskList task (Scout, Task, Harness) lands its fix on that branch.

  - This run's own scope still has a pending fix for the PR itself - then merge nothing yet.

  - The user said more fixes are coming on that branch.

- Merge up to and including that child, then end the walk; report every later pair as deferred, naming that child.

- With no fix pending anywhere in the walk, merge every pair.

Each pair re-validates its child (about 6 minutes on the integrator repo), so cascading after each layer's fixes pays every later pair once per layer; fixing a layer, then merging into its direct child, pays each pair once.

## Seed the TaskList

Before the first merge, create one task per `merge_order` entry, in that order: `Merge forward <parent> into <child> (#<child_pr>)`.

Its `metadata` holds `parent`, `child`, `child_pr` and `missing_commits`, then `tree`, `pre_merge_sha`, `pushed_sha` and `outcome` as each lands.

## Per pair, in merge_order

The merge, validation and push follow `~/.claude/skills/address-verdicts/references/stack-mode.md`: its §Validate, and steps 1-4 and 7 of its §"Per branch, top-down" (fast-forward, build steps, `git merge --no-edit`, validate the merged paths, push without `--force`).

Only the tree differs: run them with `git -C <tree>` in the tree picked below, never by checking out in this run's own checkout, which stays on the PR branch.

1. `git fetch origin <parent> <child>` - the previous pair's push moved this parent.

2. Pick the tree:
   - The worktree `git worktree list --porcelain` shows holding `<child>`, when `git -C <it> status --porcelain` prints nothing.

   - Else a temp worktree, `git worktree add <scratchpad>/stack-merge/<child_pr> <child>`, or `git worktree add --track -b <child> <path> origin/<child>` when no local branch exists.

   - Run the repo's documented new-worktree setup (its CLAUDE.md names it) in a temp worktree before validating, since it shares no dependencies or build output.

3. Merge `origin/<parent>`, validate and push per stack-mode.md. Step 8 there never applies, since no child PR is based on the trunk.

4. Record the pushed SHA in the task's `metadata`, mark the task done, and `git worktree remove` a temp worktree this run added.

## Stop

The first of these stops the whole walk: a held worktree with local changes, a diverged local branch, a merge conflict, a red validation, or a rejected push.

- Leave no merge in progress (`git merge --abort`), and keep a temp worktree for the human to inspect.

- Never stash, force, rebase or resolve a conflict by hand: each one rewrites work the human has not seen.

- Every later pair's task stays open and is reported as skipped, so the next run resumes from the script's fresh `merge_order`.

## Report line

Step 10's `Stack merged forward:` line becomes one line per `merge_order` pair:

```
<parent> -> <child> (#<child_pr>) - pushed <sha> | STOPPED at <step>: <cause> [conflicts: <files>] (tree <path>) | skipped | deferred - fixes pending on <child>
```
