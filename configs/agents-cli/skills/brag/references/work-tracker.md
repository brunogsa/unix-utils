
## Issue tracker - Linear first, Jira if Linear is absent

Use Linear when its MCP tools load. If Linear is unavailable, use Jira with available credentials. Otherwise report "no tracker".

Make every read through the [issue-tracker skill](../../issue-tracker/SKILL.md), naming the tracker (`linear` or `jira`) in each call, because issue-tracker never guesses it.

### Linear

- Call issue-tracker's list operation twice with tracker `linear`, once with assignee `me` and once with creator `me`.
  - Pass each call `updatedAt: <start>`, `limit: 250` and `includeArchived: true`.

  - Request fields `id,title,url,status,statusType,createdAt,completedAt,canceledAt,assignee,createdBy,project,team`.

- When the invocation passed a saved Linear view URL (`/view/...`), also run the list with `customView: <url>` and the same `updatedAt`.

- A team URL with a `?filter=` parameter is not a saved view. Base64-decode that parameter, and apply its conditions (team, project, label) as list filters or in your script.

- Keep items only if `createdAt`, `completedAt` or `canceledAt` falls in range. Group them by that date.

- Read comments through issue-tracker's read operation (tracker `linear`), at most 20 items.
  - Read only items completed in range or created by the user.

  - Comments can document decisions and handoffs.

### Jira

- When issue-tracker reports the Jira environment variables unset, report "Jira env vars unset" and stop.

- Use issue-tracker's search operation with tracker `jira` and the query `(assignee = currentUser() OR reporter = currentUser()) AND updated >= "<start>" ORDER BY updated ASC`, with fields `summary,status,assignee,reporter,created,resolutiondate`.

- Keep items only if `created` or `resolutiondate` falls in range. Group them by that date.
