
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
