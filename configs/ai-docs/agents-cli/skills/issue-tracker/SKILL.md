---
name: issue-tracker
description: Read or write issues in a named tracker (Linear, Jira or GitHub Issues plus Projects v2) through one operation contract. Use for "open an issue", "create a ticket", "comment on the issue", "move to In Progress", "add to the project board", or a pasted Linear, Jira or GitHub issue URL. Writes: creates and updates issues, comments and project items in the named tracker.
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
| Read issue | tracker, issue id or URL | title, body, status, priority, labels, assignee, URL, and its comments | none |
| List or search issues | tracker, scope (team, project or repo), optional query, status, label, assignee | matching issues with the same fields as read, all pages | none |
| Create issue | tracker, scope, title, body, optional labels, assignee, priority | the new issue id and URL | creates one issue; checks for a duplicate first |
| Update fields | tracker, issue id, any of title, body, status, priority, labels, assignee | the re-read issue | changes only the fields passed; labels already on the issue stay |
| Comment | tracker, issue id, Markdown body | the re-read comment list | adds one comment and notifies subscribers |
| Verify | tracker, issue id, expected values | match or the differing fields | none |

Verify means re-reading the issue after every write and trusting the re-read, never the write response. A write response can echo stale values although the write landed.

## Adapters

Read only the adapter file for the named tracker, never the others.

- Linear: [references/linear.md](references/linear.md)

- Jira: [references/jira.md](references/jira.md)

- GitHub: [references/github.md](references/github.md)
