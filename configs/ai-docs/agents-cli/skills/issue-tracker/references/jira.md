# Jira adapter

Transport is the [jira-cli skill](../../jira-cli/SKILL.md). Call its subcommands as that skill documents them, and never call its scripts by path from here.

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

`jira-validate-env`. A non-zero exit returns `JIRA_URL, JIRA_EMAIL, JIRA_API_TOKEN` (the jira-cli skill's variables) as the missing prerequisite.

## Taxonomy, milestones, links and containers

| Operation | jira-cli call | Official doc |
|---|---|---|
| Read taxonomy: teams | unsupported: Jira has no native issue team. Return `unsupported` | none |
| Read taxonomy: projects | `jira-api-request GET '/rest/api/3/project/search?startAt=<n>'`, paging until `isLast` | [projects](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-projects/) |
| Read taxonomy: epics | `query-jira "project = <KEY> AND issuetype = Epic"` | [issue search](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/) |
| Read taxonomy: milestones | `jira-api-request GET /rest/api/3/project/<KEY>/versions` (all versions, unpaginated) | [project versions](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-project-versions/) |
| Read taxonomy: labels | `jira-api-request GET '/rest/api/3/label?startAt=<n>'`, paging until `isLast`; Jira labels are flat, with no groups | [labels](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-labels/) |
| Container on create | project key as the `<project>` argument; for an epic add `{"parent":{"key":"<EPIC>"}}` to the json fields | [issues](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) |
| Milestone on create or update | `{"fixVersions":[{"name":"<version>"}]}` in the json fields | [issues](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) |
| Link blocked-by | `link-jira-issues <blocking key> "Blocks" <blocked key>` | [issue links](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-links/) |
| Read blocked-by | `get-jira-links <key>`; keep the `Blocks` links whose other end blocks this issue | [issue links](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-links/) |
| Epic description | read with `fetch-jira-review-context <EPIC>`; write with `update-jira-issue-from-md <EPIC> <md-file>` | [issues](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issues/) |
| Project description | read with `jira-api-request GET /rest/api/3/project/<KEY>`; write with `jira-api-request PUT /rest/api/3/project/<KEY> '{"description":"<text>"}'` | [projects](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-projects/) |

## Notes

- Priority uses the instance's names (Highest, High, Medium, Low, Lowest). Confirm the instance's list before writing one.

- Updating `labels` replaces the field, so read the existing labels first and send them back with the change.

- Rich-text fields need ADF. The jira-cli skill converts Markdown to ADF through its `-from-md` subcommands and `md-to-adf`.

- Moving status is a transition, not a field update: list the transitions, then pick the id whose target is the wanted status.

- `fixVersions` is a list, and setting it replaces the list. Read the existing versions first and send them back with the change when they must stay.

- A project description is plain text, not ADF, and writing it needs the Administer Projects permission. A rejected write is reported, never retried silently.

- Atlassian's docs leave the `Blocks` link direction ambiguous. Read the link back with `get-jira-links` and check the blocked issue shows "is blocked by" before trusting it.
