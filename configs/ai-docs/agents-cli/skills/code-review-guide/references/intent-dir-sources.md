# Business-goal sources from the intent dir

The guide reads its business-goal sources from one intent dir: `.md` files, none of them `broken-refs.md`, which holds a finding body for the PR's author, not intent. It calls no tracker itself.

## Dir passed with `--intent-dir`

- Use that dir as given.

## No dir passed

Run this after Step 2's stack walk, since the manifest needs the parents.

- Write `<work_dir>/intent-manifest.json` with `pr` `{title, body, branch}` from `pr.json`, `tickets` `[[tracker, KEY]]` and `parents` `[{title, body, tickets}]`, one per stack parent.
  - Take the tickets from `jq -r '.title, .body, (.headRefName | ascii_upcase)' <work_dir>/pr.json | ~/.claude/skills/code-review-pipeline/scripts/extract-issue-refs.py --known-prefixes-only`, never the PR text pasted into a shell command.

- Run `~/.claude/skills/code-review-pipeline/scripts/fetch-issue-context.py --intent-dir <work_dir>/intent --manifest <work_dir>/intent-manifest.json`.

- Read its exit codes per [`intent-fetch.md`](../../code-review-pipeline/references/intent-fetch.md), which also covers the `--follow-ups-only` second pass. Read it now.
  - Exit 4 keeps the sources that loaded. Exit 2 or 3 stops the guide with the error and work dir path.

## Reading the dir

- List ticket, project and epic files first, then the PR's.

- Use the PR metadata already read when the directory has no intent files. Mark the business need unverified when no loaded source states it, and report unavailable sources from `failed-sources.json`.

- A missing or unreadable directory stops the guide with an error naming its path.
