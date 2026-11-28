## When this applies

Read this file when auto-solve is on, at each poll start and after every compaction.

- A standalone `/watch-pr` has auto-solve on unless the user passes `--no-auto-solve`, per "Usage" in `SKILL.md`.

- A watch that `address-pr-comments` started has the mode that run used.
  - Without `--auto` it is off: the watch addresses no thread, and the "Stop rules" section of `SKILL.md` says what it reports.

## Which threads count as addressed

- A thread is addressed only when one of these holds:
  - it is resolved
  - its last comment is from the developer's account
  - a code change was pushed for it and no comment is newer than that push

- Every other thread is unaddressed, including one posted before the watch started and never replied to, and one the developer opened that has no reply yet.

- A thread whose last comment is the traced reply to the developer's `AI?:` is addressed, and the watch does not rule it again until a new comment arrives on it.

## Running address-pr-comments

- Check the PR out at its head commit first, each stack layer at its own head, then run `address-pr-comments --auto --in-watch` on it.
  - Rule only on unaddressed threads from these authors:

    - the developer
    - an account whose `author_association` is `OWNER`, `MEMBER` or `COLLABORATOR`
    - a bot the repo installed, AI review bots included

  - List every other unaddressed thread open in the outcome block, unaddressed.

  - Why: any account that can comment would otherwise get code pushed with no developer approval, and GitHub returns `author_association` on every review comment.

  - `--in-watch` keeps that run from starting another watch and from asking anything, so the watch never waits on the developer.

- When that run answers an `AI?:` it ends the finding `SKIPPED (<answer summary>)` and posts the outcome as the thread's traced reply.
  - The next poll runs on schedule, and the thread counts as addressed.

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
