# Learn ledger - skip items a prior run decided

Load this at the end of step 1 and again at step 7. It stops the session sweep and the batch run from re-mining a source item an earlier run already decided.

`scripts/learn-ledger.py` keeps the memory. Its two commands both read a JSON array on stdin, each element `{"origin", "verbatim", ...}`:

- `learn-ledger.py unseen` prints the items not yet in the ledger, in input order, and reports `learn-ledger: dropped N already-handled item(s)` on stderr.
- `learn-ledger.py add --verdict <applied|rejected|covered|dropped>` appends the items, idempotently.

The key is a sha256 of `origin` plus the whitespace-normalized `verbatim`, so an edited marker or comment is learned again.

The ledger is `~/.claude/state/learn-ledger.jsonl` (override with env `LEARN_LEDGER`).

- Why: it is local and unversioned on purpose - this repo is public, and the ledger holds PR URLs from work repos.

## Origin per mode

The origin must stay stable while the source is edited, so it carries no line number. That is why it differs from an item's `Source` field.

| Mode | Origin |
|---|---|
| Session-sweep | `<session-id>#<turn timestamp>` - the transcript file name without `.jsonl`, plus the `#### turn @ <ts>` value from the extractor |

- Session-sweep mode: the extractor emits no message uuid, only the session file path and a timestamp per turn.
  - The pair is stable across re-runs and compactions, since compaction only appends.

## Filter at the end of step 1

Pipe every item through `unseen`, keyed on its origin and Verbatim, and drop what it removes.

Report the dropped count. When nothing is left, SKILL.md's zero-items rule stops the run.

- Why: a re-run on the same session must not re-propose lessons already decided.

## Record at each final verdict

Run `add` the moment an item gets its final verdict, never in one batch at the end:

- `applied`: the user approved the item and the edit landed.
- `rejected`: the user declined it.
- `covered`: filed as Already Covered.
- `dropped`: dropped in step 2 or 4 as a one-off, or as repo-specific in a unix-utils sweep.

Record every feedback item inside a clustered candidate, not only the one the cluster was titled after.

- Why: an abandoned or interrupted session must leave its undecided items unseen, so the next run picks them up.

Never record an item still open: one awaiting approval, or one the user deferred.

## Script failure

A non-zero exit fails loud. Report the failure, then continue with the unfiltered items, or skip the record call.

- Why: silently treating everything as seen would drop real feedback with no trace.

## Batch run

A batch run (`/improve-from-user last <n> weeks`, or `/improve-from-user <PR>` for one PR, which maps to `read_window(..., pr=...)`) turns the learnings queued in the learning store into one proposal per finding class. Run these steps in order.

1. Capture first: run `capture-review-measures.py` (in `skills/usage-audit/scripts/`), so the run lists learnings only after it captured the latest ones.
   - Then call `learning_recovery.attach_branch_prs(folder)` from `scripts/learning_recovery.py`, so a learning recorded under a branch with no PR attaches to its PR before listing.

2. List with `learning_window.read_window(folder, pr=..., weeks=..., transcripts=[...], transcript_items=[...])` from `scripts/learning_window.py`.
   - Pass every transcript path and transcript item the chat-correction sweep found (`extract-session-feedback.py`).
   - Also pass in `transcript_items` the items `learning_window.codex_transcript_items(sessions_root, since_epoch=...)` returns for `~/.codex/sessions`, so a record a Codex session wrote matches its rollout copy and counts once.
     - Set `since_epoch` to the window's start, so a rollout last written before it is skipped unread.

     - A missing folder adds no items.

     - A `CodexLayoutError` names the rollout file, so report it and stop the run.

   - Print `completeness_counts(window)`, and report the `awaiting_fix_pr` list as "awaiting own fix PR" and the `leftovers` list of other PRs.
   - An unreadable transcript, or a window span older than the oldest transcript, then fails completeness.
   - When `complete` is False, report its `failure` text and still process every listed learning.
   - Present every queued learning, however many the window holds (about 130 included); drop none and cut none for size.
   - The developer may defer any learning; a deferred one counts as reported, not failed.
   - When a record supersedes an already decided learning, present that learning again next to its old outcome (`earlier_outcome`).
     - When the store already deleted the superseded record, present the learning as new and note the superseded record as deleted.

