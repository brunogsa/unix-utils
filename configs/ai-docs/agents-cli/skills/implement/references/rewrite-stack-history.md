
## Appendix: rebase - only for rewriting history

Merge propagation cannot amend, reorder, split, or move commits between PRs. Those are history rewrites, and rewrites need rebase - a case that never arises in a fix-forward-only workflow.

If you do rewrite, propagate one **linear** leg at a time from its topmost branch (Git ≥ 2.38).
Before rebasing, record the reviewed remote tip of each affected branch with `git ls-remote origin refs/heads/<branch>`.
Use the recorded tip as the expected commit ID in the [explicit lease](../../commit-standards/references/guarded-git-forms.md#push).
The lease rejects a push if the remote branch changed after you recorded its tip.

```bash
git checkout feat-part2
git rebase master --update-refs        # rewrites feat-part1 in the same pass
```

A fork in the stack is a second leg: rebase it onto the rewritten shared branch with `git rebase --onto <shared> <old-shared-tip> <leg-tip>`.

Never run `--update-refs` a second time from the fork's leg - it replays stale copies of the shared commits.

Rebase moves branch refs, so it cannot move a branch checked out in another worktree - restack from one worktree with the stack's other branches not checked out anywhere.
