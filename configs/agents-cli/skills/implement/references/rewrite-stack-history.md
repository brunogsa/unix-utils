
## Appendix: rebase - only for rewriting history

Use rebase to amend, reorder, split or move commits between PRs. Merge propagation cannot rewrite history. A fix-forward-only workflow never needs a rewrite.

If you rewrite history, update one **linear** chain of branches at a time, starting from its topmost branch (Git ≥ 2.38).
Before rebasing, record the reviewed remote tip of each affected branch with `git ls-remote origin refs/heads/<branch>`.
Use the recorded tip as the expected commit ID in the [commit-standards](../../commit-standards/SKILL.md).
The lease rejects a push if the remote branch changed after you recorded its tip.

```bash
git checkout feat-part2
git rebase master --update-refs        # rewrites feat-part1 in the same pass
```

A fork creates a second chain. Rebase it onto the rewritten shared branch with `git rebase --onto <shared> <old-shared-tip> <leg-tip>`.

Never run `--update-refs` again from the fork's leg. It would replay stale copies of shared commits.

Restack from one worktree. Ensure no other worktree has a stack branch checked out because rebase cannot move those branch refs.
