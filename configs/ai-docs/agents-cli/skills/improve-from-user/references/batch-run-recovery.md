# Batch run recovery

These rules cover a run that stops, a cluster the developer defers, a landing that fails, and a landing the next run must find. The run's own steps are in `learn-ledger.md` "Batch run", in this folder.

## Presenting and deferring

- Present a learning from the record's own content (finding, outcome, note, reviewed commit), however old it is.
  - Read no transcript, marker or verdict heading for it; those may be gone.
  - For a learning from a code-file marker, present the code frozen at the outcome through the record's own pointer, the commit in its `frozen_code` field.

  - That holds when the file has changed since, because the commit keeps the code as it was.
  - When the pointer no longer resolves, or the file was never committed so that commit lacks it, present the learning from its own content and note the pointer as missing.

- A cluster the developer explicitly defers gets no outcome for any of its learnings, "no change" included.
  - Report the cluster as deferred; its learnings stay queued and count as reported, not failed.

- A run that stops or crashes with a cluster unanswered writes nothing for it.
  - Its claim stays live for 24 hours, so until then `read_window` lists those learnings under `held_by_another_run`.
  - Once the claim expires, `read_window` lists each under `queued`, `outside_window` or `awaiting_fix_pr`, by its own state.
  - Never report them as deferred, and never report a bare "interruption".

## Landings

- Verify a landing before writing "change landed" for its learnings: the commit is on the target branch, and for a work-repo change the `[Side]` PR is merged.
  - The change did not land when the PR was not opened, the pre-PR checks failed, a word or instruction budget broke, the privacy guard stopped the commit, or the push failed.

  - Then write no landed outcome, report completeness failed with the cause, and leave the learnings queued.
  - Leave the local branch and the working tree holding none of that change, with nothing pushed.
    - Revert only the paths the run wrote.
    - Commit only the lesson's hunks of a file that already held the developer's uncommitted edit.

  - A push that timed out counts as landed when a fresh read shows the remote received the commit.
  - When that read fails too, count the push as failed and name that cause.

- Keep every file, commit message and branch name a `unix-utils` landing writes free of work-repo names, teammate logins, employer names and ticket ids, and never quote work-repo code in them.

- At the start of each run, look for a change an earlier run landed whose outcomes were never written.
  - Offer "change landed" for those learnings for the developer's approval, with no second change and no Strengthen of the text just landed.
  - When one outcome write fails, that learning stays queued and completeness fails naming it, while the other outcomes stand.

- Record a `[Side]` PR as "pending: <PR url>" on its learnings until it merges or closes.
  - On each run, read the state of every pending PR, including those of learnings captured outside the window, with `learning_recovery.settle_pending_prs(folder)`.
    - Merged: record the merge date as the landing date, and the learnings read "change landed".
    - Closed unmerged: list the learnings as queued again.
    - State unread (timeout, 5xx, 429, 403, network drop): keep them pending and report the failure.
    - Report the pending-PR learnings captured outside the window among the leftovers, from `settle_pending_prs()`’s `still_pending` results whose capture date precedes the window.
    - When the store already deleted their source records, still list them as queued again, carried by their PR, and count none as expired unprocessed.

  - An open PR with red CI still reads "pending: <PR url>".

- Report queued learnings of other PRs as leftovers and leave them queued.

- Before opening a `[Side]` PR, look for an open PR on the same branch and reuse it; a failed GitHub call opens no second PR.
  - A 403 on the create call writes no "no change, because <reason no PR is possible>" outcome, since only the developer says no PR is possible.

## Attaching and overlapping runs

- A learning recorded under repo + branch with no PR attaches to the first PR opened from that branch after its capture time.
  - It never attaches to an earlier PR from the same branch.
  - A GitHub error while finding that PR keeps the record and fails completeness, naming the cause.
  - `learning_recovery.attach_branch_prs(folder)` does this attach.

- Two overlapping batch runs must not decide the same learning, and no change may land twice.
  - The first run holds the learnings of a cluster awaiting approval.

  - The second run writes no outcome for them and reports them as "held by another run".
  - Completeness counts held learnings as reported.
  - The hold ends when its claim expires, 24 hours after it was written, or when the run's outcome closes it.

  - The hold is the claim records `learning_window.claim_clusters` writes; `read_window` reports held ones under `held_by_another_run`.
