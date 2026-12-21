# Stack merge-forward - carry this run's fixes into the direct child PR

The main session runs every step here at step 9c because subagents can't create tasks, commit or push.

Load this file only when the developer requests a merge forward. The request approves this one merge and its push.
Never ask for it or run it under `--auto` alone.

- The lowest PR merges next. Syncing later PRs forces extra validation before their turn.

## Detect

Run `~/unix-utils/configs/agents-cli/scripts/check-stack-merged-forward.py <n> --repo <owner/repo> --json` and persist its stdout to the run-state file.

- On exit 0, merge nothing. Report `all merged` in step 10, or `not stacked` if `pairs` is empty.

- On exit 2, merge nothing. Include the script's stderr in step 10.
  - A failed lookup never reads as merged, so the run never guesses the stack from branch names.

- On exit 1, read `merge_order`, which lists every pair to merge starting at the top of the stack. Follow the next section.
  - It holds every unmerged pair plus every pair below one, since each merge moves the next pair's parent.

## How far to walk - the direct child only

Merge only the first `merge_order` pair, and only when its `parent` is this PR's branch. This merges the PR into its direct child.

- Each merge triggers validation for the child. Going further would repeat checks for PRs that aren't next in line.

Never cascade the merge further down the stack from this run.

- Each merge triggers child validation, about 6 minutes on the integrator repo. A cascade repeats that cost at every level and pushes branches still under review.

Report every other `merge_order` pair as deferred to its child's own turn, and merge none of them.

- The child's own run carries the merge one level further after its fixes land.

When the first pair's `parent` is not this PR's branch, the direct child already holds this PR, so merge nothing and report every pair deferred.

- The script lists only pairs below this PR. The first missing merge belongs to the PR just above that gap.

## Seed the tasklist

Before merging, create just one task for the selected pair. Name it `Merge forward <parent> into <child> (#<child_pr>)`.

- Each deferred pair waits for the child's own run. A task for it here would stay open.

In the task's `metadata`, record `parent`, `child`, `child_pr` and `missing_commits`. Add `tree`, `pre_merge_sha`, `pushed_sha` and `outcome` as each becomes available.

## Merge the walked pair

Fast-forward the child to its remote tip before merging. Validate the merged paths with the repository's checks before pushing.

Run the checks with `git -C <tree>` in the worktree selected below. Keep the current checkout on the PR branch.

1. `git fetch origin <parent> <child>` - this run's own push moved the parent.

2. Choose the worktree for the merge.
   - Use `git worktree list --porcelain` to find the checkout of `<child>`. Use it only if `git -C <it> status --porcelain` prints nothing.

   - If there is no checkout, create a temporary one with `git worktree add <scratchpad>/stack-merge/<child_pr> <child>`. If no local branch exists, use `git worktree add --track -b <child> <path> origin/<child>`.

   - Run the repo's documented new-worktree setup (its CLAUDE.md names it) in a temp worktree before validating, since it shares no dependencies or build output.

3. Merge `origin/<parent>` using `git merge --no-edit`, validate and push the child branch without force.

4. Record the pushed SHA in the task's `metadata`, mark the task done, and `git worktree remove` a temp worktree this run added.

## Stop

Stop for local changes in the child's worktree, a diverged local branch, a merge conflict, failed validation or a rejected push.

- Leave no merge in progress (`git merge --abort`), and keep a temp worktree for the human to inspect.

- Never stash, force, rebase or resolve a conflict by hand. Each would rewrite work the human has yet to see.

- Leave the task open so the next run on this PR can resume using the script's fresh `merge_order`.

## Report line

In step 10, write one `Stack merged forward:` line per `merge_order` pair using the following format.

```
<parent> -> <child> (#<child_pr>) - pushed <sha> | STOPPED at <step>: <cause> [conflicts: <files>] (tree <path>) | deferred - merged on <child>'s own turn
```
