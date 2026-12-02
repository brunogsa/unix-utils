# Business-goal sources from the intent dir

The guide reads its business-goal sources from one intent dir: `.md` files, none of them `broken-refs.md`, which holds a finding body for the PR's author, not intent. It calls no tracker itself.

## Dir passed with `--intent-dir`

- Use that dir as given.

## No dir passed

Pass the PR metadata and stack parents to [collect-review-intent](../../collect-review-intent/SKILL.md) and request the intent directory. Keep available sources on a partial fetch. Report the diagnostic and work directory on failure.

## Reading the dir

- List ticket, project and epic files first, then the PR's.

- Use the PR metadata already read when the directory has no intent files. Mark the business need unverified when no loaded source states it, and report unavailable sources from `failed-sources.json`.

- A missing or unreadable directory stops the guide with an error naming its path.
