# Branch switch - step 1b, only when `PR_BRANCH != CUR_BRANCH`

Use the branch answer saved in step 0.

- For `switch`, run `gh pr checkout <n>`, then recheck `git branch --show-current`. Abort with Git's error if checkout fails or the branch still differs.

  Never stash or force a failed checkout. Only the user can move changes the checkout would overwrite. Worktrees share the stash stack.

- Abort if there is no answer or another worktree holds `PR_BRANCH` and step 0 skipped the question. Show this message.
  > Not on PR branch. Run: `gh pr checkout <n>`, or work in `<worktree path>`, which already holds it.

After switching, follow the repo's CLAUDE.md post-checkout steps before the first commit in step 6. These may include rebuilding a library or regenerating a client.

Otherwise a pre-commit hook could check files built on the previous branch.
