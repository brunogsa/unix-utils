# Jira adapter

Follow the caller's write approvals even when using a command directly. Skip any change the user declines.

## Check access

Before each operation, run `~/unix-utils/configs/agents-cli/scripts/jira/jira.py jira-validate-env` to check that the environment defines `JIRA_URL`, `JIRA_EMAIL` and `JIRA_API_TOKEN`. If validation fails, stop and report only the missing variable names. Never print or save credential values.

Use the same executable for every Jira API call. It needs no shell setup script.

```bash
~/unix-utils/configs/agents-cli/scripts/jira/jira.py <subcommand> [arguments...]
~/unix-utils/configs/agents-cli/scripts/jira/jira.py --help
```

## Operation mapping

Open the [Jira command reference](jira-commands.md) for operations or arguments missing below, error handling or examples.

| Operation | Jira subcommand |
|---|---|
| Read issue | `get-jira-issue <key> [fields]`, or `fetch-jira-review-context <url or key>` for summary, description and parent as Markdown |
| List or search | `query-jira "<JQL>" [maxResults] [fields]` |
| Create issue | `create-jira-issue <project> <type> <summary> [json-fields]`, or `create-jira-issue-from-md` for a Markdown description |
| Update fields | `update-jira-issue <key> <json-fields>`, or `update-jira-issue-from-md <key> <md-file>` for the description |
| Status change | `get-jira-transitions <key>`, then `transition-jira-issue <key> <transition-id>` |
| Comment | convert the Markdown with `md-to-adf`, then `jira-api-request POST /rest/api/3/issue/<key>/comment '{"body": <adf>}'` ([API doc](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-comments/#api-rest-api-3-issue-issueidorkey-comment-post)) |
| Verify | `get-jira-issue <key>` again after the write |

## Taxonomy, milestones, links and containers

| Operation | Jira call | Official doc |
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

- Rich-text fields need Atlassian Document Format (ADF). Use the `-from-md` subcommands or `md-to-adf` to convert Markdown to ADF.

- Change status through a transition. List transitions and choose the ID that leads to the desired status. A field update cannot change status.

- `fixVersions` is a list, and setting it replaces the list. Read the existing versions first and send them back with the change when they must stay.

- To change a project description, use plain text instead of ADF. You need the Administer Projects permission. Report any rejected change and never retry silently.

- Atlassian's docs leave the `Blocks` link direction ambiguous. Read the link back with `get-jira-links` and check the blocked issue shows "is blocked by" before trusting it.
