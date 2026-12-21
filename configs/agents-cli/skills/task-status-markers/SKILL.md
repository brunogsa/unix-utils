---
name: task-status-markers
description: "Status markers ([Doing]/[Done]/[Blocked]/[Deferred]/[Dropped]) for a numbered task or finding heading in a .md file. Trigger: marking progress on a plan task, review finding, or task-breakdown entry, or asking what a marker means."
user-invocable: true
---

# Task status markers

Use the same status markers across skills for every numbered `### N.` heading that names a unit of work in a `.md` file.

This includes `plan_<slug>.md` tasks, findings in verdicts or review reports, and `task-breakdown_<slug>.md` entries.

## Placement

Place the status **right after the number, before any other tag**, including a ticket ID, severity emoji or severity tag.

```markdown
### 3. [Doing][JIRA-123] Add the retry
### 1. [Done]🔴 [Important][refactor] Split the parser
```

Omit the marker until work starts.

Use one marker at a time. `[Blocked]` replaces `[Doing]`.

Edit the file to change status. Never commit a status change on its own.

## Semantics

- `[Doing]` - assigned for work this session and still awaiting verification that it is done.
- `[Done]` - finished and verified, with a commit when the work requires one.
- `[Blocked]` - work cannot continue because of something this session cannot resolve. Add a `**QUESTION:**` line saying what would let work resume.
- `[Deferred]` - postponed to a later session, still planned.
- `[Dropped]` - decided not to do at all. Pair it with a `**DECISION (Task N):**` line giving the reason.

If you committed part of the work and its status is anything except `[Done]`, revert incomplete commits first. Keep only commits that make sense on their own and match the status.

## Tasklist equivalents

The live tasklist has its own status field ([tasklist](../tasklist/SKILL.md)). When a heading and a tasklist entry track the same work, use this table to keep their statuses in sync.

| Marker | Tasklist status |
|---|---|
| none | `pending` |
| `[Doing]` | `in_progress` |
| `[Done]` | `completed` |
| `[Blocked]` | `pending`, with the blocker in the description |
| `[Deferred]` | `pending`, with "deferred" in the description |
| `[Dropped]` | `completed` in Claude Code, `canceled` in Codex |
