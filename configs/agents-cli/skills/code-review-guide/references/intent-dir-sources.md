# Business-goal sources from the intent dir

Read the `.md` files in one intent directory for the business goal. Skip `broken-refs.md` because it holds a finding for the PR's author. Never call a tracker directly.

## Dir passed with `--intent-dir`

- Use the supplied directory as given.

## No dir passed

Pass the PR metadata and stack parents to [collect-review-intent](../../collect-review-intent/SKILL.md) and request the intent directory. Keep available sources on a partial fetch. Report the diagnostic and work directory on failure.

## Reading the dir

- List ticket, project and epic files first, then the PR's.

- If the directory has no intent files, use the PR metadata already read. Mark the business need unverified if no loaded source states it.

- Report unavailable sources from `failed-sources.json`.

- A missing or unreadable directory stops the guide with an error naming its path.
