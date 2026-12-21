# Branch switch - step 1b, only when `PR_BRANCH != CUR_BRANCH`

Use the branch answer saved in step 0.

- `switch`: run `gh pr checkout <n>`, then re-read `git branch --show-current`. Abort with git's error if the checkout fails or the branch still differs.

  Never stash or force a failed checkout. Only the user can move changes the checkout would overwrite. Worktrees share the stash stack.

- Abort if there is no answer or another worktree holds `PR_BRANCH` and step 0 skipped the question. Show this message.
  > Not on PR branch. Run: `gh pr checkout <n>`, or work in `<worktree path>`, which already holds it.

After a switch, run the post-checkout steps the repo's CLAUDE.md names
(rebuilding a library, regenerating a client) before step 6's first commit.
A pre-commit hook otherwise checks against artifacts built on the old branch.
