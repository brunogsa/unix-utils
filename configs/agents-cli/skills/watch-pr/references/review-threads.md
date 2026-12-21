## When this applies

Read this file when auto-solve is on, at each poll start and after every compaction.

- A standalone `/watch-pr` has auto-solve on unless the user passes `--no-auto-solve`, per "Usage" in `SKILL.md`.

- A watch started by `address-pr-comments` inherits its mode.
  - Without `--auto`, auto-solve is off. The watch addresses no threads. Follow "Stop rules" in `SKILL.md` for reporting.

## Running address-pr-comments

- After verifying mergeability, check out the pinned PR head in the watch clone.

  Give [address-pr-comments](../../address-pr-comments/SKILL.md) `--auto --in-watch`, the pinned head and base, and the remaining limits on rounds and pushes. It selects threads, makes changes and verifies them.

- Use its completion result. An open thread with a signed final answer needs only human resolution. Wait for outstanding trusted threads before checking CI. Report excluded threads and their reasons separately.

- A run that pushes code uses one round for that PR regardless of commit count. See "Fix rounds" in `SKILL.md`.
  - Its commits join the diff-only review of the watch's fix commits.
  - Recheck branch mergeability on the new head before continuing. Before stopping, call `address-pr-comments --auto --in-watch --check-completion` for the read-only verification in [poll order](../SKILL.md#poll-order-and-final-verification).

- Allow replies after the fix rounds run out. Report the thread as blocked if the remaining work requires a push that the watch limits prohibit.

## What the watch state records

When a run pushes code, count one round in `rounds_spent` and add its commits to `reviewed_shas` in the per-PR state in `scripts/watch_state.py`.

`address_retries` counts consecutive errors and defaults to zero. Retry at the next scheduled poll. Reset the count after a verified read.

On the second error, mark the PR settled red `review threads outstanding` and report the failed read. If the head or base changed, discard the stale result and repeat branch verification.

A new comment reopens work on a previously answered thread under the same watch limits.

If a thread needs a human decision, keep it pending at each due poll until a new comment arrives, someone resolves it or the watch expires.
