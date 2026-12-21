## When this applies

Read this file when auto-solve is on, at each poll start and after every compaction.

- A standalone `/watch-pr` has auto-solve on unless the user passes `--no-auto-solve`, per "Usage" in `SKILL.md`.

- A watch started by `address-pr-comments` inherits its mode.
  - Without `--auto`, auto-solve is off. The watch addresses no threads. Follow "Stop rules" in `SKILL.md` for reporting.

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

When a run pushes code, count one round in `rounds_spent` and add its commits to `reviewed_shas` in the per-PR state in `scripts/watch_state.py`.

`address_retries` counts consecutive errors and defaults to zero. Retry at
the next due poll and reset it after a verified read. On the second error settle
the PR red `review threads outstanding` and report the failed read. A stale
result due to a changed head or base restarts branch preflight.

A new comment reopens work on a previously answered thread under the same watch budget.
If a thread needs a human decision, keep it pending at each due poll until a new comment arrives, someone resolves it or the watch expires.
