# Stacked PRs

A stack is a chain of branches, each cut from the previous one, with each PR based on its **parent branch** - so every PR's diff shows only its own delta.

Reach for a stack when a change is too big for one review but later work depends on earlier work.

Keep stacks to 4 PRs at most - ship and merge that part, then stack the rest: every extra level adds one more branch to sync on every change below it. `/implement` warns past 4.

## Build the chain (bottom-up)

```bash
git checkout -b feat-part1 master        # part 1 off the default branch
# ...commit...
git checkout -b feat-part2 feat-part1    # part 2 off part 1
# ...commit...
git push -u origin feat-part1
git push -u origin feat-part2

gh pr create --head feat-part1 --base master ...
gh pr create --head feat-part2 --base feat-part1 ...   # base = PARENT branch
```

Create PRs bottom-up, so each parent PR exists before its child points at it.

Basing a child on the default branch instead of its parent makes reviewers re-review the parent's commits inside the child's diff - the base choice is what makes the stack a stack.

Cross-link the chain in each PR body (e.g. `Stack: #10 ← #11 ← #12 (this PR)`), so reviewers see position and merge order without opening the others.

## Propagate changes by merging parent into child

Merge forward only when the developer asks, and then into the direct child only, never down the whole stack: each merge re-validates the child, and the work goes to merging the lowest PR next.

When asked, the commits propagate with a plain merge, parent into child:

```bash
git checkout feat-part2
git merge feat-part1
git push origin feat-part2
```

Merge, not rebase, is the default here: history stays append-only, so every push is plain and the server rejects any push that would drop someone else's commits.

Run each command as its own call and push one branch per call, because the git guard accepts `origin` plus a single branch name and only a lone `git` command.

No branch ref ever moves out from under another worktree or agent.

Merge-commit noise in the branches is the accepted cost; a squash or merge at PR-land time is what reviewers and history actually keep.

A branch with several children (a fork in the stack) is no special case: each child merges the same shared parent.

The shared commits stay shared by ancestry - nothing is ever duplicated or orphaned.

A child that missed a sync round is merely behind; the next merge catches it up. There is no diverged-copy state to repair.

## Merge bottom-up

One PR at a time, starting at the bottom of the stack:

1. Merge the bottom PR into the default branch and delete its head branch.

2. Deleting the head branch makes GitHub retarget that branch's direct children onto the default branch automatically. Verify rather than trust it:

```bash
gh pr view <child> --json baseRefName
# retarget manually if it didn't happen:
gh api -X PATCH repos/{owner}/{repo}/pulls/<child> -F base=master
```

Retarget via REST, not `gh pr edit --base` - the same `gh pr edit` deprecation hazard the `gh-cli-usage` skill authors.

3. Sync each remaining child with the new base - what it costs depends on how the repo merges:

   - **Merge-commit repos**: nothing to do - the parent's commits are now in the default branch, so each child's diff is already clean.
   - **Squash-merge repos**: the child's diff shows the parent's original commits until you `git merge master` into it. Both sides carry textually identical changes, so the merge normally auto-resolves.

```bash
git fetch origin
git checkout feat-part2
git merge origin/master
git push origin feat-part2
```

4. Repeat for the next PR up until the stack is drained.

## Inspect a stack

```bash
gh pr list --base <branch>                       # direct children of <branch>
gh pr view <n> --json baseRefName,headRefName    # one PR's position
gh pr list --state open --json number,headRefName,baseRefName   # map the chain
```

## Appendix: rebase - only for rewriting history

Merge propagation cannot amend, reorder, split, or move commits between PRs. Those are history rewrites, and rewrites need rebase - a case that never arises in a fix-forward-only workflow.

If you do rewrite, propagate one **linear** leg at a time from its topmost branch (Git ≥ 2.38):

```bash
git checkout feat-part2
git rebase master --update-refs        # rewrites feat-part1 in the same pass
git push --force-with-lease origin feat-part1
git push --force-with-lease origin feat-part2
```

A fork in the stack is a second leg: rebase it onto the rewritten shared branch with `git rebase --onto <shared> <old-shared-tip> <leg-tip>`.

Never run `--update-refs` a second time from the fork's leg - it replays stale copies of the shared commits.

Always `--force-with-lease --force-if-includes`, never bare `--force` - the lease aborts if the remote moved since your last fetch.

`--force-if-includes` closes the remaining gap: a fetch you never integrated updates the lease's reference point, letting the lease pass while still discarding those commits.

Rebase moves branch refs, so it cannot move a branch checked out in another worktree - restack from one worktree with the stack's other branches not checked out anywhere.

## Native mode: GitHub's native stacked PRs (public preview)

`Mode: native` on a plan's PR Breakdown (decided at §1.5 - see `pr-awareness.md`) hands every sync above to GitHub.

That buys: server-side cascading restacks, automatic retarget-and-rebase when a parent merges, one-click merge of a layer plus everything below it, and a stack map on every PR.

Eligibility: linear chains only, with the `gh-stack` extension installed - a diamond stays `merge` forever, and a linked stack never mixes the two modes.

The native rulebook inverts two habits from the merge sections above:

- **Never merge one stack branch into another** - a merge commit breaks the linearity the feature requires, and GitHub then demands a stack-wide rebase.

- **Run `gh stack sync` before touching any stack branch** - GitHub force-pushes rebased children after any change below them, so an unsynced local copy is diverged, not merely behind.
  - Plain `git pull` is the wrong reconciliation there: it merges the rewritten branch into its own stale copy, duplicating history and breaking linearity.
  - Sync also fast-forwards trunk, prunes local branches for merged PRs, and stops to ask when local and remote stacks truly diverged.

Server-side rebase commits are unsigned - a repo requiring signed commits restacks locally via the `gh stack` CLI instead of the web button.
