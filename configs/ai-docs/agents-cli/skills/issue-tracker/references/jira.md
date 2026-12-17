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

## Notes

- Priority uses the instance's names (Highest, High, Medium, Low, Lowest). Confirm the instance's list before writing one.

- Updating `labels` replaces the field, so read the existing labels first and send them back with the change.

- Rich-text fields need ADF. The jira-cli skill converts Markdown to ADF through its `-from-md` subcommands and `md-to-adf`.

- Moving status is a transition, not a field update: list the transitions, then pick the id whose target is the wanted status.
