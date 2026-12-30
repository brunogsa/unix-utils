# Stacked PRs

Each branch in a stack starts from its predecessor. Each PR targets its **parent branch** so reviewers see only that PR's changes.

Use a stack when a change is too large for one review and later work depends on earlier work.

Keep stacks to 4 PRs. Merge them before stacking the rest. Each extra level adds a branch to sync whenever a lower PR changes. `/implement` warns past 4.

## Build the chain (bottom-up)

```bash
git checkout -b feat-part1 master        # part 1 off the default branch
# ...commit...
git checkout -b feat-part2 feat-part1    # part 2 off part 1
# ...commit...
git push -u origin refs/heads/feat-part1:refs/heads/feat-part1
git push -u origin refs/heads/feat-part2:refs/heads/feat-part2

gh pr create --head feat-part1 --base master ...
gh pr create --head feat-part2 --base feat-part1 ...   # base = PARENT branch
```

Create PRs bottom-up, so each parent PR exists before its child points at it.

A child targeting the default branch would include the parent's commits in its diff and make reviewers check them twice.

Cross-link the chain in each PR body (e.g. `Stack: #10 ← #11 ← #12 (this PR)`), so reviewers see position and merge order without opening the others.

## Propagate changes by merging parent into child

Merge forward only on explicit developer request and only into the direct child. Each merge requires validating that child again. Prioritize merging the lowest PR next.

When asked, merge the parent into its child.

```bash
git checkout feat-part2
git merge feat-part1
git push origin refs/heads/feat-part2:refs/heads/feat-part2
```

Use a merge by default to preserve append-only history. This permits ordinary pushes and lets the server reject a push that would discard someone else's commits.

Run each command as its own call and push one branch per call, because the git guard accepts `origin` plus a single branch name and only a lone `git` command.

This keeps branch refs stable for other worktrees and agents.

The branches gain merge commits. Reviewers and history retain the final squash or merge when the PR lands.

For a parent with several children, each requested merge uses that same parent. Shared ancestry avoids duplicating or orphaning commits.

A child that missed a sync catches up on the next merge without reconciling divergent copies.

## Merge bottom-up

One PR at a time, starting at the bottom of the stack:

1. Merge the bottom PR into the default branch and delete its head branch.

2. GitHub automatically retargets direct children to the default branch after head branch deletion. Verify each child's base.

```bash
gh pr view <child> --json baseRefName
# retarget manually if it didn't happen:
gh api -X PATCH repos/{owner}/{repo}/pulls/<child> -F base=master
```

Retarget through REST. Avoid `gh pr edit --base` because of the `gh pr edit` deprecation risk described in `gh-cli-usage`.

3. Sync each remaining child with the new base according to the repo's merge method.

   - **Merge-commit repos** need no further sync. The default branch now contains the parent's commits, so they disappear from child diffs.
   - **Squash-merge repos**: the child's diff shows the parent's original commits until you `git merge master` into it. Both sides carry textually identical changes, so the merge normally auto-resolves.

```bash
git fetch origin
git checkout feat-part2
git merge origin/master
git push origin refs/heads/feat-part2:refs/heads/feat-part2
```

4. Repeat for each remaining PR in order.

## Inspect a stack

```bash
gh pr list --base <branch>                       # direct children of <branch>
gh pr view <n> --json baseRefName,headRefName    # one PR's position
gh pr list --state open --json number,headRefName,baseRefName   # map the chain
```

## Appendix: rebase - only for rewriting history

Read [the history rewrite procedure](rewrite-stack-history.md) only for an explicit history rewrite.
## Native mode: GitHub's native stacked PRs (public preview)

When §1.5 selects `Mode: native` in the plan's PR Breakdown per `pr-awareness.md`, GitHub handles every sync above.

GitHub shows a stack map on each PR and restacks descendants on the server. When a parent merges, GitHub retargets and rebases its descendants. A single merge action can include every PR below the selected one.

Native mode requires a linear chain and the `gh-stack` extension. Diamonds always use `merge`. Never mix modes in a linked stack.

Follow these rules in native mode.

- **Never merge one stack branch into another**. A merge commit breaks linear history and forces a stack-wide rebase.

- **Run `gh stack sync` before touching any stack branch**. GitHub force-pushes rebased children after changes below them, so local copies diverge.
  - Avoid plain `git pull`. It merges the rewritten branch into its stale copy, duplicating history and breaking linearity.
  - Sync also fast-forwards trunk, prunes local branches for merged PRs, and stops to ask when local and remote stacks truly diverged.

Server-side rebases produce unsigned commits. If the repo requires signed commits, restack locally with the `gh stack` CLI. Avoid the web button.
