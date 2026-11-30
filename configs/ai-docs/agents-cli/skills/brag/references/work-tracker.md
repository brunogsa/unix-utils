
## Issue tracker - Linear first, Jira if Linear is absent

Use Linear when its MCP tools load; use Jira only when Linear is not available and `jira-validate-env` succeeds. Report "no tracker" otherwise.

### Linear

Tools: ToolSearch `select:mcp__plugin_linear_linear__list_issues,mcp__plugin_linear_linear__get_issue,mcp__plugin_linear_linear__list_comments`.

- Run `list_issues` twice - `assignee: "me"` and `creator: "me"` - each with `updatedAt: <start>`, `limit: 250`, `includeArchived: true`, and fields `id,title,url,status,statusType,createdAt,completedAt,canceledAt,assignee,createdBy,project,team`.

- When the invocation passed a saved Linear view URL (`/view/...`), also run `list_issues` with `customView: <url>` and the same `updatedAt`.

- A team URL with a `?filter=` parameter is not a saved view. Base64-decode that parameter, and apply its conditions (team, project, label) as `list_issues` filters or in your script.

- Keep an item only when `createdAt`, `completedAt` or `canceledAt` falls in the range; bucket by that date.

- Open `list_comments` only for items completed in range or created by the user, at most 20 items. The comments are where decisions and handoffs show.

### Jira

Tools: the `jira-cli` skill's `query-jira` (load the skill; `source ~/.claude/skills/jira-cli/scripts/jira-utilities.sh`).

- Run `jira-validate-env` first; on failure report "Jira env vars unset" and stop.

- Query `(assignee = currentUser() OR reporter = currentUser()) AND updated >= "<start>" ORDER BY updated ASC` with fields `summary,status,assignee,reporter,created,resolutiondate`.

- Keep an item only when `created` or `resolutiondate` falls in the range; bucket by that date.
