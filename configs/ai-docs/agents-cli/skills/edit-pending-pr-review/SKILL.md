---
name: edit-pending-pr-review
description: "Stage PR findings or read, revise and remove findings in the authenticated user's pending GitHub review. Writes only the selected draft findings and returns verified receipts."
user-invocable: false
---

# Edit a pending PR review

Accept a PR URL, the prepared snapshot, and an operation. For staging, also
accept routed findings, the local verdict and earlier posting receipts. Follow
[staging](references/stage.md) to publish and save the reviewed originals.
Return verified IDs, exact bodies, their anchor locations and the review URL.

For a staged finding, recover the matching verified ID and staged body from the original run. For a marker-only comment explicitly requesting its own removal, verify the authenticated author, draft membership, ID and exact current body. Verify its parent ID for a reply. A legacy verdict is sufficient only when repository,
PR, review, reviewed commit and the particular finding can be matched
unambiguously. For a human-authored reply, verify its membership in the
pending review and its parent through GraphQL `replyTo`.

The helper acquires the same staging lock through readback. On contention,
follow the staging lock wait and stale-lock rules before retrying. Read
operations return the review summary, draft comments and current PR head.

Run `python3 scripts/pending_review.py <snapshot.json> <request.json>`.
The request contains `operation` (read, revise or remove) and `review_id`.
`reviewed_sha` defaults to the snapshot's head SHA. If the PR head moves,
preserve `reviewed_sha` and pass the live `current_head_sha` from the verified
read explicitly for writes. The staging snapshot check stays strict.
For an inline write, include its numeric `comment_id` and the exact
`marked_body` read during preparation. For a reply, also include the
verified parent ID as `in_reply_to_id`. For revise, supply the complete
`expected_body`. For a change to the review summary, omit `comment_id`
and revise the entire body, preserving the other findings. Removing its
last finding clears the summary. The review itself stays pending.

The helper rechecks the PR identity, current head, logged-in review owner's
identity, pending state, reviewed commit and current text before writing.
It returns a verified receipt on matching readback. Retry an interrupted
write with the saved request after confirming its target. If the intended
state already exists, the helper returns its receipt. Re-read a changed
target before preparing another write. Hold a submitted or unverifiable
target. During a concurrent GitHub
UI edit there is a race between the final comparison and the API write:
GitHub documents conditional unsafe requests only for explicitly supported
endpoints. [GitHub conditional requests](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api#use-conditional-requests-if-appropriate)
