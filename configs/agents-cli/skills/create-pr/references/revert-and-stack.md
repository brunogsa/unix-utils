# Revert steps and stack position

Read this before drafting a PR body. `pr-writer` loads it on every dispatch to determine the revert steps and stack position.

## Revert steps

In every description, put the steps to undo the PR in one collapsed `<details>` inside `## Changes`.

- Take the steps verbatim from the PR's plan entry when the entry has a revert-steps field.

- If there is no plan or the entry lacks a revert-steps field, work out the steps from the diff.
  - Name the revert commit first.

  - Then name anything the diff shows must be undone with it, such as a flag to switch off or a config to restore.

  - If the diff cannot tell you how to undo a change such as a data migration, state what is missing. Never invent a reversal.

- Reviewers need to know how to undo the change to assess merge risk.

## Stack position

Use one bullet in `## Jira link` to show the PR’s position in its stack.

- Start the bullet with `PR <i> of <n>, base: <branch>`. This is the format `scripts/check-pr-criteria.py check-body` expects.
  - Reviewers check the position and base of a stacked PR before judging what it proves.

- With a plan, list the stack from the plan's PR breakdown, marking this PR.

- Without a plan, list it from the open PRs, found with `gh pr list`.

- If the open-PR lookup fails, mark the stack position unknown so the reviewer can report the gap.

- If the plan's PR breakdown disagrees with the open PRs, follow the plan in the listing. The reviewer raises a plan-drift finding.

- A single-PR plan, or a PR with no stack, gets no stack bullet.

- If the caller supplied `<parent>`, still add the `Stacks on #<parent>` bullet as described in `parent-arg.md`.
