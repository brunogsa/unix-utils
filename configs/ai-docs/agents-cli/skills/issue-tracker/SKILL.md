---
name: issue-tracker
description: Read, create, update, comment on or link issues in a named tracker (Linear, Jira, or GitHub Issues). Use for issue or ticket requests, pasted issue URLs, listing teams, projects, milestones or labels, blocked-by links, project descriptions, or GitHub Projects v2 requests such as adding an issue to a board.
---

# Issue tracker

One operation contract over three trackers. Each tracker has an adapter file with the exact calls.

## Choose the tracker

The caller always names the tracker: `linear`, `jira` or `github`. Never guess it from the key shape, because `ACME-3160` on Jira and `ABC-399` on Linear look the same.

When the tracker is not named, ask the user. Under `--auto`, stop with an error naming the missing input (`tracker`).

`github` means GitHub Issues plus GitHub Projects v2, never GitHub Actions.

## Operations

| Operation | Accepted inputs | Returned result | Write effects |
|---|---|---|---|
| Check access | tracker | `ok`, or the missing prerequisite by name | none |
| Read taxonomy | tracker, kind (teams, containers, milestones or labels), optional parent (team or container) | each item's id, name and URL, all pages; labels come with their group name | none |
| Read issue | tracker, issue id or URL | title, body, status, priority, labels, milestone, assignee, URL, and its comments | none |
| List or search issues | tracker, scope (team, container or repo), optional query, status, label, assignee | matching issues with the same fields as read, all pages | none |
| Create issue | tracker, scope, title, body, optional labels, milestone, assignee, priority | the new issue id and URL | creates one issue; checks for a duplicate first |
| Update fields | tracker, issue id, any of title, body, status, priority, labels, milestone, assignee | the re-read issue | changes only the fields passed; labels already on the issue stay |
| Comment | tracker, issue id, Markdown body | the re-read comment list | adds one comment and notifies subscribers |
| Link blocked-by | tracker, blocked issue id, blocking issue id | the re-read blocked-by list of the blocked issue | adds one "blocked by" relation; relations already there stay |
| Read blocked-by | tracker, issue id | the issues blocking it, each with id and URL | none |
| Read container description | tracker, container id or URL | the description as Markdown, plus the container URL | none |
| Update container description | tracker, container id, Markdown body | the re-read description | replaces the whole description |
| Verify | tracker, issue or container id, expected values | match or the differing fields | none |

A container groups issues: a Linear initiative or project, a Jira project or epic, a GitHub repo or Projects v2 project. A milestone is a Linear project milestone, a Jira fix version or a GitHub milestone.

Where an adapter marks a concept unsupported for its tracker, the operation returns `unsupported` and writes nothing. The caller skips that step and reports it, never inventing a substitute.

Verify means re-reading after every write, including a relation and a container description, and trusting the re-read, never the write response. A write response can echo stale values although the write landed.

## Adapters

Read only the adapter file for the named tracker, never the others.

- Linear: [references/linear.md](references/linear.md)

- Jira: [references/jira.md](references/jira.md)

- GitHub: [references/github.md](references/github.md)
