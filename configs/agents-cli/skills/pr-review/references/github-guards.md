# GitHub review receipts and guards

## Guard the snapshot

Read the PR with the REST pulls endpoint in [pin the pull request](prepare-snapshot.md#pin-the-pull-request).
If `merged` is true, print `abort: PR MERGED` and stop. If `state` is closed, print `abort: PR CLOSED` and stop.
Inside the publication lock, recheck the head, reported base, live target tip and open state before each write.

## Restore review history

- Read previous verdicts from this pull request's work directory history.

- Copy the newest complete `verdict_quality-gate_*.md` into the new clone.

- If it is an intent-only verdict, also copy the newest earlier complete code verdict when available.

- Copy receipts and local verdicts as data.

- For a pre-migration run under `/tmp/pr-review-<n>` or its `.prev-*` siblings, read its clone remote and PR number to confirm identity before reusing any receipt.

- Read previous GitHub reviews, inline comments and review bodies with pagination.

- Match signed comments from the authenticated reviewer by the current `gerado por IA, revisado pelo usuário` footer or the earlier `comentário gerado automaticamente por IA` footer.

- Match `Reviewed commit: <full SHA>` stamps in those receipts.

- On a match or local verdict, print `prior review detected, running a re-review`.

- Prefer a complete local code verdict's reviewed commit and ledger.

- If it is unavailable, supply the latest verified remote code-review stamp when the receipt identifies its scope and the commit is an ancestor of the pinned head.

- Treat signed reviews as posting history when they lack a stamp or cover only intent.

- A stamp without a usable code range leaves quality-gate free to review the whole PR.

- The gate determines the review range. Use full-PR anchors for GitHub even when review covers an incremental range.
