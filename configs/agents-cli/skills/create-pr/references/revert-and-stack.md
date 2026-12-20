# Revert steps and stack position

Read this before drafting a PR body. `pr-writer` loads it every dispatch, because both items below go into every description it writes.

## Revert steps

Every description carries the steps that undo the PR, in one collapsed `<details>` inside `## Changes`.

- Take the steps verbatim from the PR's plan entry when the entry has a revert-steps field.

- A PR with no plan, or an entry with no revert-steps field, gets steps derived from the diff.
  - Name the revert commit first.

  - Then name anything the diff shows must be undone with it, such as a flag to switch off or a config to restore.

  - A change the diff alone cannot undo, such as a data migration, gets a line saying so and naming what is missing, never an invented undo.

- Why: a reviewer judges how risky a merge is by how it is undone, and a description with no revert path leaves that question open.

## Stack position

Every description names the PR's place in its stack, as one bullet in `## Jira link`.

- Open the bullet with `PR <i> of <n>, base: <branch>`, the shape `scripts/check-pr-criteria.py check-body` matches.
  - Why: a reader of a stacked PR checks its position and its base before judging what it proves.

- With a plan, list the stack from the plan's PR breakdown, marking this PR.

- Without a plan, list it from the open PRs, found with `gh pr list`.

- When the open-PR lookup fails, write that the stack position is unknown, so review can raise a finding saying so.

- When the plan's PR breakdown and the open PRs disagree, the listing follows the plan, and review raises a plan-drift finding.

- A single-PR plan, or a PR with no stack, gets no stack bullet.

- An explicit `<parent>` arg still adds its `Stacks on #<parent>` bullet, per `parent-arg.md`.
