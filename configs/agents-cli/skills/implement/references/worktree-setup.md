# Worktree setup - the per-unit worktree the developer asked for

For an explicitly requested per-unit worktree, use `EnterWorktree` with the configured HEAD base. In Codex pass `HEAD` explicitly.

Ask [run-tasks-in-worktrees](../../run-tasks-in-worktrees/SKILL.md) to provision that existing checkout. Pass the original root, worktree root, plan and optional spec. Resolve missing inputs or conflicts before dispatch.

Save the returned path to share at the end of the batch. Leave the checkout for the user.
