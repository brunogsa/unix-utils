# Import under Claude Code

Under Claude Code, the Task tools manage the session tasklist. The backlog file is separate.

- **Create a task** with `TaskCreate`. Supply the subject and `description`. It returns the new task’s ID.

- **Update a task** with `TaskUpdate`. Add the returned ID to `subject`. For work in progress, include `status: in_progress` in that call. Use `addBlockedBy` for a resolved dependency.

  - On failure, `TaskUpdate` returns `success: false` with an `error` string.

  - Inspect `success` on every call. Checking only for exceptions misses failures returned in the result object.

- **List tasks** with `TaskList` and read each task's `id` and `subject`.
