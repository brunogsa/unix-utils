## When this applies

Read this file when auto-solve is on, at each poll start and after every compaction.

- A standalone `/watch-pr` has auto-solve on unless the user passes `--no-auto-solve`, per "Usage" in `SKILL.md`.

- A watch that `address-pr-comments` started has the mode that run used.
  - Without `--auto` it is off: the watch addresses no thread, and the "Stop rules" section of `SKILL.md` says what it reports.

## Running address-pr-comments

- After verifying mergeability, check out the pinned PR head in the watch
  clone. Give [address-pr-comments](../../address-pr-comments/SKILL.md)
  `--auto --in-watch`, the pinned head and base, and the remaining watch
  round and push budget. It owns thread selection, changes, and verification.

- Use its completion result. An open thread with a final signed answer needs
  only human resolution. Outstanding trusted threads hold the CI step.
  Report excluded threads and their reasons separately.

- A run that pushes code spends one round of that PR, however many commits it pushed, per "Fix rounds" in `SKILL.md`.
  - Its commits join the diff-only review of the watch's fix commits.
  - Recheck branch mergeability on the new head before continuing. Before a
    stop, call `address-pr-comments --auto --in-watch --check-completion` for
    the read-only verification in [poll order](polling.md#poll-order-and-final-verification).

- Allow reply-only work after the fix-round cap. Pass a blocked thread result
  when the remaining work requires a push that the budget forbids.

## What the watch state records

The per-PR state in `scripts/watch_state.py` already holds `rounds_spent` and `reviewed_shas`, and a run that pushes code spends the first and adds its commits to the second.

`address_retries` counts consecutive errors and defaults to zero. Retry at
the next due poll and reset it after a verified read. On the second error settle
the PR red `review threads outstanding` and report the failed read. A stale
result due to a changed head or base restarts branch preflight.

A new comment makes a previously answered thread actionable again subject to
the same watch budget. Awaiting a human decision stays pending on each due
poll until a new comment or resolution arrives or the watch expires.
