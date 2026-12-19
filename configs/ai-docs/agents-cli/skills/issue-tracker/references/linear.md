# Linear adapter

Calls for each operation in `../SKILL.md`, using the Linear MCP plugin (`mcp__plugin_linear_linear__*`). Load the tools first with ToolSearch `select:<tool names>`.

The names below are the plugin's live tool names, read from its ToolSearch schemas on 2026-12-19. The plugin dropped its old snake_case tools (`get_issue`, `save_issue`, `list_comments`, `save_comment`), so never call those.

Write tools take UUIDs. Resolve an identifier like `ABC-399` or a URL to its UUID with `RetrieveEntities` first.

## Check access

Run ToolSearch `select:mcp__plugin_linear_linear__RetrieveEntities`. When it returns no schema, the plugin is absent: return `linear plugin` as the missing prerequisite.

## Read taxonomy

- Teams: `ListTeams`.

- Containers: initiatives with `ListInitiativesInView` (`view: {type: "All"}`), projects with `ListProjects` (`view: {type: "Team", teamId}`, `{type: "Initiative", initiativeId}` or `{type: "All"}`).

- Milestones: `RetrieveEntities` on the project with `selectByType: {Project: {milestones: true}}`. The field is `milestones`, not `projectMilestones`.

- Labels: `ListIssueLabels` with `view: {type: "Team", team: {id}}` and `includeGroups: true`, so each label carries its group, such as `Application` or `Issue Type`.

- Every list returns at most 50 per call: page with `skip` until a page comes back short.

## Read

`RetrieveEntities` with `entities: [{type: "Issue", id: "ABC-399"}]` and `selectByType: {Issue: {title, description, status, priority, labels, projectMilestone, assignee, url, comments}}`, each field set to `true`.

## List and search

- `ListIssues` with a `view` (`Team`, `Project`, `ProjectMilestone` or `User`) and a `filter` such as `{"title": {"$contains": "<text>"}}`. Page with `skip` and `limit` (max 50).

- `SearchEntities` with `entityType: "Issue"` for a free-text query.

## Create and update

- `CreateIssue` with `title`, `team: {id}` or `{key}`, `description`, and any of `project: {id}`, `labels: [{name}]`, `milestone: {id}`, `assignee: {id}`, `priority`. Before creating, search for a duplicate.

- `UpdateIssue` with `issue: {id: <UUID>}` and only the fields to change. `milestone: {id}` sets the milestone and `milestone: null` clears it.

- `labels` on `UpdateIssue` is a delta: `[{type: "add", labels: [{name}]}]` or `type: "remove"`. Labels not named stay.

- `priority` is a number: `0=None, 1=Urgent, 2=High, 3=Medium, 4=Low`.

- `state` takes `{id}` from the team's statuses: `RetrieveEntities` on the team with `selectByType: {Team: {issueStates: true}}`.

- Assignee "me": `GetCurrentUser` returns the user id for `assignee: {id}`.

## Comment

`PostComment` with `target: {type: "Issue", id: <UUID>}` and `body` as plain Markdown with real newlines, never `\n` escapes.

## Blocked-by relations

- Write: `UpdateIssue` on the blocked issue with `issueRelations: [{isBlockedBy: <blocking issue UUID>}]`. Relations already on the issue stay.

- Read: `RetrieveEntities` with `selectByType: {Issue: {relations: true}}`. Each entry gives `relationType`, `direction` and the other `issue`; a blocked-by entry names the blocker as that issue.

## Container description

- Project read: `RetrieveEntities` with `selectByType: {Project: {content: true, url: true}}`. `content` is the full description; `description` is only a 255-character summary.

- Project write: `UpdateProject` with `project: {id}` and `content: [{type: "replace", value: <Markdown>}]`.

- Initiative: the same with `{Initiative: {content: true}}` to read and `UpdateInitiative` with `initiative: {id}` and `content` to write.

## Verify

Re-fetch with `RetrieveEntities`, selecting the fields the write changed (`comments`, `relations` or `content` included). Trust the re-fetch, not the write response: on 5 of 58 writes (2026-10-14) the response echoed the old priority although the write had landed.
