# GitHub adapter

Transport is the `gh` CLI; see the [gh-cli-usage skill](../../gh-cli-usage/SKILL.md). Scope is GitHub Issues plus Projects v2, never Actions.

## Prerequisite token scope

Projects v2 calls need the `project` token scope (`read:project` for reads). Check with `gh auth status`.

When the scope is missing, stop and ask the user to run `gh auth refresh -s project` themselves. It opens a browser, so the agent cannot run it.

Check access: `gh auth status`. A non-zero exit returns `gh auth login` as the missing prerequisite; a missing `project` scope returns `gh auth refresh -s project`.

## Issue operations

- Read: `gh issue view <n|url> --json number,title,body,state,labels,assignees,milestone,url,projectItems --comments`.

- List or search: `gh issue list -R owner/repo --state all --search "<query>" --label <l> --json ...`.

- Create: `gh issue create -R owner/repo --title <t> --body-file - --label <l> --assignee @me`. Search for a duplicate first.

- Update: `gh issue edit` with `--add-label` or `--remove-label`, which change one label at a time and keep the others.

- Comment: `gh issue comment <n> --body-file -`.

- Close or reopen: `gh issue close <n>` or `gh issue reopen <n>`.

Manuals: https://cli.github.com/manual/gh_issue_create and https://cli.github.com/manual/gh_issue_edit.

## Projects v2

Status and priority live on the project as single-select fields, not on the issue. The caller names the project as owner plus number (for example owner `brunogsa`, number `1`); `--owner @me` works for the user's own.

1. Project node id: `gh project view <n> --owner <o> --format json --jq .id`.

2. Field ids and option ids: `gh project field-list <n> --owner <o> --format json`. Look them up at runtime, never hardcode them.

3. Add the issue: `gh project item-add <n> --owner <o> --url <issue-url> --format json --jq .id`. It returns the item id, or the existing one.

4. Set a field: `gh project item-edit --id <item-id> --project-id <project-node-id> --field-id <field-id> --single-select-option-id <option-id>`. One field per call, so a status plus a priority is two calls.

5. List items: `gh project item-list <n> --owner <o> --format json --limit <N>`. Keep it above `totalCount`; the default 30 drops the rest silently.

6. Find one issue's item: add `--jq '.items[] | select(.content.number==<n> and .content.repository=="<owner>/<repo>") | {id,status}'` to the list call.

Manuals: https://cli.github.com/manual/gh_project_item-edit and https://cli.github.com/manual/gh_project_item-add.

## Taxonomy, milestones, links and containers

| Operation | Call | Official doc |
|---|---|---|
| Read taxonomy: teams | unsupported: GitHub issues carry no team. Return `unsupported` | none |
| Read taxonomy: repos | `gh repo list <owner> --json name,url --limit <N>` | [gh repo list](https://cli.github.com/manual/gh_repo_list) |
| Read taxonomy: projects | `gh project list --owner <o> --format json --limit <N>` | [gh project list](https://cli.github.com/manual/gh_project_list) |
| Read taxonomy: milestones | `gh api --paginate 'repos/<o>/<r>/milestones?state=open'` | [milestones](https://docs.github.com/en/rest/issues/milestones#list-milestones) |
| Read taxonomy: labels | `gh label list -R <o>/<r> --json name,description --limit <N>`; GitHub labels are flat, with no groups | [gh label list](https://cli.github.com/manual/gh_label_list) |
| Milestone on create or update | `gh issue create --milestone <name>`, `gh issue edit --milestone <name>`, or `--remove-milestone` | [gh issue edit](https://cli.github.com/manual/gh_issue_edit) |
| Link blocked-by | get the blocker's numeric id with `gh api repos/<o>/<r>/issues/<blocking n> --jq .id`, then `gh api -X POST repos/<o>/<r>/issues/<blocked n>/dependencies/blocked_by -F issue_id=<id>` | [issue dependencies](https://docs.github.com/en/rest/issues/issue-dependencies) |
| Read blocked-by | `gh api --paginate repos/<o>/<r>/issues/<n>/dependencies/blocked_by --jq '.[] \| {number,html_url}'` | [issue dependencies](https://docs.github.com/en/rest/issues/issue-dependencies) |
| Repo description | read with `gh repo view <o>/<r> --json description,url`; write with `gh repo edit <o>/<r> --description <text>` | [gh repo edit](https://cli.github.com/manual/gh_repo_edit) |
| Project description | read with `gh project view <n> --owner <o> --format json --jq '{readme,shortDescription,url}'`; write the Markdown with `gh project edit <n> --owner <o> --readme <md>` | [gh project edit](https://cli.github.com/manual/gh_project_edit) |

`issue_id` is the issue's numeric `id`, not its `number` and not its `node_id`. The dependency calls return 422 or 403 on a rejected write; report it, never retry silently.

A repo description is one plain line, so a Markdown container description belongs in a Projects v2 readme. With only a repo as container, return `unsupported` for a multi-line description.

## Priority

Use the project's Priority single-select field when `field-list` shows one. Otherwise use a `priority:<level>` label. If neither exists, ask before creating either.

## Verify

After each write, re-read with `gh issue view`. Its `projectItems` field shows each project's `status`, so a Status change needs no extra call. For any other project field, such as Priority, use the item filter from step 6. After a relation or description write, re-read with the matching read call from the table above. Trust the re-read, not the write output.
