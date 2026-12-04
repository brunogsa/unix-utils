---
name: jira-cli
description: "Create, query, update, link, and transition Jira issues via the Atlassian REST API. USE for any Jira task: creating issues, linking tickets, JQL searches, status transitions, fetching context for code reviews."
user-invocable: false
---

# Jira CLI

Self-contained Jira API utilities. One executable, `~/unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.py`, takes each operation as its subcommand.

## Setup

Run each operation as a `jira.py` subcommand; nothing needs sourcing:

```bash
~/unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.py <subcommand> [arguments...]
~/unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.py --help
```

Required environment variables:

```bash
export JIRA_URL='https://yourcompany.atlassian.net'
export JIRA_EMAIL='your.email@company.com'
export JIRA_API_TOKEN='your-api-token'
```

A subcommand run without its required arguments prints its usage to stderr and exits 1. An unknown or missing subcommand exits 2.

## Scripts

- `~/unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.py` -- entry point for every subcommand below

- `~/unix-utils/configs/ai-docs/agents-cli/scripts/jira/md-to-adf.py` -- convert Markdown to Atlassian Document Format JSON (required by Jira REST API v3 for rich-text fields)

## Subcommands

### Authentication & Common

- `jira.py jira-validate-env` -- validate required env vars

- `jira.py jira-api-request <method> <endpoint> [json-body]` -- authenticated API caller; prints the response body even for an HTTP error status

- `jira.py jira-check-error` -- pipe a response into it to check for errors; exits 1 and prints them to stderr, else echoes the response

### Query

- `jira.py query-jira "<JQL>" [maxResults] [fields]` -- search issues via JQL

### Issue CRUD

- `jira.py get-jira-issue <key> [fields]` -- get issue by key

- `jira.py create-jira-issue <project> <type> <summary> [json-fields]` -- create issue

- `jira.py update-jira-issue <key> <json-fields>` -- update issue

- `jira.py upsert-jira-issue <project> <type> <summary> [json-fields]` -- create or update by summary match, printing the issue key on stdout.
  - A rejected update or create exits 1 and prints no key.

- `jira.py delete-jira-issue <key> [--delete-subtasks]` -- delete issue

### Links

- `jira.py get-jira-links <key> [--raw]` -- get all links for an issue

- `jira.py link-jira-issues <source> <link-type> <target>` -- create link (intuitive order: SOURCE --[type]--> TARGET)

- `jira.py delete-jira-link <link-id>` -- delete a link by ID

- `jira.py bulk-link-jira-issues <link-type> <source> <target1> [target2] ...` -- link one source to many targets

### Transitions

- `jira.py get-jira-transitions <key>` -- list available transitions

- `jira.py transition-jira-issue <key> <transition-id>` -- move issue to new status

### Review Context

- `jira.py fetch-jira-review-context <jira-url|issue-key>` -- fetch issue summary, description, and immediate parent as markdown

### Markdown -> ADF (Jira REST API v3 rich-text)

Jira REST API v3 expects `description` (and other rich-text fields) as ADF JSON, not markdown.

- `jira.py md-to-adf <md-file | ->` -- convert a markdown file (or stdin via `-`) to ADF JSON on stdout

- `jira.py create-jira-issue-from-md <project> <type> <summary> <md-file> [extra-fields-json]` -- like `create-jira-issue` but reads description from a markdown file

- `jira.py update-jira-issue-from-md <key> <md-file> [extra-fields-json]` -- like `update-jira-issue` but reads description from a markdown file

The `extra-fields-json` must be a JSON object; it is merged into the request body, so you can set labels, parent, duedate, etc. alongside the description.

## Link Types

- `"Blocks"` -- source blocks target

- `"Parent-Child"` -- source is parent of target

- `"Relates"` -- general relation

## Examples

```bash
jira=~/unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.py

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
