# Offload under Claude Code

Under Claude Code, the Task tools manage the session tasklist. The backlog file is separate.

- **List tasks**: `TaskList`. It returns `subject`, `status`, `owner`, `blockedBy`, and `id`, but never `description`.

- **Read a task** with `TaskGet <id>`. Only this call returns the description. If blockers exist, it also returns a `Blocked by: #<id>[, #<id>...]` line.

- **Delete a task**: `TaskUpdate` with `status: deleted`.

  - It returns a result object instead of throwing on failure: `success: false` with `error: "Failed to delete task"` or `error: "Task not found"`.

  - Check `success` after every call. Checking only for exceptions misses failed deletions.
