# Worktree setup - the per-unit worktree the developer asked for

For an explicitly requested per-unit worktree, use `EnterWorktree` with the configured HEAD base. In Codex pass `HEAD` explicitly.

Call [run-tasks-in-worktrees](../../run-tasks-in-worktrees/SKILL.md) to provision the created checkout. Pass the original root, worktree root, plan and optional spec. Keep the returned path for the batch-end handoff and retain this checkout for the human.
