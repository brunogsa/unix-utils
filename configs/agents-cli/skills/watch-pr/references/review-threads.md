## When this applies

Use [saved progress](#saving-review-progress) for every commit review. Read the thread instructions at each poll start and after every compaction when auto-solve is on.

- A standalone `/watch-pr` has auto-solve on unless the user passes `--no-auto-solve`, per "Usage" in `SKILL.md`.

- A watch started by `address-pr-comments` inherits its mode.
  - Without `--auto`, auto-solve is off. The watch addresses no threads. Follow "Stop rules" in `SKILL.md` for reporting.

## Running address-pr-comments

- After verifying mergeability, check out the pinned PR head in the watch clone.

  Give [address-pr-comments](../../address-pr-comments/SKILL.md) `--auto --in-watch`, the pinned head and base, and the remaining limits on rounds and pushes. Pass the same review history and delivery receipts. It selects trusted threads, makes authorized changes and verifies them. Persist progress before edits and publication.

- Use its completion result. An open thread with a signed final answer needs only human resolution. Wait for outstanding trusted threads before checking CI. Report excluded threads and their reasons separately.

- A run that pushes code uses one round for that PR regardless of commit count. See "Fix rounds" in `SKILL.md`.
  - Its commits join the diff-only review of the watch's fix commits.
  - Recheck branch mergeability on the new head before continuing. Before stopping, call `address-pr-comments --auto --in-watch --check-completion` for the read-only verification in [poll order](../SKILL.md#poll-order-and-final-verification).

- Allow replies after the fix rounds run out. Report the thread as blocked if the remaining work requires a push that the watch limits prohibit.

## Saving review progress

Use the [state module](../scripts/watch_state.py) for every update. Before assessment create `review_progress` with `record` and `replies` for that PR. Coordinate thread and commit coverage together, including commit review with auto-solve off.

Pin the intended assignment and base separately. Preserve thread IDs, marks, evidence, checks, attempted commits and receipts across polls and `start_new_watch`.

Serialize read, compare and replacement per PR. Call `read_state(folder, pr_key)` before every transition. For new work initialize the [shared record](../../dispatch-and-verify-agents/SKILL.md) and empty replies. Reconcile earlier evidence before initializing older watches.

Call `review_decision(state, expected_assignment=assignment, actual_revision=revision)` with independently expected work and measured HEAD. Bind exact drafts to revision evidence and recheck every changed draft. Apply the shared decision under [reviewer standards](../../reviewer-standards/SKILL.md). Save accepted transitions with `write_state(folder, pr_key, state)` before effects and after receipts.

On conflict, `WatchStateError`, lost proof or write failure, hold dependent actions. Reconcile against the latest durable history, live commits and threads. Resume the same review and pending round. Polls spend no assessment. Each new assessment after changes advances the review once. Recheck changed inputs before reusing approval. Preserve earlier IDs and attempts. Hold incompatible scope changes for reconciliation.

Key `replies` by source comment ID. Save the exact signed `draft`, `delivery: draft` and null `reply_id`. Persist `uncertain` before sending. Record `posted` with a nonempty string `reply_id` on verified delivery.

Keep [publication checks](../../address-pr-comments/SKILL.md) and persist the retry count. Skip posted replies. Reconcile uncertain delivery against the live thread, author, target and exact body. Preserve the draft. Hold ambiguity. Retry only after proving absence and satisfying the caller's freshness and retry rules.

## What the watch state records

When a run pushes code, count one round in `rounds_spent` and add its commits to `reviewed_shas` in the per-PR state in `scripts/watch_state.py`.

`address_retries` counts consecutive errors and defaults to zero. Retry at the next scheduled poll. Reset the count after a verified read. Count only address errors here. Review stalls, polling and build work have separate histories.

On the second error, mark the PR settled red `review threads outstanding` and report the failed read. If the head or base changed, discard the stale result and repeat branch verification.

A new comment reopens work under the same watch limits. Preserve earlier receipts and recovery. Reuse the defect ID when evidence matches.

If a thread needs a human decision, keep it pending at each due poll until a new comment arrives, someone resolves it or the watch expires.
