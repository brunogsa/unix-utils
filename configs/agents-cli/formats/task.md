# Task entries

## Standalone breakdown

Use this exact template with one `###` entry per task. Number the tasks in execution order. A standalone breakdown has no other fields.

```markdown
# Task Breakdown: <title>

### 1. [Category] Task title (optional: sub-step; sub-step; sub-step)

**Depends on**:
- none | Task <N>

**Brief Description**: What needs to be done, in 1-2 lines.

**Testable Acceptance criteria**:
- What "done" looks like for this task, checkable without the session that wrote it.
```

Under `**Depends on**:`, use `- none` or one `- Task N` bullet per prerequisite. The dependency graph shows which tasks can run in parallel.

## Plan appendix

The [plan format](plan/FORMAT.md) extends the base entry under `# Appendix`. It defines the description length, fields for implementation, Gate and Clarify tasks, and links from the PR breakdown.

For optional status markers, follow [task-status-markers](../skills/task-status-markers/SKILL.md).
