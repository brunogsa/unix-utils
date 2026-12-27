## When this applies

Always [save commit reviews](#saving-review-progress). With auto-solve on, reread thread instructions each poll and after compaction.

- Standalone watches enable auto-solve unless given `--no-auto-solve`.

- Watches inherit `address-pr-comments` mode. Without `--auto`, skip threads and report per [stop rules](../SKILL.md#stop-rules).

## Running address-pr-comments

- Verify mergeability and check out the pinned head in the watch clone.

  Pass [address-pr-comments](../../address-pr-comments/SKILL.md) `--auto --in-watch`, pinned head and base, remaining rounds and pushes, review history and receipts. Require trusted threads and verified, authorized changes. Save before edits and publication.

- Use its completion result. Signed final answers await human resolution. Wait for outstanding trusted threads before CI. Report exclusions and reasons separately.

- Charge one [fix round](../SKILL.md#fix-rounds) per PR per poll with pushes. Include every commit in the diff-only fix review.
  - Recheck branch mergeability on the new head before continuing. Before stopping, call `address-pr-comments --auto --in-watch --check-completion` for the read-only verification in [poll order](../SKILL.md#poll-order-and-final-verification).

- Allow authorized replies after fix rounds run out. Respect [held assignments](#starting-another-assignment). Report prohibited pushes as blocked.

## Saving review progress

For each [state update](../scripts/watch_state.py), read `snapshot = read_state(folder, watch_key)` first. Build `state` on a deep copy. Reconcile older evidence before initializing missing history.

Save each transition before acting and each receipt after verification with `write_state(folder, watch_key, state, previous=snapshot)`. The writer compares the untouched snapshot under lock.

- Only `True` confirms a new write. Require the exact transition for the intended action. A poll update cannot [claim a reply](#tracking-replies).

- An identical proposal returns `False` even on replay. An unversioned save returns `None`, including initialization with a missing snapshot. Neither authorizes action.

- Hold dependent actions on replay, conflict, `WatchStateError`, missing proof, uncertainty or failed writes. Reload and reconcile saved evidence with live commits and threads.

  Before acting, recheck the independently pinned assignment and base, approval, freshness and permission.

### Resuming a review

For the first review, initialize `review_progress` with the [shared record](../../dispatch-and-verify-agents/SKILL.md) in `record` and an empty `replies` map. Pin the intended assignment and base independently. Include source comment IDs in the thread scope.

Call `review_decision(state, expected_assignment=assignment, actual_revision=revision)` with the intended assignment and measured revision. Bind exact drafts to revision evidence and recheck every changed draft. Follow [reviewer standards](../../reviewer-standards/SKILL.md).

- Resume `pending` in the same round. Add missing rulings and checks without replacing earlier evidence.

- Find the challenge or recovery ID in the latest failed round. Append only missing requests. Finish pending entries in place, preserving requests, evidence, round and verdict.

  Save the challenge decision and reason. Include the revised diagnosis and approach on acceptance. For recovery, change only `status` to `open`. Decide again.

  Never duplicate an ID or reopen a verified repair.

- Keep the review ID, defect IDs, attempts and stall counts through repairs. Save the repaired revision and next pending round together when `can_review` permits. Polls spend no assessment.

## Starting another assignment

Match source IDs and evidence against active, completed and held records. Resume replays without renewing allowances, even after renaming. Require a fresh `review_id` and unused scope and revision pair across all histories.

Switch only in these cases. Hold pending, incomplete or merely failing reviews in place.

- After verified `pass`, archive the approval in `review_progress.completed_records`.

- Archive `fail` in `review_progress.held_records` only after required checks pass, reviewers finish and every candidate gets a ruling. Require `blocked`, open IDs and only `The review allowance is exhausted` in `reasons`.

  Require a new trusted reply-only comment at the same pinned head. Verify a distinct scope from its source ID and evidence. Reject abusive requests, duplicates and anything that depends on the blocked fix. Hold doubts for human review.

Atomically append the exact saved `review_progress.record` to the chosen list and replace `record` with the new assignment and pending first round. Missing lists start empty.

Preserve both histories, replies and watch counters. Verify permission separately for each assignment.

Keep held IDs open and rounds spent across windows. Never repair, close or pass a held assignment or report its PR green. Continue watching independent PRs.

Across polls and `start_new_watch`, preserve all of `review_progress`, including thread IDs, marks, evidence, attempted commits and receipts. Only a [new watch window](../SKILL.md#starting-a-watch) renews watch limits.

## Tracking replies

Key `replies` by source comment ID. Save the exact signed `draft`, `delivery: draft`, null `reply_id` and `retries: 0`. Skip posted replies. Apply [publication and retry checks](../../address-pr-comments/SKILL.md) before every attempt.

Claim one comment and exact approved draft per [versioned write](#saving-review-progress). Only the caller receiving `True` for this claim may send once after rechecking permission and freshness. Claims expire on restart.

- For the initial send, change only `delivery` from `draft` to `uncertain`.

- On interruption or unclear delivery, check the live thread, author, target and exact body. Record a verified match without sending again. Hold ambiguity. Never restore `draft` or change the signed body.

- Retry only a confirmed transient failure after proving absence and ruling out an in-flight send. Require an unchanged head and unchanged open thread.

  Keep `uncertain` and claim the sole retry by increasing `retries` from zero to one before sending.

- For a new, existing or reconciled reply, require the GraphQL node `id` and `url` from [publication](../../address-pr-comments/SKILL.md). Save the URL with the receipt.

  Set `reply_id` to the reply's nonempty string `id` and `delivery` to `posted` together.

  Preserve spent retries even on failure or restart.

  Leave unsafe or failed retries pending. Report terminal failures as undeliverable.

## What the watch state records

When a run pushes code, count one round in `rounds_spent` and add its commits to `reviewed_shas` in the per-PR state in `scripts/watch_state.py`.

`address_retries` counts consecutive address errors and defaults to zero. Retry at the next scheduled poll. Reset it to zero only after a successful read in a later poll. Save the later `previous_poll_ended_at` in the same write. Never roll back `rounds_spent` or `last_push` within the window.

On the second error, mark the PR settled red `review threads outstanding` and report the failed read. If the head or base changed, discard the stale result and repeat branch verification.

A new comment follows [assignment checks](#starting-another-assignment) under the same watch limits. Reuse the defect ID when evidence matches.

If a thread needs a human decision, keep it pending at each due poll until a new comment arrives, someone resolves it or the watch expires.
