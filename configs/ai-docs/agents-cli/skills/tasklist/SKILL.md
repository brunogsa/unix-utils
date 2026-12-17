---
name: tasklist
description: "Create and update live session tasks from approved plans, approved work, or discoveries classified by task-standards. Returns task IDs and state."
user-invocable: false
---

# Tasklist

Accept the approved plan or task entries, the running CLI, and the requested state changes. Return task identifiers and resulting state.

- [Instruction] Read [references/claude-code.md](references/claude-code.md) before changing tasks when running under Claude Code.
  - [Why] It holds the Task tool calls and subject shape that only Claude Code uses.

- [Instruction] Read [references/codex.md](references/codex.md) before changing tasks when running under Codex.
  - [Why] It holds the tasklist CLI commands that own the Codex file format.

## TaskList discipline

- [Instruction] **Leverage the tasklist proactively** whenever there are 2+ things to do.
  - [Why] Tracking open items keeps them visible while work proceeds.

- [Instruction] Seed the live tasklist from every approved plan before executing it, one entry per plan task, including a single task or a plan approved in chat.
  - [Why] The tasklist preserves the approved scope and progress across turns; a combined entry hides landed outcomes.

- [Instruction] Use [task-breakdown](../task-breakdown/SKILL.md) when work lacks task boundaries or an open task grows to cover multiple outcomes.
  - [Why] A catchall entry hides which outcomes have landed and which dependencies still hold up the goal.

  - [Example] Split “Pass all metrics” into capturing the baseline, passing coverage, static checks, mutation testing, and verifying the final report.

  - [Example] The baseline task closes when its report is saved, even if it records failures. The final pinned run waits for the three check tasks.

- [Instruction] Load [task-standards](../task-standards/SKILL.md) before creating, splitting, or classifying a task.
  - [Why] It owns task shape, ordering, categories, priority marks, and discovery routing for every surface that records tasks.

- [Instruction] Mark a task `in_progress` when its work starts.
  - [Why] The task view then reflects what the agent is actively working on.

- [Instruction] Mark a task `completed` as soon as its completion condition passes and its commits land, if it has any.
  - [Why] Waiting until batch end makes finished tasks look open while later work proceeds.

## Progress checkpoint

The checkpoint shows verified outcomes with evidence links, remaining work, and the current or next action. Use measured counts and their known totals. Effort estimates need a separate measure.

- [Instruction] Show the state of each milestone in the progress checkpoint when a goal spans multiple milestones.
  - [Why] A reader can see which outcomes are verified and tell active work apart from blocked or paused work.

- [Instruction] **CRITICAL: Refresh the tasklist checkpoint** after a verified milestone, a material change to a blocker or next action, or a status request.
  - [Why] A task can stay open through several milestones, so its status alone hides how much work remains.

  - [Example] Baseline recorded (report link). Coverage paused after 10 of 12 suites passed (log link). Static and mutation queued. Final check waiting.

## Notes and execution

- [Instruction] Keep narrative findings, evidence, and decision rationale in the session scratchpad through [scratchpad](../scratchpad/SKILL.md).
  - [Why] Narrative in the tasklist taxes every turn; the scratchpad reads on demand (https://code.claude.com/docs/en/memory).

- [Instruction] Cross-reference the two surfaces by task id and file path - never duplicate the same content on both.
  - [Why] Content stored twice drifts into two versions on the next edit; a pointer keeps one source of truth.

- [Instruction] On a leveraged tasklist, execute each task via a pinned subagent using [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md).
  - [Why] Inline execution burns the main window that compactions are rationed by.

- [Instruction] **Pick the pin per task** -- haiku when the dispatch prompt carries the exact content to place (trivial transform), sonnet when the subagent must compose or restructure under conventions.
  - [Why] Tier follows judgment required, not habit - haiku suffices when nothing is left to decide, at ~3x less than sonnet.

- [Instruction] Pick only a model the agent's frontmatter allows: omit `model` for a pinned agent or name one its `allowedModelOverrides:` lists; an unpinned type must name one outside its `deniedModels:`.
  - [Why] The model guard rejects other pins.
