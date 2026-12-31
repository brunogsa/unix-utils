# Business-goal sources from the intent dir

Read the `.md` files in one intent directory for the business goal. Skip `broken-refs.md` because it holds a finding for the PR's author. Never call a tracker directly.

## Dir passed with `--intent-dir`

- Use the supplied directory as given.

## No dir passed

Pass the PR metadata and parent PRs in the stack to [collect-review-intent](../../../internal-skills/collect-review-intent/SKILL.md) and ask for the intent directory.

If only some sources load, keep the ones you received. If the request fails, report the error and the working directory.

## Reading the dir

- List the ticket, project and epic files before the PR files.

- If the directory has no intent files, use the PR metadata already read. Mark the business need unverified if no loaded source states it.

- Report unavailable sources from `failed-sources.json`.

- If the directory is missing or unreadable, stop and report its path in the error.
