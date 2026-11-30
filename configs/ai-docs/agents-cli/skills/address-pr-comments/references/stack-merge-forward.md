# Stack merge-forward - carry this run's fixes into the direct child PR

Step 9c loads this file. Main runs every step here, since subagents can't create tasks, commit or push.

Step 9c loads it only when the developer asked for a merge forward, and that request approves this one merge and its push. Never ask for it, and never run it under `--auto` alone.

- Why: in a stack the work goes to merging the lowest PR next, so syncing PRs not yet next costs re-validations for nothing.

## Detect

Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/check-stack-merged-forward.py <n> --repo <owner/repo> --json` and persist its stdout to the run-state file.

- Exit 0: nothing to merge. Step 10's line reads `all merged`, or `not stacked` when `pairs` is empty.

- Exit 2: merge nothing, and put its stderr on step 10's line.
  - A failed lookup never reads as merged, so the run never guesses the stack from branch names.

- Exit 1: read `merge_order`, which lists every pair to merge, top of the stack first, and walk it per the next section.
  - It holds every unmerged pair plus every pair below one, since each merge moves the next pair's parent.

## How far to walk - the direct child only

Merge this PR's branch into its direct child only: walk the first `merge_order` pair when its `parent` is this PR's branch, and nothing else.

- Why: each merge re-validates the child, so walking further re-validates PRs not yet next to merge.

Never cascade the merge further down the stack from this run.

- Why: each pair re-validates its child (about 6 minutes on the integrator repo), so a cascade pays every later pair once per layer and pushes branches still in review.

Report every other `merge_order` pair as deferred to its child's own turn, and merge none of them.

- Why: the child's own run carries the merge one level further down, after its own fixes land.

When the first pair's `parent` is not this PR's branch, the direct child already holds this PR, so merge nothing and report every pair deferred.

- Why: the script lists only pairs below this PR, so that pair is a lower gap, owned by the PR above it.

## Seed the tasklist

Before the merge, create one task for the walked pair only: `Merge forward <parent> into <child> (#<child_pr>)`.

- Why: a deferred pair is merged by its child's own run, so a task for it here would stay open with no run to close it.

Its `metadata` holds `parent`, `child`, `child_pr` and `missing_commits`, then `tree`, `pre_merge_sha`, `pushed_sha` and `outcome` as each lands.

## Merge the walked pair

The merge, validation and push follow `~/.claude/skills/address-verdicts/references/stack-mode.md`: its §Validate, and steps 1-4 and 7 of its §"Per branch, top-down" (fast-forward, build steps, `git merge --no-edit`, validate the merged paths, push without `--force`).

Only the tree differs: run them with `git -C <tree>` in the tree picked below, never by checking out in this run's own checkout, which stays on the PR branch.

1. `git fetch origin <parent> <child>` - this run's own push moved the parent.

2. Pick the tree:
   - The worktree `git worktree list --porcelain` shows holding `<child>`, when `git -C <it> status --porcelain` prints nothing.

   - Else a temp worktree, `git worktree add <scratchpad>/stack-merge/<child_pr> <child>`, or `git worktree add --track -b <child> <path> origin/<child>` when no local branch exists.

   - Run the repo's documented new-worktree setup (its CLAUDE.md names it) in a temp worktree before validating, since it shares no dependencies or build output.

3. Merge `origin/<parent>`, validate and push per stack-mode.md. Step 8 there never applies, since no child PR is based on the trunk.

4. Record the pushed SHA in the task's `metadata`, mark the task done, and `git worktree remove` a temp worktree this run added.

## Stop

Any of these stops the merge: a held worktree with local changes, a diverged local branch, a merge conflict, a red validation, or a rejected push.

- Leave no merge in progress (`git merge --abort`), and keep a temp worktree for the human to inspect.

- Never stash, force, rebase or resolve a conflict by hand: each one rewrites work the human has not seen.

- The walked pair's task stays open, so the next run on this PR resumes from the script's fresh `merge_order`.

## Report line

Step 10's `Stack merged forward:` line becomes one line per `merge_order` pair:

```
<parent> -> <child> (#<child_pr>) - pushed <sha> | STOPPED at <step>: <cause> [conflicts: <files>] (tree <path>) | deferred - merged on <child>'s own turn
```
