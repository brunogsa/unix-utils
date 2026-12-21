---
name: tasklist
description: "Use for tasklist requests or two or more tasks, before recording or dispatching work. Create or update live session tasks and return IDs and status."
user-invocable: false
---

# Tasklist

Use the approved plan or task entries, the current CLI, and the requested changes. Return each task’s ID and resulting state.

- [Instruction] Read [references/claude-code.md](references/claude-code.md) before changing tasks when running under Claude Code.
  - [Why] It explains which Task tools to call and how Claude Code formats task subjects.

- [Instruction] Read [references/codex.md](references/codex.md) before changing tasks when running under Codex.
  - [Why] The tasklist CLI preserves the Codex file format.

## TaskList discipline

- [Instruction] **Use the tasklist** whenever you have two or more things to do.
  - [Why] Tracking open items keeps them visible while work proceeds.

- [Instruction] Before starting an approved plan, create one live tasklist entry per plan task. This includes single-task plans and plans approved in chat.
  - [Why] Separate entries show which parts of the approved plan are complete across turns.

- [Instruction] Use [task-breakdown](../task-breakdown/SKILL.md) when the work has no defined tasks yet or an open task grows to cover multiple outcomes.
  - [Why] A combined entry hides which outcomes are complete and which dependencies still block the goal.

  - [Example] Split “Pass all metrics” into five tasks. Record the baseline, pass the coverage check, pass static checks, pass mutation testing, and verify the final report.

  - [Example] The baseline task closes when its report is saved, even if it records failures. The final pinned run waits for the three check tasks.

- [Instruction] Load [task-standards](../task-standards/SKILL.md) before creating, splitting, or classifying a task.
  - [Why] It explains how to write, order and prioritize tasks and where to record issues you find.

- [Instruction] Mark a task `in_progress` when its work starts.
  - [Why] Readers can tell which tasks have started.

- [Instruction] Mark a task `completed` as soon as you verify its result and finish any required commits.
  - [Why] Waiting until batch end makes finished tasks look open while later work proceeds.

- [Instruction] For each remaining step in a multi-step procedure, reuse an existing entry or add a `[Reminder]`. Close the entry when the step is complete.
  - [Why] Steps mentioned only in chat can disappear when the session history gets summarized.

## Progress checkpoint

Show verified results with links to the evidence, remaining work, and the current or next action. Report actual counts with known totals. Measure estimated effort separately.

- [Instruction] Show the state of each milestone in the progress checkpoint when a goal spans multiple milestones.
  - [Why] A reader can see which outcomes are verified and tell active work apart from blocked or paused work.

- [Instruction] **CRITICAL: Refresh the tasklist checkpoint** whenever you verify a milestone, whenever a blocker or next action changes significantly, and whenever someone asks for a status update.
  - [Why] A task can stay open through several milestones, so its status alone hides how much work remains.

  - [Example] Baseline recorded (report link). Coverage paused after 10 of 12 suites passed (log link). Static and mutation queued. Final check waiting.

## Notes and execution

- [Instruction] Use [scratchpad](../scratchpad/SKILL.md) to record what you found, the evidence, and why you made each decision in the session scratchpad.
  - [Why] Tasklist notes load every turn. [Scratchpad notes load on demand](https://code.claude.com/docs/en/memory).

- [Instruction] Link the tasklist and scratchpad by task ID and file path. Never duplicate their contents.
  - [Why] An edit to one copy can leave the other out of date.

- [Instruction] When using a tasklist, run each task through a pinned subagent using [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).
  - [Why] Doing every task in the main chat fills its context window and forces an earlier summary.

- [Instruction] **Choose the model per task.** Use haiku when the prompt supplies the exact content for a trivial edit. Use sonnet to compose or restructure content under conventions.
  - [Why] When the task requires no judgment, haiku suffices and costs about a third as much as sonnet.

- [Instruction] For pinned agents, omit `model` or use a model in `allowedModelOverrides:`. For unpinned agents, specify a model outside `deniedModels:`.
  - [Why] The model guard rejects any other model choice.
