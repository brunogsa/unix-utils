# Batch run recovery

Use these rules for interrupted runs, deferred clusters, failed landings and earlier landings the next run needs to find.
For the normal sequence, see "Batch run" in `learn-ledger.md` in this folder.

## Presenting and deferring

- Present a learning from the record's own content (finding, outcome, note, reviewed commit), however old it is.
  - Skip transcripts, markers and verdict headings because they may no longer exist.
  - For a code-file marker, show the code at the time of the outcome using the commit in the record's `frozen_code` field.

  - The commit preserves the code even if the file has changed since the outcome.
  - When the pointer no longer resolves, or the file was never committed so that commit lacks it, present the learning from its own content and note the pointer as missing.

- When the developer defers a cluster, record no outcome for any learning in it, including "no change".
  - Report the cluster as deferred. Keep its learnings queued and count them as reported without marking a failure.

- A run that stops or crashes with a cluster unanswered writes nothing for it.
  - Its claim stays live for 24 hours, so until then `read_window` lists those learnings under `held_by_another_run`.
  - Once the claim expires, `read_window` lists each under `queued`, `outside_window` or `awaiting_fix_pr`, by its own state.
  - Never report them as deferred, and never report a bare "interruption".

## Landings

- Before recording "change landed", verify the commit is on the target branch. For work-repo changes, also verify the `[Side]` PR merged.
  - The change did not land when the PR was not opened, the pre-PR checks failed, a word or instruction budget broke, the privacy guard stopped the commit, or the push failed.

  - On failure, omit the landed outcome, report why completeness failed and leave the learnings queued.
  - Remove the failed change from the local branch and working tree. Push nothing.
    - Revert only the paths the run wrote.
    - Commit only the lesson's hunks of a file that already held the developer's uncommitted edit.

  - A push that timed out counts as landed when a fresh read shows the remote received the commit.
  - When that read fails too, count the push as failed and name that cause.

- Keep every file, commit message and branch name a `unix-utils` landing writes free of work-repo names, teammate logins, employer names and ticket ids, and never quote work-repo code in them.

- At the start of each run, check for earlier landings with missing outcomes.
  - Offer "change landed" for those learnings for the developer's approval, with no second change and no Strengthen of the text just landed.
  - If an outcome write fails, leave that learning queued and name it in the completeness failure. Keep the other outcomes.

- Record a `[Side]` PR as "pending: <PR url>" on its learnings until it merges or closes.
  - On each run, read the state of every pending PR, including those of learnings captured outside the window, with `learning_recovery.settle_pending_prs(folder)`.
    - Merged: record the merge date as the landing date, and the learnings read "change landed".
    - Closed unmerged: list the learnings as queued again.
    - State unread (timeout, 5xx, 429, 403, network drop): keep them pending and report the failure.
    - Include pending PR learnings captured before the window in leftovers. Select them by capture date from the `still_pending` results of `settle_pending_prs()`.
    - When the store already deleted their source records, still list them as queued again, carried by their PR, and count none as expired unprocessed.

  - An open PR with red CI still reads "pending: <PR url>".

- Report queued learnings of other PRs as leftovers and leave them queued.

- Before opening a `[Side]` PR, reuse any open PR on the same branch. If the GitHub call fails, never open a second PR.
  - A 403 on the create call writes no "no change, because <reason no PR is possible>" outcome, since only the developer says no PR is possible.

## Attaching and overlapping runs

- A learning recorded under repo + branch with no PR attaches to the first PR opened from that branch after its capture time.
  - It never attaches to an earlier PR from the same branch.
  - A GitHub error while finding that PR keeps the record and fails completeness, naming the cause.
  - Use `learning_recovery.attach_branch_prs(folder)` to attach these records.

- Two overlapping batch runs must not decide the same learning, and no change may land twice.
  - The first run holds the learnings of a cluster awaiting approval.

  - The second run writes no outcome for them and reports them as "held by another run".
  - Completeness counts held learnings as reported.
  - The hold ends when its claim expires, 24 hours after it was written, or when the run's outcome closes it.

  - `learning_window.claim_clusters` writes the claim records. `read_window` lists held learnings under `held_by_another_run`.
