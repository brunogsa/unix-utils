# Batch run recovery

Use these rules when a run stops early, the developer postpones a decision, a change fails or you need to find a change from an earlier run.
For the normal sequence, see "Batch run" in `learn-ledger.md` in this folder.

## Presenting and deferring

- Present each lesson using the finding, outcome, note and reviewed commit in its record, however old it is.
  - Skip transcripts, markers and verdict headings because they may no longer exist.
  - For a code-file marker, show the code at the time of the outcome using the commit in the record's `frozen_code` field.

  - The commit preserves the code even if the file has changed since the outcome.
  - If you cannot find the commit or it lacks the uncommitted file, present the lesson from its record and report the missing reference.

- When the developer postpones a decision on a group, record no outcome for any lesson in it, including "no change".
  - Report the group as deferred. Keep its lessons queued and count them as reported without marking a failure.

- If a run stops or crashes before the developer decides a group, write nothing for it.
  - The run reserves the group for 24 hours. Until then, `read_window` lists its lessons under `held_by_another_run`.
  - Once the claim expires, `read_window` lists each under `queued`, `outside_window` or `awaiting_fix_pr`, by its own state.
  - Never report them as deferred, and never report a bare "interruption".

## Landings

- Before recording "change landed", verify the commit is on the target branch. For work-repo changes, also verify the `[Side]` PR merged.
  - Treat a missing PR, failed pre-PR checks, an exceeded word or instruction budget, a commit blocked for privacy or a failed push as a failed change.

  - On failure, omit the landed outcome, explain why the completeness check failed and leave the lessons queued.
  - Remove the failed change from the local branch and working tree. Push nothing.
    - Revert only the paths the run wrote.
    - If a file already had uncommitted developer edits, commit only the parts of the diff that belong to the lesson.

  - A push that timed out counts as landed when a fresh read shows the remote received the commit.
  - When that read fails too, count the push as failed and name that cause.

- Keep work repo names, teammate logins, employer names and ticket IDs out of every `unix-utils` file, commit message and branch name. Never quote work repo code in them.

- At the start of each run, check for changes that landed without a recorded outcome.
  - Ask the developer to approve "change landed" for those lessons. Never repeat the change or propose a Strengthen of the text just changed.
  - If saving an outcome fails, leave that lesson queued and name it in the completeness failure. Keep the other outcomes.

- Record a `[Side]` PR as "pending: <PR url>" on its lessons until it merges or closes.
  - On each run, use `learning_recovery.settle_pending_prs(folder)` to check every pending PR, including those for lessons recorded outside the requested period.
    - If the PR merged, use the merge date as the landing date and record "change landed" for its lessons.
    - If the PR closed without merging, list the lessons as queued again.
    - If you cannot read the state (timeout, 5xx, 429, 403, network drop), keep the lessons pending and report the failure.
    - Include pending PR lessons recorded before the requested period in leftovers. Select them by capture date from the `still_pending` results of `settle_pending_prs()`.
    - If the store deleted the original records, still list those lessons as queued again using the PR. Count none as expired unprocessed.

  - An open PR with failing CI checks still reads "pending: <PR url>".

- Report queued lessons from other PRs as leftovers and leave them queued.

- Before opening a `[Side]` PR, reuse any open PR on the same branch. If the GitHub call fails, never open a second PR.
  - If GitHub returns 403 when creating the PR, never record "no change, because <reason no PR is possible>". Only the developer can decide that no PR is possible.

## Attaching and overlapping runs

- Link a lesson recorded under a repo and branch without a PR to the first PR opened from that branch after you recorded it.
  - It never attaches to an earlier PR from the same branch.
  - A GitHub error while finding that PR keeps the record and fails completeness, naming the cause.
  - Use `learning_recovery.attach_branch_prs(folder)` to attach these records.

- Never let overlapping batch runs decide the same lesson. Never apply a change twice.
  - The first run reserves all lessons in a group awaiting approval.

  - The second run writes no outcome for them and reports them as "held by another run".
  - The completeness check counts these reserved lessons as reported.
  - The hold ends when its claim expires, 24 hours after it was written, or when the run's outcome closes it.

  - `learning_window.claim_clusters` records each reservation. `read_window` lists reserved lessons under `held_by_another_run`.
