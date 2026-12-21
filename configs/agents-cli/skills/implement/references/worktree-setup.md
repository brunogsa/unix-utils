# Worktree setup - the per-unit worktree the developer asked for

For an explicitly requested per-unit worktree, use `EnterWorktree` with the configured HEAD base. In Codex pass `HEAD` explicitly.

Call [run-tasks-in-worktrees](../../run-tasks-in-worktrees/SKILL.md) to create the checkout. Pass the original root, worktree root, plan and optional spec.

Save the returned path to share at the end of the batch. Leave the checkout for the user.
