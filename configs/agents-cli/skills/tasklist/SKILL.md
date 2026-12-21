---
name: tasklist
description: "Use for tasklist requests or two or more tasks, before recording or dispatching work. Create or update live session tasks and return IDs and status."
user-invocable: false
---

# Tasklist

Accept the approved plan or task entries, the running CLI, and the requested state changes. Return task identifiers and resulting state.

- [Instruction] Read [references/claude-code.md](references/claude-code.md) before changing tasks when running under Claude Code.
  - [Why] It holds the Task tool calls and subject shape that only Claude Code uses.

- [Instruction] Read [references/codex.md](references/codex.md) before changing tasks when running under Codex.
  - [Why] It holds the tasklist CLI commands that own the Codex file format.

## TaskList discipline

- [Instruction] **Use the tasklist** whenever you have two or more things to do.
  - [Why] Tracking open items keeps them visible while work proceeds.

- [Instruction] Before starting an approved plan, create one live tasklist entry per plan task. This includes single-task plans and plans approved in chat.
  - [Why] Separate entries show which parts of the approved plan are complete across turns.

- [Instruction] Use [task-breakdown](../task-breakdown/SKILL.md) when work lacks task boundaries or an open task grows to cover multiple outcomes.
  - [Why] A combined entry hides which outcomes are complete and which dependencies still block the goal.

  - [Example] Split “Pass all metrics” into capturing the baseline, passing coverage, static checks, mutation testing, and verifying the final report.

  - [Example] The baseline task closes when its report is saved, even if it records failures. The final pinned run waits for the three check tasks.

- [Instruction] Load [task-standards](../task-standards/SKILL.md) before creating, splitting, or classifying a task.
  - [Why] It defines task format, order, categories, priorities and how to route discoveries wherever you record tasks.

- [Instruction] Mark a task `in_progress` when its work starts.
  - [Why] The task view then reflects what the agent is actively working on.

- [Instruction] Mark a task `completed` as soon as its completion condition passes and its commits land, if it has any.
  - [Why] Waiting until batch end makes finished tasks look open while later work proceeds.

- [Instruction] Track each remaining step of a multi-step procedure as a `[Reminder]` and close it when complete. Reuse entries that already track the step.
  - [Why] Steps held only in conversation can disappear after compaction.

## Progress checkpoint

The checkpoint shows verified outcomes with evidence links, remaining work, and the current or next action. Use measured counts and their known totals. Effort estimates need a separate measure.

- [Instruction] Show the state of each milestone in the progress checkpoint when a goal spans multiple milestones.
  - [Why] A reader can see which outcomes are verified and tell active work apart from blocked or paused work.

- [Instruction] **CRITICAL: Refresh the tasklist checkpoint** after a verified milestone, a material change to a blocker or next action, or a status request.
  - [Why] A task can stay open through several milestones, so its status alone hides how much work remains.

  - [Example] Baseline recorded (report link). Coverage paused after 10 of 12 suites passed (log link). Static and mutation queued. Final check waiting.

## Notes and execution

- [Instruction] Keep narrative findings, evidence, and decision rationale in the session scratchpad through [scratchpad](../scratchpad/SKILL.md).
  - [Why] Tasklist notes load every turn. Scratchpad notes load on demand (https://code.claude.com/docs/en/memory).

- [Instruction] Link the tasklist and scratchpad by task ID and file path. Never duplicate their contents.
  - [Why] An edit to one copy can leave the other out of date.

- [Instruction] When using a tasklist, run each task through a pinned subagent using [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).
  - [Why] Running tasks inline fills the main context window and forces earlier compaction.

- [Instruction] **Choose the model per task.** Use haiku when the prompt supplies the exact content for a trivial edit. Use sonnet to compose or restructure content under conventions.
  - [Why] When the task requires no judgment, haiku suffices and costs about a third as much as sonnet.

- [Instruction] For pinned agents, omit `model` or use a model in `allowedModelOverrides:`. For unpinned agents, specify a model outside `deniedModels:`.
  - [Why] The model guard rejects other pins.
