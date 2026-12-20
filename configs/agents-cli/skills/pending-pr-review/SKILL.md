---
name: pending-pr-review
description: "Stage PR findings or read, revise and remove findings in the authenticated user's pending GitHub review. Writes only the selected draft findings and returns verified receipts."
user-invocable: false
---

# Pending PR review

Manage the authenticated user's pending (unsubmitted) GitHub review on one PR. Callers are `pr-review`, which stages findings, and `address-ai-comments`, which reads, revises and removes them.

## Inputs and outputs

- Every operation takes the PR URL, the prepared snapshot, and the operation name.

- Staging also takes the routed findings, the local verdict, and earlier posting receipts.

- Every write returns verified IDs, exact bodies, anchor locations, and the review URL. A read returns the review summary, the draft comments, and the current PR head.

## Operations

| Operation | How |
|---|---|
| stage | Follow [staging](references/stage.md). It publishes the findings and saves the reviewed originals. |
| read, revise, remove | Run `python3 scripts/pending_review.py <snapshot.json> <request.json>`. |

The review always stays pending: no operation submits it.

## Request fields for the script

- `operation` is `read`, `revise` or `remove`, and `review_id` names the pending review.

- `reviewed_sha` defaults to the snapshot's head SHA. If the PR head moved, keep `reviewed_sha` and pass the live `current_head_sha` from a verified read for writes.

- An inline write needs the numeric `comment_id` and the exact `marked_body` read during preparation. A reply also needs the verified parent ID as `in_reply_to_id`.

- `revise` needs the complete `expected_body`.

- To change the review summary, omit `comment_id` and revise the whole body, keeping the other findings. Removing its last finding clears the summary.

## Choosing the target to write

- For a finding this harness staged, use the verified ID and staged body saved by the staging run.

- For a marker-only comment that asks for its own removal, verify its author, draft membership, ID, exact current body, and, for a reply, its parent ID.

- For a human-authored reply, verify its draft membership and its parent through GraphQL `replyTo`.

- Accept a legacy verdict only when the repository, PR, review, reviewed commit, and the exact finding all match unambiguously.

## What the script checks

- It holds the staging lock through readback. On contention, follow the lock wait and stale-lock rules in [staging](references/stage.md).

- Before writing, it rechecks the PR identity, current head, review owner, pending state, reviewed commit, and current text. It returns a receipt only after a matching readback.

- If the intended state already exists, it returns that receipt. Retry an interrupted write with the saved request after confirming its target.

- Re-read a changed target before preparing another write, and leave a submitted or unverifiable target alone.

- A concurrent edit in the GitHub UI can still race the final comparison, because GitHub supports conditional writes only on some endpoints ([GitHub conditional requests](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api#use-conditional-requests-if-appropriate)).
