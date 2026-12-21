# Tasks in Claude Code

- [Instruction] Write tasks through the Task tools (`TaskCreate`, `TaskUpdate`, `TaskList`).
  - [Why] Claude Code shows the TaskList every turn, so tasks stay visible across compactions.

- [Instruction] Build the task subject using the ID returned by `TaskCreate`.
  - [Why] You can cite the manual ID in chat immediately. The system ID identifies the task for later updates.

  - [Example] Create ` <id>. <description>`, then use `TaskUpdate` to insert the system ID and category.

  - [Example] Final shape ` <id>. [#<returned-id>][<category>] <description>`.

  - [Example] A `[Scout]`, `[Harness]` or `[Side]` subject adds its priority mark after the category: ` 289. [#289][Harness][Recommended] LLD says isSupplementary is always present`.

- [Instruction] Store machine-checkable task state in the task's `metadata` field.
  - [Why] Metadata survives compaction and reads back as structured fields, so a resumed skill needn't re-parse prose.

- [Instruction] Record smaller work only as Sub-Steps in the parent task's description.
  - [Why] Only work with its own commit qualifies as a separate Task.

Use `TaskUpdate` to record the progress checkpoint alongside the Sub-Steps in the current task's description. On a status request, show the checkpoint with the task states from `TaskList`.
