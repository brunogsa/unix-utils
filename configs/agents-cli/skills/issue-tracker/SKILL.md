---
name: issue-tracker
description: Read, create, update, comment on or link issues in Linear, Jira or GitHub. Use for tickets, issue URLs, JQL searches, Jira transitions and review context, projects, milestones, labels, blocked-by links, project descriptions or GitHub Projects v2.
---

# Issue tracker

All three trackers support a common set of operations. Each tracker has a guide (its adapter) that lists the calls to use.

## Choose the tracker

The caller must specify `linear`, `jira` or `github`. Never infer the tracker from the key. Jira's `ACME-3160` and Linear's `ABC-399` follow the same pattern.

When the tracker is not named, ask the user. Under `--auto`, stop with an error naming the missing input (`tracker`).

`github` means GitHub Issues plus GitHub Projects v2, never GitHub Actions.

## Operations

| Operation | Accepted inputs | Returned result | Write effects |
|---|---|---|---|
| Check access | tracker | `ok`, or the missing prerequisite by name | none |
| Read taxonomy | tracker, kind (teams, containers, milestones or labels), optional parent (team or container) | each item's id, name and URL across all pages, plus the group name for each label | none |
| Read issue | tracker, issue id or URL | title, body, status, priority, labels, milestone, assignee, URL, and its comments | none |
| List or search issues | tracker, scope (team, container or repo), optional query, status, label, assignee | matching issues with the same fields as read, all pages | none |
| Create issue | tracker, scope, title, body, optional labels, milestone, assignee, priority | the new issue id and URL | checks for a duplicate before creating one issue |
| Update fields | tracker, issue id, any of title, body, status, priority, labels, milestone, assignee | the re-read issue | changes only the specified fields and keeps existing labels |
| Comment | tracker, issue id, Markdown body | the re-read comment list | adds one comment and notifies subscribers |
| Link blocked-by | tracker, blocked issue id, blocking issue id | the re-read blocked-by list of the blocked issue | adds one "blocked by" relation and keeps existing relations |
| Read blocked-by | tracker, issue id | the issues blocking it, each with id and URL | none |
| Read container description | tracker, container id or URL | the description as Markdown, plus the container URL | none |
| Update container description | tracker, container id, Markdown body | the re-read description | replaces the whole description |
| Verify | tracker, issue or container id, expected values | match or the differing fields | none |

A container groups issues in a Linear initiative or project, a Jira project or epic, or a GitHub repo or Projects v2 project. A milestone is a Linear project milestone, a Jira fix version or a GitHub milestone.

If the adapter says the tracker lacks a feature, return `unsupported` without writing anything. The caller must skip that step, report it and never invent a substitute.

Apply only changes the user authorized. Skip any update the user declines.

Verify every write by reading the result again, including relations and container descriptions. Trust that read because even a successful write can return stale values.

## Adapters

Read only the adapter for the named tracker.

- Linear: [references/linear.md](references/linear.md)

- Jira: [references/jira.md](references/jira.md)

- GitHub: [references/github.md](references/github.md)
