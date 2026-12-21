# GitHub review receipts and guards

## Guard the snapshot

Read the PR through the REST pulls endpoint in [pin the pull request](prepare-snapshot.md#pin-the-pull-request).

If `merged` is true, print `abort: PR MERGED` and stop. If `state` is closed, print `abort: PR CLOSED` and stop.

While holding the publication lock, recheck the head, reported base, current target branch tip and open state before each write.

## Restore review history

- Read previous verdicts from this pull request's work directory history.

- Copy the newest complete `verdict_quality-gate_*.md` into the new clone.

- If it is an intent-only verdict, also copy the newest earlier complete code verdict when available.

- Copy receipts and local verdicts as data.

- For older runs under `/tmp/pr-review-<n>` or its `.prev-*` siblings, verify the clone's remote and PR number before reusing any receipt.

- Read previous GitHub reviews, inline comments and review bodies with pagination.

- Match signed comments from the authenticated reviewer by the current `gerado por IA, revisado pelo usuário` footer or the earlier `comentário gerado automaticamente por IA` footer.

- Match `Reviewed commit: <full SHA>` stamps in those receipts.

- If you find a match or a local verdict, print `prior review detected, running a re-review`.

- Prefer a complete local code verdict's reviewed commit and ledger.

- If unavailable, supply the latest verified code review stamp from GitHub only when the receipt identifies the review scope and the commit is an ancestor of the pinned head.

- If a signed review lacks a stamp or covers only intent, use it only to identify what was posted.

- A stamp without a usable code range leaves quality-gate free to review the whole PR.

- The gate decides which commits to review. Always place GitHub comments using the full PR diff, even when reviewing only newer commits.
