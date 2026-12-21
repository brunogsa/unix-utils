---
name: task-breakdown
description: "Break a body of work into a prioritized, dependency-aware task breakdown, emitted as a .md artifact in the loader's scratchpad. USE when breaking work into tasks/subtasks, prioritizing or sequencing a backlog, or planning parallel work."
---

# Task Breakdown

Use the conversation, a document, or other input the caller supplies. Break the work into tasks, order them by dependency, and write one standalone `.md` file.

The file survives compaction. The caller can reuse it unchanged in a tasklist, plan, or issue tracker.

## Cutting and ordering the tasks

Load [task-standards](../task-standards/SKILL.md) and apply its task shape, ordering, and category rules. List the tasks in the order its rules give, so position 1 runs first.

## Output artifact

Use the output path the caller names. Otherwise, derive a short kebab-case `<slug>` from the work and write `<scratchpad>/task-breakdown_<slug>.md` in your own scratchpad. Report the resolved path.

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

Each consumer uses the same entry.

- The tasklist uses the category and title as its subject.
- An issue tracker uses the title, description, and acceptance criteria to create an issue.
- A plan copies the entry into its Task Breakdown under the literal `# Appendix` heading. Each PR entry lists its tasks as `[Task N]` links to these headings.

Status markers, when a consumer adds them, follow [task-status-markers](../task-status-markers/SKILL.md).

Add no other fields. The numbering and `Depends on` links explain the order, which tasks can run in parallel, and which tasks must wait.
