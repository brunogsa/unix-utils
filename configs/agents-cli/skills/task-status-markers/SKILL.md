---
name: task-status-markers
description: "Status markers ([Doing]/[Done]/[Blocked]/[Deferred]/[Dropped]) for a numbered task or finding heading in a .md file. Trigger: marking progress on a plan task, review finding, or task-breakdown entry, or asking what a marker means."
user-invocable: true
---

# Task status markers

One status convention for every numbered `### N.` heading that names a unit of work in a `.md` file, so every skill reads and writes the same marker.

It covers a `plan_<slug>.md` task, a finding in a verdict or review report, and a `task-breakdown_<slug>.md` entry.

## Placement

Status sits **right after the number, before any other tag** - a ticket ID, a severity emoji or a severity tag.

```markdown
### 3. [Doing][JIRA-123] Add the retry
### 1. [Done]🔴 [Important][refactor] Split the parser
```

Omit the marker in the initial state - a heading with no marker hasn't started.

Use a single value. `[Blocked]` *replaces* `[Doing]`, never stacks with it.

A status change is a file edit only, never a commit of its own.

## Semantics

- `[Doing]` - in progress this session: dispatched, not yet verified done.
- `[Done]` - finished and verified, with a commit when the work requires one.
- `[Blocked]` - waits on something this session cannot resolve. Pair it with a `**QUESTION:**` line naming what unblocks it.
- `[Deferred]` - postponed to a later session, still planned.
- `[Dropped]` - decided not to do at all. Pair it with a `**DECISION (Task N):**` line giving the reason.

Never leave partial work committed under a status other than `[Done]` that misdescribes it. Either the commits stand as coherent work, or revert them first.

## Tasklist equivalents

The live tasklist has its own status field ([tasklist](../tasklist/SKILL.md)). When a heading and a tasklist entry track the same work, keep them in step with this table:

| Marker | Tasklist status |
|---|---|
| none | `pending` |
| `[Doing]` | `in_progress` |
| `[Done]` | `completed` |
| `[Blocked]` | `pending`, with the blocker in the description |
| `[Deferred]` | `pending`, with "deferred" in the description |
| `[Dropped]` | `completed` in Claude Code, `canceled` in Codex |
