# Tasks in Claude Code

- [Instruction] Write tasks through the Task tools (`TaskCreate`, `TaskUpdate`, `TaskList`).
  - [Why] Claude Code re-surfaces the TaskList every turn, so tasks stay visible across compactions.

- [Instruction] Build the task subject using the ID returned by `TaskCreate`.
  - [Why] The manual id is referenceable in chat immediately, and pinning the system id keeps later updates unambiguous.

  - [Example] Create ` <id>. <description>`, then use `TaskUpdate` to insert the system ID and category.

  - [Example] Final shape ` <id>. [#<returned-id>][<category>] <description>`.

  - [Example] A `[Scout]`, `[Harness]` or `[Side]` subject adds its priority mark after the category: ` 289. [#289][Harness][Recommended] LLD says isSupplementary is always present`.

- [Instruction] Store machine-checkable task state in the task's `metadata` field.
  - [Why] Metadata survives compaction and reads back as structured fields, so a resumed skill needn't re-parse prose.

- [Instruction] Record smaller work as Sub-Steps in its parent task's description, never as Tasks of their own.
  - [Why] Only work with its own commit earns a Task, so sub-steps stay under the outcome they serve.

Use `TaskUpdate` to record the progress checkpoint alongside the Sub-Steps in the current task's description. On a status request, show the checkpoint with the task states from `TaskList`.
