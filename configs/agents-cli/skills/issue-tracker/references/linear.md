# Linear adapter

Discover the installed Linear tools in the active client. Use the returned names and schemas for the operations below. Claude Code and Codex can expose different prefixes.

The tool names below come from the plugin's ToolSearch schemas on 2026-12-19.
Never call the removed snake_case tools (`get_issue`, `save_issue`, `list_comments`, `save_comment`).

Writing changes requires a UUID. For an identifier like `ABC-399` or a URL, first look up the UUID with `RetrieveEntities`.

## Check access

Look up `RetrieveEntities` in the active Linear connector without reading any issues. If the schema is missing, return `linear plugin` as the missing prerequisite.

- Claude Code uses ToolSearch `select:mcp__plugin_linear_linear__RetrieveEntities`.
- Codex lists the available Linear tools. Look for `RetrieveEntities`.

## Read taxonomy

- Teams: `ListTeams`.

- Containers: initiatives with `ListInitiativesInView` (`view: {type: "All"}`), projects with `ListProjects` (`view: {type: "Team", teamId}`, `{type: "Initiative", initiativeId}` or `{type: "All"}`).

- Milestones: `RetrieveEntities` on the project with `selectByType: {Project: {milestones: true}}`. The field is `milestones`, not `projectMilestones`.

- Labels: `ListIssueLabels` with `view: {type: "Team", team: {id}}` and `includeGroups: true`, so each label carries its group, such as `Application` or `Issue Type`.

- Each call returns at most 50 items. Use `skip` to request successive pages until one contains fewer items than requested.

## Read

`RetrieveEntities` with `entities: [{type: "Issue", id: "ABC-399"}]` and `selectByType: {Issue: {title, description, status, priority, labels, projectMilestone, assignee, url, comments}}`, each field set to `true`.

## List and search

- `ListIssues` with a `view` (`Team`, `Project`, `ProjectMilestone` or `User`) and a `filter` such as `{"title": {"$contains": "<text>"}}`. Page with `skip` and `limit` (max 50).

- `SearchEntities` with `entityType: "Issue"` for a free-text query.

## Create and update

- `CreateIssue` with `title`, `team: {id}` or `{key}`, `description`, and any of `project: {id}`, `labels: [{name}]`, `milestone: {id}`, `assignee: {id}`, `priority`. Before creating, search for a duplicate.

- `UpdateIssue` with `issue: {id: <UUID>}` and only the fields to change. `milestone: {id}` sets the milestone and `milestone: null` clears it.

- For `labels` on `UpdateIssue`, specify only the changes. Use `[{type: "add", labels: [{name}]}]` or `type: "remove"`. All other labels stay.

- Set `priority` using the numeric scale `0=None, 1=Urgent, 2=High, 3=Medium, 4=Low`.

- Set `state` to the `{id}` of a team status. Look up the statuses by calling `RetrieveEntities` on the team with `selectByType: {Team: {issueStates: true}}`.

- To assign the issue to "me", call `GetCurrentUser` for the user id to use in `assignee: {id}`.

## Comment

`PostComment` with `target: {type: "Issue", id: <UUID>}` and `body` as plain Markdown with real newlines, never `\n` escapes.

## Blocked-by relations

- Write: `UpdateIssue` on the blocked issue with `issueRelations: [{isBlockedBy: <blocking issue UUID>}]`. Relations already on the issue stay.

- Read: `RetrieveEntities` with `selectByType: {Issue: {relations: true}}`. Each entry gives `relationType`, `direction` and the other `issue`. For blocked-by entries, that issue is the blocker.

## Container description

- Project read: `RetrieveEntities` with `selectByType: {Project: {content: true, url: true}}`. `content` holds the full description. `description` holds only a 255-character summary.

- Project write: `UpdateProject` with `project: {id}` and `content: [{type: "replace", value: <Markdown>}]`.

- Read an initiative the same way using `{Initiative: {content: true}}`. To write, call `UpdateInitiative` with `initiative: {id}` and `content`.

## Verify

Re-fetch the changed fields with `RetrieveEntities`, including `comments`, `relations` or `content` as applicable. Trust the fresh read.
On 2026-10-14, 5 of 58 writes returned the old priority even though the changes took effect.