3. Cluster the listed learnings by finding class, across PRs, and propose one rule per cluster.
   - The rule is such as a CLAUDE.md convention or a lint rule, approved by the developer as one cluster.
   - Count a class's recurrence from the queued learnings plus the learnings earlier runs closed as one-offs in that class.
     - A one-off whose record the store already deleted adds nothing, since its history went with it.
     - To read the one-offs earlier runs closed, call `learning_sources.list_learnings(folder)` in `scripts/learning_sources.py`.
       - It returns `(learnings, unreadable)`, each learning with its `learning_outcome` field, whereas `read_window` drops the learnings that already carry one.
       - A cut-off or field-missing line lands in `unreadable` and never raises; report it as `read_window` does.

   - List the clusters holding a human-source learning first, then the AI-only clusters.
   - A cluster holding only CI learnings ranks in the AI-only group.
   - Inside each group, the higher recurrence comes first.

4. Pick each proposal's target by the learning's kind.
   - A class an existing reliability-checklist item already covers: propose a Strengthen of that item and add no new item.
     - Close the escape as "covered by the landed Strengthen of <item>" only once the approved Strengthen lands; when it fails to land, the escape carries no outcome and stays queued.

   - An applied AI-caught learning: target a stage before review (implement, a standards skill, or a deterministic check that runs before the reviewer).
     - For an applied low-agreement finding, target the primary reviewer as well.

   - A cluster of 1 learning, a one-off: the proposal is "no change, because one-off: <evidence>".

5. Decide each cluster with the developer, then record outcomes per learning in the record's `learning_outcome` field.
   - Before presenting the clusters, call `learning_window.claim_clusters(folder, clusters, session_id=<this session's id>, now=...)`, and write that `session_id` on every outcome record, so the outcome closes the claim.

   - The record's `outcome` field belongs to the address skill and never decides a learning.
   - Approved one-off: close the learning as "no change, because one-off: <evidence>", no longer queued.
   - Rejected: close every learning in the cluster as "no change, because the developer rejected <proposal>".
   - Rejected with a different change given: that change becomes the cluster's proposal in the same run.
   - The outcomes then follow its landing as "change landed", never the rejected text.
   - Approved for only some learnings: split the cluster, the approved ones follow the proposal's landing, and present the rest as their own cluster with their own proposal and decision.

6. Land each accepted proposal as its own commit.
   - A change that belongs in a work repo becomes a `[Side]` with its own PR in that repo.
   - A change that belongs in the global harness becomes a `[Harness]` fixed within the run.
   - Record each landing date beside the own-change review phase's stage dates: the commit's UTC date for a harness change, and the merge date for a `[Side]` PR.
     - A change landed at 22:30 on 2026-12-03 in a UTC-3 zone is dated 2026-12-04.
     - Write it as `landed_at` through `append-learning-record.py`.
     - A landed change with no recorded landing date makes the run report completeness failed.

7. Resolve failed capture writes (marks under `<learning folder>/write-failures/`).
   - After the run reports a finding a mark covers, call `learning_store.resolve_write_failures(folder, "reported", pr_url=...)`.
   - When the developer acknowledges a failure, call `learning_store.resolve_write_failures(folder, "acknowledged")`.
   - Until a mark resolves, every run reports completeness failed.

### Batch run recovery

These rules cover a run that stops, a cluster the developer defers, a landing that fails, and a landing the next run must find.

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
    - Report the pending-PR learnings captured outside the window among the leftovers, from `read_window`'s `outside_window` list.
    - When the store already deleted their source records, still list them as queued again, carried by their PR, and count none as expired unprocessed.

  - An open PR with red CI still reads "pending: <PR url>".

- Report queued learnings of other PRs as leftovers and leave them queued.

- Before opening a `[Side]` PR, look for an open PR on the same branch and reuse it; a failed GitHub call opens no second PR.
  - A 403 on the create call writes no "no change, because <reason no PR is possible>" outcome, since only the developer says no PR is possible.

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
