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

Use the [state module](../scripts/watch_state.py) for thread and commit reviews, including commit review with auto-solve off. Serialize updates per PR. Call `read_state(folder, watch_key)` before each transition. Reconcile evidence from older watches before initializing missing history.

For the first review, initialize `review_progress` with the [shared record](../../dispatch-and-verify-agents/SKILL.md) in `record` and an empty `replies` map. Pin the intended assignment and base independently. Include source comment IDs in the thread scope.

Call `review_decision(state, expected_assignment=assignment, actual_revision=revision)` with the intended assignment and measured revision. Bind exact drafts to revision evidence and recheck every changed draft. Follow [reviewer standards](../../reviewer-standards/SKILL.md). Save each transition with `write_state(folder, watch_key, state)` before acting and after receiving proof.

- Resume `pending` in the same round. Add missing rulings and checks without replacing earlier evidence. Append requested challenge or recovery evidence to the latest failed round before deciding again.

- Keep the review ID, defect IDs, attempts and stall counts through repairs. Save the repaired revision and next pending round together when `can_review` permits. Polls spend no assessment.

- Hold dependent actions on conflict, `WatchStateError`, lost proof or write failure. Reread saved state and reconcile it with live commits and threads before retrying. Recheck changed inputs.

## Starting another assignment

Require `review_decision` to return `pass` for the saved assignment before switching. Hold unrelated comments while the result is `pending`, `fail` or `blocked`, even at the review limit. Reconcile stale rulings and missing checks before proceeding.

Match notifications against active and completed reviews first. A replay resumes outstanding work and cannot authorize another repair or reply. A new assignment needs a fresh `review_id` and an unused pair of scope and revision. A new source comment can change scope at the same head.

In one write, append the exact saved `review_progress.record` to `review_progress.completed_records` in order, then replace `record` with the new assignment and its pending first round. Treat an absent list as empty. Keep all earlier approvals, replies and watch counters.

Across polls and `start_new_watch`, preserve all of `review_progress`, including thread IDs, marks, evidence, attempted commits and receipts. Only a [new watch window](../SKILL.md#starting-a-watch) renews watch limits.

## Tracking replies

Key `replies` by source comment ID. Save the exact signed `draft`, `delivery: draft` and null `reply_id`. Persist `uncertain` before sending. Record `posted` with a nonempty string `reply_id` on verified delivery.

Keep [publication checks](../../address-pr-comments/SKILL.md) and persist the retry count. Skip posted replies. Reconcile uncertain delivery against the live thread, author, target and exact body. Preserve the draft. Hold ambiguity. Retry only after proving absence and satisfying the caller's freshness and retry rules.

## What the watch state records

When a run pushes code, count one round in `rounds_spent` and add its commits to `reviewed_shas` in the per-PR state in `scripts/watch_state.py`.

`address_retries` counts consecutive address errors and defaults to zero. Retry at the next scheduled poll. Reset it to zero only after a successful read in a later poll. Save the later `previous_poll_ended_at` in the same write. Never roll back `rounds_spent` or `last_push` within the window.

On the second error, mark the PR settled red `review threads outstanding` and report the failed read. If the head or base changed, discard the stale result and repeat branch verification.

A new comment reopens work under the same watch limits. Reuse the defect ID when evidence matches.

If a thread needs a human decision, keep it pending at each due poll until a new comment arrives, someone resolves it or the watch expires.
