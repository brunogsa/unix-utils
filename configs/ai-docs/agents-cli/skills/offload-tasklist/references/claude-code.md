# Offload under Claude Code

Read when running under Claude Code. The session tasklist is the Task tools' list; the backlog file is unrelated to it.

- **List tasks**: `TaskList`. It returns `subject`, `status`, `owner`, `blockedBy`, and `id`, but never `description`.

- **Read a task**: `TaskGet <id>`. It is the only call that returns the description, and it reports blockers as a `Blocked by: #<id>[, #<id>...]` line, omitted when there are none.

- **Delete a task**: `TaskUpdate` with `status: deleted`.

  - It returns a result object instead of throwing on failure: `success: false` with `error: "Failed to delete task"` or `error: "Task not found"`.

  - Inspect every call's `success` field, because watching only for a thrown error swallows a well-formed delete that still failed.
