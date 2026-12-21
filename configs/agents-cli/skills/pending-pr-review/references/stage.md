# Publish a pending GitHub review

## Lock and check the live PR

- Acquire the per-PR lock by creating `/tmp/pr-review-lock-<owner>-<repo>-<n>.d` with `mkdir`.

- Wait while another run holds the lock. Retire the lock if it is older than 30 minutes.

- Release it on every exit.

- Hold it across each guide or pending review write and readback.

- Run `python3 <agents-cli>/scripts/pin-pr-snapshot.py check --snapshot <snapshot.json>` while holding the lock.

- If the PR closed or its head, reported base, or live target branch tip changed, keep the verdict and stop publication.

- Always publish with the verdict's pinned head SHA.

- Read existing comments and reviews with pagination.

- Omit prior posting receipts marked posted, even if someone deleted the comment.

- Match existing comments so interrupted and concurrent runs can reuse them.

- Leave unresolved context and broken-ref threads to the human.

- Retry previously unposted comments only when their anchors resolve.

## Validate and post

- Preserve the pre-existing marker in the bold severity line, for example `**🟡 [Recommended] [Pre-Existing]**`.

- Pass the routed finding bodies as a JSON array to [validate-review-verdict](../../validate-review-verdict/SKILL.md) for validation.

- On exit 1, rewrite only the flagged bodies and recheck up to twice.

- Report remaining errors without posting invalid bodies.

- On exit 2, stop and report the unreadable artifact diagnostic.

- Append `Reviewed commit: <full SHA>` and `gerado por IA, revisado pelo usuário` as separate paragraphs.

- Before saving the payload, use [the GitHub body check](../../gh-cli-usage/SKILL.md) on each exact stamped comment and the review summary.

- Keep inherited summary sections byte-exact when appending. Compare the revised summary against the live original.

- Leave the review body empty if there are anchors. Otherwise, put the context and broken-ref findings in the body with their stamps and footers.

- Create a PENDING review with one `gh api repos/<owner>/<repo>/pulls/<n>/reviews --method POST --input <payload>`.

- Set `commit_id` to the pinned head and batch all `comments[]` with `path`, `body`, `line`, `side` and any applicable `start_line` and `start_side`.

- Omit `event`.

- On 422, check anchors and the live snapshot again, drop only unresolvable anchors, and retry this batch once.

- Preserve unposted findings in the verdict.

- If the authenticated reviewer already has a pending review of this snapshot, reuse its GraphQL node ID.

- Append new threads with a variable-backed, aliased `addPullRequestReviewThread` mutation batch whose `pullRequestReviewId` identifies the existing review.

- To append an anchorless context finding, use `updatePullRequestReview` with the preserved prior review body and the additional stamped finding.

- If a pending review already exists against another head, stop. Preserve the draft and keep the new findings locally.

- Publication never submits a review. Use only pending-review writes, including retries.

## Read back and record

- Re-read the review by its ID.

- Require `state: PENDING`, `submitted_at: null` and the expected commit.

- Re-read its comments and verify the sorted `(path, body, line, side, start_line, start_side)` tuples against the requested comments and any reused prior draft comments.

- When the review has a top-level body, verify it as well.

- Record posted status in the verdict for each verified finding.

- Save each verified receipt with repository, PR number, review ID, comment
  ID, path, reviewed SHA and exact staged body in the PR work directory.
  Preserve earlier receipts when appending. For anchorless findings save
  the complete review body and the original finding boundaries.

- On a failed write or readback, keep all findings and record an Important item naming the failed operation and its diagnostic.

- Exit non-zero and print the verdict path.

- Verify the results of individual aliases before retrying any partial GraphQL batch.
