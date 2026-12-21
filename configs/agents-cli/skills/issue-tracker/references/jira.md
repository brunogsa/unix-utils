# Jira adapter

Use the [jira-cli skill](../../jira-cli/SKILL.md) and its documented subcommands. Never call its scripts by path from here.

## Before any call

Run `jira-validate-env` first to confirm the required environment variables are set.

## Operation mapping

| Operation | jira-cli subcommand |
|---|---|
| Read issue | `get-jira-issue <key> [fields]`, or `fetch-jira-review-context <url or key>` for summary, description and parent as Markdown |
| List or search | `query-jira "<JQL>" [maxResults] [fields]` |
| Create issue | `create-jira-issue <project> <type> <summary> [json-fields]`, or `create-jira-issue-from-md` for a Markdown description |
| Update fields | `update-jira-issue <key> <json-fields>`, or `update-jira-issue-from-md <key> <md-file>` for the description |
| Status change | `get-jira-transitions <key>`, then `transition-jira-issue <key> <transition-id>` |
| Comment | convert the Markdown with `md-to-adf`, then `jira-api-request POST /rest/api/3/issue/<key>/comment '{"body": <adf>}'` ([API doc](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-comments/#api-rest-api-3-issue-issueidorkey-comment-post)) |
| Verify | `get-jira-issue <key>` again after the write |

## Check access

If `jira-validate-env` exits with a non-zero code, report the jira-cli skill's required variables as missing (`JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN`).

## Taxonomy, milestones, links and containers

| Operation | jira-cli call | Official doc |
|---|---|---|
| Read taxonomy: teams | Jira has no built-in team field for issues. Return `unsupported` | none |
| Read taxonomy: projects | `jira-api-request GET '/rest/api/3/project/search?startAt=<n>'`, paging until `isLast` | [projects](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-projects/) |
| Read taxonomy: epics | `query-jira "project = <KEY> AND issuetype = Epic"` | [issue search](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/) |
| Read taxonomy: milestones | `jira-api-request GET /rest/api/3/project/<KEY>/versions` (all versions, unpaginated) | [project versions](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-project-versions/) |
| Read taxonomy: labels | `jira-api-request GET '/rest/api/3/label?startAt=<n>'`, requesting pages until `isLast`. Jira has no label groups | [labels](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-labels/) |
| Container on create | Pass the project key as `<project>`. For an epic, add `{"parent":{"key":"<EPIC>"}}` to the JSON fields | [issues](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) |
| Milestone on create or update | `{"fixVersions":[{"name":"<version>"}]}` in the json fields | [issues](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) |
| Link blocked-by | `link-jira-issues <blocking key> "Blocks" <blocked key>` | [issue links](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-links/) |
| Read blocked-by | `get-jira-links <key>`. Keep the `Blocks` links where the other issue blocks this one | [issue links](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-links/) |
| Epic description | read with `fetch-jira-review-context <EPIC>`. Write with `update-jira-issue-from-md <EPIC> <md-file>` | [issues](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) |
| Project description | read with `jira-api-request GET /rest/api/3/project/<KEY>`. Write with `jira-api-request PUT /rest/api/3/project/<KEY> '{"description":"<text>"}'` | [projects](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-projects/) |

## Notes

- Before setting a priority, check which names your Jira site uses (Highest, High, Medium, Low, Lowest).

- Updating `labels` replaces the field, so read the existing labels first and send them back with the change.

- Rich-text fields need Atlassian Document Format (ADF). The jira-cli skill converts Markdown to ADF through its `-from-md` subcommands and `md-to-adf`.

- Change status through a transition. List transitions and choose the ID that leads to the desired status. A field update cannot change status.

- `fixVersions` is a list, and setting it replaces the list. Read the existing versions first and send them back with the change when they must stay.

- To change a project description, use plain text instead of ADF. You need the Administer Projects permission. Report any rejected change and never retry silently.

- Atlassian's docs leave the `Blocks` link direction ambiguous. Read the link back with `get-jira-links` and check the blocked issue shows "is blocked by" before trusting it.
