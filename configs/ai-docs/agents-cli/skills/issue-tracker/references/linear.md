# Linear adapter

Calls for each operation in `../SKILL.md`, using the Linear MCP plugin (`mcp__plugin_linear_linear__*`). Load the tools first with ToolSearch `select:<tool names>`.

## Read

- `get_issue` with the issue id (like `ABC-399`).

- `list_comments` for the same issue, because `get_issue` does not include comments.

## List and search

- `list_issues` with any of `assignee: "me"`, `query`, `project`, `includeArchived`.

- Results are paginated: when `hasNextPage` is true, pass the returned cursor to fetch the next page.

## Create and update

- `save_issue` creates when `id` is omitted (`team` is required) and updates when `id` is passed. Before creating, check `list_issues` for a duplicate.

- `priority` is a number: `0=None, 1=Urgent, 2=High, 3=Medium, 4=Low`.

- `labels` REPLACES the whole label set. Use `addLabels` to append and `removeLabels` to remove.

- Statuses and labels differ per team, so call `list_issue_statuses` and `list_issue_labels` for the issue's team before setting them.

## Comment

`save_comment` with `issueId` and `body`. The body is plain Markdown with real newlines, never `\n` escapes.

## Verify

Re-fetch with `get_issue` (and `list_comments` for a comment). Trust the re-fetch, not the `save_issue` response: on 5 of 58 writes (2026-10-14) the response echoed the old priority although the write had landed.
