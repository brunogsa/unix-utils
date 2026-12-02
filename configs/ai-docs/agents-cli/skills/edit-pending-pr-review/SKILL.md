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

For read, revise or remove, recover the matching verified ID and staged body
from the original run. A legacy verdict is sufficient only when repository,
PR, review, head and the particular finding can be matched unambiguously.
Hold an unmatched finding for the reviewer.

The helper acquires the same staging lock through readback. On contention,
follow the staging lock wait and stale-lock rules before retrying. Read operations return
all comments from that review and the review summary.

Run `python3 scripts/pending_review.py <snapshot.json> <request.json>`.
The request contains `operation` (read, revise or remove) and `review_id`.
For an inline write, include its numeric `comment_id` and the exact
`marked_body` read during preparation. For revise, supply the complete
`expected_body`. For a change to the review summary, omit `comment_id`
and revise the entire body, preserving the other findings. Removing its
last finding clears the summary. The review itself stays pending.

The helper rechecks the logged-in review owner's identity, pending state,
PR snapshot and current text before writing. It returns a verified receipt
on matching readback. On interrupted writes, pass the saved request again:
if the intended state already exists, it returns the receipt without writing.
Hold changed, submitted, or unverifiable targets. During a concurrent GitHub
UI edit there is a race between the final comparison and the API write:
GitHub documents conditional unsafe requests only for explicitly supported
endpoints. [GitHub conditional requests](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api#use-conditional-requests-if-appropriate)
