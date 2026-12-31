# Publish a pending GitHub review

## Lock and check the live PR

- Acquire the per-PR lock by creating `/tmp/pr-review-lock-<owner>-<repo>-<n>.d` with `mkdir`.

- Wait while another run holds the lock. Remove the lock if it is older than 30 minutes.

- Release it on every exit.

- Keep the lock while writing each guide or pending review and reading it back.

- Run `python3 <agents-cli>/scripts/pin-pr-snapshot.py check --snapshot <snapshot.json>` while holding the lock.

- If the PR closed or its head, reported base, or live target branch tip changed, keep the verdict and stop publication.

- Always publish with the verdict's pinned head SHA.

- Read existing comments and reviews with pagination.

- Skip findings whose receipts say they were posted, even if someone later deleted the comment.

- Match existing comments so interrupted and concurrent runs can reuse them.

- Leave unresolved threads about context and broken references to the human reviewer.

- Retry comments that failed to post only when GitHub can place them on the intended lines.

## Validate and post

- Preserve the pre-existing marker in the bold severity line, for example `**🟡 [Recommended] [Pre-Existing]**`.

- Pass the text of the findings selected for posting as a JSON array to [validate-review-report](../../../skills/validate-review-report/SKILL.md) for validation.

- On exit 1, rewrite only the flagged bodies and recheck up to twice.

- Report remaining errors without posting invalid bodies.

- On exit 2, stop and report the error that explains what the validator could not read.

- Append `Reviewed commit: <full SHA>` and `gerado por IA, revisado pelo usuário` as separate paragraphs.

- Before saving the payload, run [the GitHub body check](../../../skills/gh-cli-usage/SKILL.md) on each exact comment with both paragraphs appended and on the review summary.

- When appending to a summary, preserve existing sections byte for byte. Compare the revised summary with the live original.

- If there are inline locations (anchors), leave the review body empty. Otherwise, include context findings and broken references there with their stamps and footers.

- Create a PENDING review with one `gh api repos/<owner>/<repo>/pulls/<n>/reviews --method POST --input <payload>`.

- Set `commit_id` to the pinned head and batch all `comments[]` with `path`, `body`, `line`, `side` and any applicable `start_line` and `start_side`.

- Omit `event`.

- On 422, recheck the anchors and live snapshot. Drop only anchors that still cannot be located and retry this batch once.

- Preserve unposted findings in the verdict.

- If the authenticated reviewer already has a pending review of this snapshot, reuse its GraphQL node ID.

- Append new threads in one batch of `addPullRequestReviewThread` mutations. Use variables and aliases, and set `pullRequestReviewId` to the existing review ID.

- For a context finding without an inline location, use `updatePullRequestReview` to append the stamped finding while preserving the existing review body.

- If a pending review already exists against another head, stop. Preserve the draft and keep the new findings locally.

- Never submit the review. Write only to a pending review, even on retries.

## Read back and record

- Re-read the review by its ID.

- Require `state: PENDING`, `submitted_at: null` and the expected commit.

- Read the comments again. Sort the `(path, body, line, side, start_line, start_side)` tuples and verify that they match the requested comments and any draft comments you reused.

- When the review has a top-level body, verify it as well.

- Record posted status in the verdict for each verified finding.

- Save each verified receipt in the PR work directory. Include the repository, PR number, review ID, comment ID, path, reviewed SHA and exact staged text.

- Keep earlier receipts when appending. For findings without an inline location, save the complete review body and where each original finding begins and ends.

- If writing or reading back fails, keep all findings. Record an Important item naming the failed operation and its error message.

- Exit non-zero and print the verdict path.

- Verify the results of individual aliases before retrying any partial GraphQL batch.
