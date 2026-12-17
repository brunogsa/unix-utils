---
name: task-breakdown
description: "Break a body of work into a prioritized, dependency-aware task breakdown, emitted as a .md artifact in the loader's scratchpad. USE when breaking work into tasks/subtasks, prioritizing or sequencing a backlog, or planning parallel work."
---

# Task Breakdown

Break a body of work into ordered, dependency-aware tasks, and emit the result as one standalone `.md` artifact.

This skill takes the work to break down from the conversation, a document, or whatever the caller supplies, and writes the artifact. The caller decides what consumes it: a tasklist, a plan, or an issue tracker.

A file survives compaction and passes to any consumer unchanged, which keeps this skill reusable from any flow.

## Cutting and ordering the tasks

Load [task-standards](../task-standards/SKILL.md) and apply its task shape, ordering, and category rules. List the tasks in the order its rules give, so position 1 runs first.

## Output artifact

Write the breakdown to `<scratchpad>/task-breakdown_<slug>.md` in your own scratchpad directory - derive a short kebab-case `<slug>` from the work - unless the caller names an output path. Report the resolved path back.

ALWAYS use this exact template, one `###` entry per task, numbered in execution order:

```markdown
# Task Breakdown: <title>

### 1. [Category] Task title (optional: sub-step; sub-step; sub-step)

**Depends on**:
- none | Task <N>

**Brief Description**: What needs to be done, in 1-2 lines.

**Testable Acceptance criteria**:
- What "done" looks like for this task, checkable without the session that wrote it.
```

Each entry carries what every consumer needs:

- the tasklist takes the category and title as its subject;
- an issue tracker takes the title, description, and acceptance criteria as an issue;
- a plan copies the entry into its Task Breakdown under the literal `# Appendix` heading, and each plan PR entry lists its tasks as `[Task N]` links to these headings.

Status markers, when a consumer adds them, follow [task-status-markers](../task-status-markers/SKILL.md).

Add no other fields. What a task unlocks, what can run in parallel, and why it sits where it does all follow from the numbering and the `Depends on` links.
