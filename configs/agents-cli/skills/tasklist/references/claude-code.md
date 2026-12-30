# Tasks in Claude Code

On resume or after compaction, read the current progress checkpoint, active tasks, direct blockers and first ready task per active pull request. Use `TaskList` for the complete list and `TaskGet` for details as needed.

- Write tasks through the Task tools (`TaskCreate`, `TaskUpdate`, `TaskList`).
  - Claude Code shows the TaskList every turn, so tasks stay visible across compactions.

- Build the task subject using the ID returned by `TaskCreate`.
  - You can cite the manual ID in chat immediately. The system ID identifies the task for later updates.

  - Example. Create ` <id>. <description>`, then use `TaskUpdate` to insert the system ID and category.

  - Example. Final shape ` <id>. [#<returned-id>][<category>] <description>`.

  - Example. A `[Scout]`, `[Harness]` or `[Side]` subject puts the priority after the category, as in ` 289. [#289][Harness][Recommended] LLD says isSupplementary is always present`.

- Store machine-checkable task state in the task's `metadata` field.
  - After compaction, the skill can read the fields directly without interpreting the description again.

- Record smaller work only as Sub-Steps in the parent task's description.
  - Only work with its own commit qualifies as a separate Task.

Use `TaskUpdate` to record the progress checkpoint alongside the Sub-Steps in the current task's description. On a status request, show the checkpoint with the task states from `TaskList`.
