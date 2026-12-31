---
name: pending-pr-review
description: "For pr-review, stage findings in the authenticated user's pending GitHub review. For address-ai-comments, read, revise or remove draft findings. Return verified receipts for writes."
user-invocable: false
---

# Pending PR review

Manage the authenticated user's pending GitHub review on one PR. `pr-review` stages findings. `address-ai-comments` reads, revises and removes them.

## Inputs and outputs

- Every operation takes the PR URL, the prepared snapshot, and the operation name.

- To stage findings, also provide the findings selected for posting, the local verdict and receipts from earlier attempts.

- Each write returns verified IDs, exact text, comment locations and the review URL. A read returns the review summary, draft comments and the current PR head.

## Operations

| Operation | How |
|---|---|
| stage | Follow [staging](references/stage.md) to add findings to the draft on GitHub and save the originals you reviewed. |
| read, revise, remove | Run `python3 scripts/pending_review.py <snapshot.json> <request.json>`. |

All operations leave the review pending. None submits it.

## Request fields for the script

The [pending review client](scripts/pending_review.py) handles reads, revisions and removals. Its [tests](scripts/tests/) cover the request and response checks.

- `operation` is `read`, `revise` or `remove`, and `review_id` names the pending review.

- `reviewed_sha` defaults to the snapshot's head SHA. If the PR head moved, keep `reviewed_sha` and pass the live `current_head_sha` from a verified read for writes.

- An inline write needs the numeric `comment_id` and the exact `marked_body` read during preparation. A reply also needs the verified parent ID as `in_reply_to_id`.

- `revise` needs the complete `expected_body`.

- To change the review summary, omit `comment_id` and revise the whole body, keeping the other findings. Removing its last finding clears the summary.

## Choosing the target to write

- For a finding staged by this skill, use the verified ID and staged body from the staging run.

- If a comment contains only a marker asking for its removal, verify the author, pending review membership, ID and exact current text. For a reply, also verify the parent ID.

- For a human reply, verify that it belongs to the draft and confirm its parent through GraphQL `replyTo`.

- Accept a legacy verdict only when the repository, PR, review, reviewed commit, and the exact finding all match unambiguously.

## What the script checks

- The script holds the staging lock until it verifies the result. If another run holds the lock, follow the waiting and expiry rules in [staging](references/stage.md).

- Before writing, it rechecks the PR, current head, review owner, pending state, reviewed commit and current text. It returns a receipt only after reading back a matching result.

- If the intended state already exists, it returns that receipt. Retry an interrupted write with the saved request after confirming its target.

- Re-read a changed target before preparing another write, and leave a submitted or unverifiable target alone.

- A GitHub edit can still race the final check. Only some endpoints support [GitHub conditional requests](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api#use-conditional-requests-if-appropriate) for writes.
