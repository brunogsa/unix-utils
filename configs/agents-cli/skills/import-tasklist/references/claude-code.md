# Import under Claude Code

Read when running under Claude Code. The session tasklist is the Task tools' list; the backlog file is unrelated to it.

- **Create a task**: `TaskCreate` with the subject and `description`. It returns the new task's id.

- **Update a task**: `TaskUpdate` - `subject` for the fold-in, `status: in_progress` in that same call when the entry was in progress, `addBlockedBy` for a resolved dependency.

  - It returns a result object instead of throwing on failure: `success: false` with an `error` string.

  - Inspect every call's `success` field, because watching only for a thrown error swallows a well-formed update that still failed.

- **List tasks**: `TaskList`, read for each task's `id` and `subject`.
