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

Keep the current checkout on the parent. Verify `origin` and both PR branches. Run `git fetch origin <parent> <child>` and pin both full remote tips. Require the fetched refs to match the live branches and the parent to match this run's push.

Check `git worktree list --porcelain`. If the child is checked out, proceed only in this run's verified, exclusively owned child checkout. Never adopt, switch or remove someone else's checkout.

Otherwise use [git-worktrees](../../git-worktrees/SKILL.md) to reserve the checkout and peak validation helpers together. Record the owner and slots. On queue or refusal, keep the task pending. Create and inspect a PR checkout with `--kind pr --branch <child> --destination origin/<child>`.

- For a missing local branch, use `--base <remote-child-sha>`.
- For an existing local branch, require its unchanged tip to equal or precede the remote child. Recheck that no checkout holds it. Add `--existing-pr --base <local-child-sha>`.

Record the path. Require an empty `git -C <tree> status --porcelain` and exclusive ownership before merging. Run the remaining steps in that checkout.

1. Run `git merge --ff-only <remote-child-sha>`. Verify HEAD equals that commit. Save it as `pre_merge_sha`.
2. Run `git merge --no-edit <parent-sha>`. Record the resulting full SHA.
   - Run the repo's documented setup in a new checkout and validate that exact commit with the repo's checks. Pass reserved slots to nested helpers.

3. Recheck ownership, clean status, branch, HEAD, both live tips and the intended outgoing range. Push only `git push origin '<validated-sha>^{commit}:refs/heads/<child>'`. Never force.
4. Verify the local and published child both equal the validated SHA. Record `pushed_sha` before cleanup so recovery can skip publication.

After acceptance and confirmed worker and subprocess exit, return helper slots and use `git-worktrees` to clean up this run's disposable checkout only. Retain the child branch. Record the outcome and mark the task done.

## Stop

Stop for local changes in the child's worktree, a diverged local branch, a merge conflict, failed validation or a rejected push.

- On pause, conflict, changed tips, failed cleanup or uncertainty, preserve all remaining edits, refs and reservations. Report path, branch, reason and last verified step.

- Never stash, force, rebase or resolve a conflict by hand. Each would rewrite work the human has yet to see.

- Leave the task open. On resume, reconcile this run's records and live refs before detection. Finish pending cleanup separately, even when the merge already reached the child.

## Report line

In step 10, write one `Stack merged forward:` line per `merge_order` pair using the following format.

```
<parent> -> <child> (#<child_pr>) - pushed <sha> | STOPPED at <step>: <cause> [conflicts: <files>] (tree <path>) | deferred - merged on <child>'s own turn
```
