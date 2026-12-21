---
name: jira-cli
description: "Create, query, update, link, and transition Jira issues via the Atlassian REST API. USE for any Jira task: creating issues, linking tickets, JQL searches, status transitions, fetching context for code reviews."
user-invocable: false
---

# Jira CLI

Use `~/unix-utils/configs/agents-cli/scripts/jira/jira.py` for all Jira API operations.

## Setup

Run each operation as a `jira.py` subcommand. No shell setup script is required.

```bash
~/unix-utils/configs/agents-cli/scripts/jira/jira.py <subcommand> [arguments...]
~/unix-utils/configs/agents-cli/scripts/jira/jira.py --help
```

Set these environment variables before running a subcommand.

```bash
export JIRA_URL='https://yourcompany.atlassian.net'
export JIRA_EMAIL='your.email@company.com'
export JIRA_API_TOKEN='your-api-token'
```

If a required argument is missing, the subcommand prints usage instructions to stderr and exits with code 1. An unknown or missing subcommand exits with code 2.

## Scripts

- `~/unix-utils/configs/agents-cli/scripts/jira/jira.py` runs every subcommand below.

- `~/unix-utils/configs/agents-cli/scripts/jira/md-to-adf.py` converts Markdown to Atlassian Document Format JSON. Jira REST API v3 requires this format for rich-text fields.

## Subcommands

### Authentication & Common

- `jira.py jira-validate-env` validates the required environment variables.

- `jira.py jira-api-request <method> <endpoint> [json-body]` makes an authenticated request and prints the response body even on an HTTP error.

- `jira.py jira-check-error` reads the piped response. It prints errors to stderr and exits 1 on failure. Otherwise it echoes the response.

### Query

- `jira.py query-jira "<JQL>" [maxResults] [fields]` searches issues via JQL.

### Issue CRUD

- `jira.py get-jira-issue <key> [fields]` gets an issue by key.

- `jira.py create-jira-issue <project> <type> <summary> [json-fields]` creates an issue.

- `jira.py update-jira-issue <key> <json-fields>` updates an issue.

- `jira.py upsert-jira-issue <project> <type> <summary> [json-fields]` updates the issue with a matching summary or creates one if none matches. It prints the key to stdout.
  - If Jira rejects either operation, the command exits with code 1 and prints no key.

- `jira.py delete-jira-issue <key> [--delete-subtasks]` deletes an issue.

### Links

- `jira.py get-jira-links <key> [--raw]` gets all links for an issue.

- `jira.py link-jira-issues <source> <link-type> <target>` creates a link in the direction `SOURCE --[type]--> TARGET`.

- `jira.py delete-jira-link <link-id>` deletes a link by ID.

- `jira.py bulk-link-jira-issues <link-type> <source> <target1> [target2] ...` links one source to many targets.

### Transitions

- `jira.py get-jira-transitions <key>` lists available transitions.

- `jira.py transition-jira-issue <key> <transition-id>` moves the issue to a new status.

### Review Context

- `jira.py fetch-jira-review-context <jira-url|issue-key>` fetches the issue summary, description and immediate parent as Markdown.

### Markdown -> ADF (Jira REST API v3 rich-text)

Jira REST API v3 expects ADF JSON for `description` and other rich-text fields. Convert Markdown before submitting it.

- `jira.py md-to-adf <md-file | ->` converts a Markdown file or stdin (`-`) to ADF JSON on stdout.

- `jira.py create-jira-issue-from-md <project> <type> <summary> <md-file> [extra-fields-json]` works like `create-jira-issue` and reads the description from a Markdown file.

- `jira.py update-jira-issue-from-md <key> <md-file> [extra-fields-json]` works like `update-jira-issue` and reads the description from a Markdown file.

Pass `extra-fields-json` as a JSON object. The command merges it into the request body so you can set labels, parent or duedate alongside the description.

## Link Types

- `"Blocks"` means the source blocks the target.

- `"Parent-Child"` means the source is the parent of the target.

- `"Relates"` indicates a general relation.

## Examples

```bash
jira=~/unix-utils/configs/agents-cli/scripts/jira/jira.py

"$jira" create-jira-issue PROJ Story "My story" '{"parent":{"key":"PROJ-100"},"labels":["team-a"]}'
"$jira" link-jira-issues "PROJ-100" "Blocks" "PROJ-101"
"$jira" bulk-link-jira-issues "Parent-Child" PROJ-100 PROJ-101 PROJ-102 PROJ-103
"$jira" get-jira-links PROJ-101

# Create from a markdown description file:
"$jira" create-jira-issue-from-md PROJ Task "Foo task" task-desc.md \
  '{"parent":{"key":"PROJ-100"},"labels":["team-a"],"duedate":"2026-07-06"}'

# Update an existing issue's description:
"$jira" update-jira-issue-from-md PROJ-123 task-desc-v2.md
```
