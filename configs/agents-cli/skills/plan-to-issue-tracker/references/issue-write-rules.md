# Issue Write Rules

Before the first tracker write, check how to format issue bodies, match existing issues and protect work in progress.

## Issue body

- Use the PR's title from the plan.

- For the body, copy the plan entries for the tasks listed in the PR's `**Tasks**:` field. Preserve their structure.

- Never paste in the plan's decision log, dependency graph or appendix. A tracker cannot carry them and the plan keeps them.

- Never substitute a body Acme's skills would suggest.

- For a `[Clarify]` issue, use the task's body entry and the heading text after `### N. ` as its title. Keep the `[Clarify]` tag.

## Idempotent re-run

Before creating an issue, check each PR in this order.

- **The PR has an `**Issue**:` field, or a legacy `**Linear**:` field until 2027-03-19.** Read that issue by the URL and treat it as the match. Never create a second one.

- **The field is absent.** Search by title within the chosen container, through issue-tracker's List or search issues, before creating anything.

- **The search finds one issue.** Treat it as the match and write its URL into the field.

- **The search finds none.** Create the issue.

- **The search finds several.** Ask the user which one is this PR's, listing each with its status.

- **Several matches under `--auto`.** Write nothing to that PR and report the candidates, since a wrong pick overwrites another issue.

A clarify issue matches in the same order, using the task's own `**Issue**:` field first, then a title search.

A tracker title can change. The URL in the plan still identifies the issue.

## Matched issue status

Read the matched issue's status before touching it.

- **Backlog, Todo, or another status before work starts.** Update it from the plan, or skip it when the plan's content already matches.

- **In Progress, In Review, Done, or a tracker's equivalent such as a closed GitHub issue.** Never assume and never overwrite.

- **Handing it back.** Flag the issue to the user with its URL and status, and write nothing to it.

Updating an issue from the plan can erase work that someone added in the tracker.

An unknown status counts as in flight. Hand it back.
