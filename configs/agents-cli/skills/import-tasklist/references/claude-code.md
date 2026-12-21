# Import under Claude Code

Under Claude Code, the Task tools manage the session tasklist. The backlog file is separate.

- **Create a task**: `TaskCreate` with the subject and `description`. It returns the new task's id.

- **Update a task** with `TaskUpdate`. Use `subject` for the fold-in and include `status: in_progress` in the same call for an entry in progress. Use `addBlockedBy` for a resolved dependency.

  - On failure, `TaskUpdate` returns `success: false` with an `error` string.

  - Inspect `success` on every call. Checking only for exceptions misses failures returned in the result object.

- **List tasks**: `TaskList`, read for each task's `id` and `subject`.
