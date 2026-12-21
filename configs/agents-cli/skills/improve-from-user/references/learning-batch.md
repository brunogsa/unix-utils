
## Batch run

Use `/improve-from-user last <n> weeks` for a time window or `/improve-from-user <PR>` for one PR. The latter maps to `read_window(..., pr=...)`.
Turn queued learnings into one proposal per finding class. Run the steps in order.

1. Invoke the `sync-reviews` operation of [record-learning](../../record-learning/SKILL.md) before listing the learning window. Include any incomplete sources in the run report.
   - Then call `learning_recovery.attach_branch_prs(folder)` from `scripts/learning_recovery.py`, so a learning recorded under a branch with no PR attaches to its PR before listing.

2. List with `learning_window.read_window(folder, pr=..., weeks=..., transcripts=[...], transcript_items=[...])` from `scripts/learning_window.py`.
   - Pass every transcript path and transcript item the chat-correction sweep found (`extract-session-feedback.py`).
   - Add `learning_window.codex_transcript_items(sessions_root, since_epoch=...)` results for `~/.codex/sessions` to `transcript_items`. This lets the sweep count a Codex record and its rollout copy once.
     - Set `since_epoch` to the window's start, so a rollout last written before it is skipped unread.

     - A missing folder adds no items.

     - A `CodexLayoutError` names the rollout file, so report it and stop the run.

   - Print `completeness_counts(window)`, and report the `awaiting_fix_pr` list as "awaiting own fix PR" and the `leftovers` list of other PRs.
   - An unreadable transcript, or a window span older than the oldest transcript, then fails completeness.
   - When `complete` is False, report its `failure` text and still process every listed learning.
   - Present every queued learning in full, even for a window of about 130 learnings.
   - The developer may defer any learning. Count it as reported without marking a failure.
   - When a record supersedes an already decided learning, present that learning again next to its old outcome (`earlier_outcome`).
     - When the store already deleted the superseded record, present the learning as new and note the superseded record as deleted.

3. Cluster the listed learnings by finding class, across PRs, and propose one rule per cluster.
   - Ask the developer to approve one rule for the whole cluster, such as an AGENTS.md convention or a lint rule.
   - Count a class's recurrence from the queued learnings plus the learnings earlier runs closed as one-offs in that class.
     - Exclude one-offs the store deleted because their history is gone.
     - To read the one-offs earlier runs closed, call `learning_sources.list_learnings(folder)` in `scripts/learning_sources.py`.
       - It returns `(learnings, unreadable)`, each learning with its `learning_outcome` field, whereas `read_window` drops the learnings that already carry one.
       - The function lists truncated lines and lines with missing fields in `unreadable` without raising an exception. Report them as `read_window` does.

   - List the clusters holding a human-source learning first, then the AI-only clusters.
   - A cluster holding only CI learnings ranks in the AI-only group.
   - Within each group, list the most frequent classes first.

4. Pick each proposal's target by the learning's kind.
   - If an existing reliability-checklist item covers the class, propose a Strengthen of that item without adding a new one.
     - Close the escape as "covered by the landed Strengthen of <item>" only after the approved Strengthen lands. Otherwise leave the escape queued without an outcome.

   - An applied AI-caught learning: target a stage before review (implement, a standards skill, or a deterministic check that runs before the reviewer).
     - For an applied low-agreement finding, target the primary reviewer as well.

   - A cluster of 1 learning whose class no existing reliability-checklist item covers: the proposal is "no change, because one-off: <evidence>".

5. Decide each cluster with the developer, then record outcomes per learning in the record's `learning_outcome` field.
   - Before presenting the clusters, call `learning_window.claim_clusters(folder, clusters, session_id=<this session's id>, now=...)`, and write that `session_id` on every outcome record, so the outcome closes the claim.

   - The record's `outcome` field belongs to the address skill and never decides a learning.
   - Approved one-off: close the learning as "no change, because one-off: <evidence>", no longer queued.
   - Rejected: close every learning in the cluster as "no change, because the developer rejected <proposal>".
   - Rejected with a different change given: that change becomes the cluster's proposal in the same run.
   - The outcomes then follow its landing as "change landed", never the rejected text.
   - For partial approval, split the cluster. Record approved learnings when the proposal lands. Present the rest separately with their own proposal and decision.

6. Land each accepted proposal as its own commit.
   - A change that belongs in a work repo becomes a `[Side]` with its own PR in that repo.
   - A change that belongs in the global harness becomes a `[Harness]` fixed within the run.
   - Record each landing date beside the own-change review phase's stage dates: the commit's UTC date for a harness change, and the merge date for a `[Side]` PR.
     - A change landed at 22:30 on 2026-12-03 in a UTC-3 zone is dated 2026-12-04.
     - Write it as `landed_at` through `append-learning-record.py`.
     - Report a completeness failure if a landed change lacks a recorded landing date.

7. Resolve failed capture writes (marks under `<learning folder>/write-failures/`).
   - After the run reports a finding a mark covers, call `learning_store.resolve_write_failures(folder, "reported", pr_url=...)`.
   - When the developer acknowledges a failure, call `learning_store.resolve_write_failures(folder, "acknowledged")`.
   - Every run reports a completeness failure until the mark resolves.
