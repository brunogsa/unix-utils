## When this applies

Read this file when auto-solve is on, at each poll start and after every compaction.

- A standalone `/watch-pr` has auto-solve on unless the user passes `--no-auto-solve`, per "Usage" in `SKILL.md`.

- A watch that `address-pr-comments` started has the mode that run used.
  - Without `--auto` it is off: the watch addresses no thread, and the "Stop rules" section of `SKILL.md` says what it reports.

## Running address-pr-comments

- At each poll, check out the PR head for this stack layer. Request [select-review-threads](../../select-review-threads/SKILL.md) for the repo, PR, head and login, with unattended trust checks enabled.

- List unaddressed exclusions and their reasons in the outcome block.

- Give `address-pr-comments --auto --in-watch` the selection and snapshot paths, digest, exclusions, provenance and head-bound trusted IDs. An empty trusted set has no work.

- Refresh the selection if the head or source snapshot changes. A stale handoff requires a fresh poll.

- The callee keeps the complete history of trusted threads and handles the selected batch without starting another watch. At the next poll the selector observes any replies or reopened conversations.

- A run that pushes code spends one round of that PR, however many commits it pushed, per "Fix rounds" in `SKILL.md`.
  - Its commits join the diff-only review of the watch's fix commits.

- A run that errors runs again at the next poll, per `references/push-and-conflicts.md`.

## What the watch state records

The per-PR state in `scripts/watch_state.py` already holds `rounds_spent` and `reviewed_shas`, and a run that pushes code spends the first and adds its commits to the second.

Two keys count the rest, and a missing key reads as zero.

- `address_retries` counts the runs that errored, so the second failure lists the PR's threads as open.

- `thread_reopens` counts, per thread, the reopens since the last code push to that PR, and a push clears it.

## Reopened threads

- A thread that reopens a second time with no code pushed between is listed open in the outcome block, with its URL.
  - It does not hold the watch, so the watch stops at that poll when nothing else holds it.

  - Rule it again only when a code push has cleared its count.
