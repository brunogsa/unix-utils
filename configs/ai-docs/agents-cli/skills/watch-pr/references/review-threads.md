## When this applies

Read this file when auto-solve is on, at each poll start and after every compaction.

- A standalone `/watch-pr` has auto-solve on unless the user passes `--no-auto-solve`, per "Usage" in `SKILL.md`.

- A watch that `address-pr-comments` started has the mode that run used.
  - Without `--auto` it is off: the watch addresses no thread, and the "Stop rules" section of `SKILL.md` says what it reports.

## Which threads count as addressed

- Use [the address-pr-comments eligibility rules](../../address-pr-comments/references/self-ai-gate.md).
  A resolved thread is out of scope. An open thread remains unaddressed until its
  latest comment carries the skill's signature and comes from the developer's
  account. A later comment makes the thread eligible again, including a comment
  from the developer.

## Running address-pr-comments

- Check the PR out at its head commit first, each stack layer at its own head.
  Identify unaddressed threads opened by one of these authors:

    - the developer
    - an account whose `author_association` is `OWNER`, `MEMBER` or `COLLABORATOR`
    - a bot the repo installed, AI review bots included

  - Use the opening author's association or the repo's installed bot identity
    to establish trust. Leave threads with insufficient trust data out.

  - List every other unaddressed thread in the outcome block.

- Run `address-pr-comments --auto --in-watch` with an in-session allowlist of
  those thread IDs, bound to the repo, PR and head. If the PR head changes,
  refresh the allowlist before invoking. The allowlist limits which threads can
  drive changes. Every reply in each selected thread remains context.

  - `--in-watch` keeps that run from starting another watch and from asking anything, so the watch never waits on the developer.

- The next poll counts a signed reply as addressed once it is visible at the end
  of the thread.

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
