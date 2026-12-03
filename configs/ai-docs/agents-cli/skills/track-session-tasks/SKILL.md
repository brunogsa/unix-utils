---
name: track-session-tasks
description: "Create and update live session tasks from approved plans, approved work, or classified discoveries. Returns task IDs and state."
user-invocable: false
---

# Track session tasks

Accept the approved plan or task entries, the running CLI, and the requested state changes. Return task identifiers and resulting state. In Claude Code, write through the Task tools. In Codex, resolve the session scratchpad through [record-session-notes](../record-session-notes/SKILL.md) and update its `tasklist.md`.

## TaskList discipline

- [Instruction] **Leverage the tasklist proactively** whenever there are 2+ things to do.
  - [Why] Tracking open items keeps them visible while work proceeds.

- [Instruction] Seed the live tasklist from every approved plan before executing it, including a single task or a plan approved in chat.
  - [Why] The tasklist preserves the approved scope and progress across turns regardless of where the plan was written.

- [Instruction] In Codex, seed one live entry for each approved plan task, including gates and clarifications that produce no commit.
  - [Why] Combining approved tasks hides which outcomes have landed and which still block dependents.

- [Instruction] Use `<session scratchpad>/tasklist.md` as the sole live tasklist in Codex.
  - [Why] The HUD reads this session's file, so it reflects the same task state the agent sees.

- [Instruction] In Codex, treat "add to tasklist" from the user as a request to queue and execute work this session as prerequisites clear, unless the user explicitly defers it.
  - [Why] The user can queue dependent work without asking again when it becomes runnable.

- [Instruction] Keep Codex task headings in creation order.
  - [Why] The HUD uses heading order to break ties between tasks at the same execution priority.

  - [Example] Append each new heading with the next ID and edit existing entries in place.

- [Instruction] On request, use `open-in-tmux` to show Codex's full tasklist file in a side pane.
  - [Why] The HUD preview leaves details and past work in the file.

- [Instruction] In Claude Code, track work as a Task only if it produces one or more small, isolated commits of its own. Track smaller work as a Sub-Step under its parent.
  - [Why] A commit boundary keeps each Task reviewable on its own.

- [Instruction] In Codex, size work that changes the repo around one outcome with its own small, isolated commit or commits.
  - [Why] Without a commit boundary an AI fragments the plan into steps no reviewer can take one at a time.

  - [Example] Adding a command and migrating an independent caller get separate entries. Edits and checks for each outcome go under its entry as sub-steps.

- [Instruction] In Codex, split ad hoc work before starting into independently verifiable outcomes sized like [to-plan](../to-plan/SKILL.md) tasks.
  - [Why] An entry that spans several outcomes stays open after some are already delivered.

- [Instruction] Give each Codex task a completion condition in its plan or task description.
  - [Why] A named check lets the agent close the entry as soon as it satisfies its own outcome.

- [Instruction] Split an active Codex task's remaining work when it grows to cover multiple independently verifiable outcomes.
  - [Why] Splitting the remainder makes earned progress visible while the rest proceeds.

  - [Example] Keep the existing ID and history for the original outcome. Append IDs for the other outcomes and record any prerequisites with `**Blocked by**`.

- [Instruction] In Claude Code, build the task subject using the ID returned by `TaskCreate`.
  - [Why] The manual id is referenceable in chat immediately, and pinning the system id keeps later updates unambiguous.

  - [Example] Create ` <id>. <description>`, then use `TaskUpdate` to insert the system ID and category.

  - [Example] Final shape ` <id>. [#<returned-id>][<category>] <description>`. Default `[Task]`; also `[Feature]`, `[Spike]`, `[Debt]`, `[Refactor]`.

  - [Example] A `[Scout]`, `[Harness]` or `[Side]` subject adds its second mark after the category: ` 289. [#289][Harness][Recommended] LLD says isSupplementary is always present`.

- [Instruction] Store machine-checkable task state in Claude Code's task `metadata` field.
  - [Why] Metadata survives compaction and reads back as structured fields, so a resumed skill needn't re-parse prose.

- [Instruction] Write each Codex task heading with its ID, category, applicable priority, and title.
  - [Why] The HUD shows only the heading, so those labels make it usable on its own.

  - [Example] `### 12. [#12][Harness][Important] Enable advisor calls`, with commit IDs and other metadata below.

- [Instruction] Record each Codex task's status directly below its heading.
  - [Why] The HUD uses the status line as the source of truth.

  - [Example] `**Status**: in_progress` after a blank line. Status values are `pending`, `in_progress`, `completed`, `dropped`, and `canceled`. Omitted status means `pending`.

- [Instruction] Mark a Codex task `in_progress` when its work starts.
  - [Why] The HUD entry then reflects what the agent is actively working on.

- [Instruction] Mark a Codex task `completed` as soon as its completion condition passes and its commits land, if it has any.
  - [Why] Waiting until batch end makes finished tasks look open while later work proceeds.

- [Instruction] Record Codex task prerequisites as `**Blocked by**: #12, #13` below the status, before the description.
  - [Why] The HUD locks the task until every prerequisite has status `completed`.

- [Instruction] Sync Codex heading prefixes when a task or its prerequisites change.
  - [Why] The marks show progress in a collapsed tasklist.

  - [Example] `✓` for completed, `🔒` for open with unfinished prerequisites, `◼` for other in-progress tasks, and no prefix otherwise.

  - [Example] `### ✓ 24. [#24][Task] Append upcoming open task IDs to the clickable HUD summary`.

- [Instruction] Keep narrative findings, evidence, and decision rationale in the session scratchpad through [record-session-notes](../record-session-notes/SKILL.md).
  - [Why] Narrative in the TaskList taxes every turn; the scratchpad reads on demand (https://code.claude.com/docs/en/memory).

- [Instruction] Cross-reference the two surfaces by task id and file path - never duplicate the same content on both.
  - [Why] Content stored twice drifts into two versions on the next edit; a pointer keeps one source of truth.

- [Instruction] On a leveraged tasklist, execute each task via a pinned subagent using [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).
  - [Why] Inline execution burns the main window that compactions are rationed by.

- [Instruction] **Pick the pin per task** -- haiku when the dispatch prompt carries the exact content to place (trivial transform), sonnet when the subagent must compose or restructure under conventions.
  - [Why] Tier follows judgment required, not habit - haiku suffices when nothing is left to decide, at ~3x less than sonnet.

- [Instruction] Pick only a model the agent's frontmatter allows: omit `model` for a pinned agent or name one its `allowedModelOverrides:` lists; an unpinned type must name one outside its `deniedModels:`.
  - [Why] The model guard rejects other pins.
