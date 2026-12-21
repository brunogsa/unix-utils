
## Batch run

Use `/improve-from-user last <n> weeks` for a time window or `/improve-from-user <PR>` for one PR. The latter maps to `read_window(..., pr=...)`.

Group queued lessons by the kind of problem they describe. Make one proposal per group. Run the steps in order.

1. Run `sync-reviews` from [record-learning](../../record-learning/SKILL.md) before listing lessons for the requested period or PR. Report any incomplete sources.
   - Then call `learning_recovery.attach_branch_prs(folder)` from `scripts/learning_recovery.py`. This links lessons to PRs opened after you recorded the lessons.

2. List with `learning_window.read_window(folder, pr=..., weeks=..., transcripts=[...], transcript_items=[...])` from `scripts/learning_window.py`.
   - Pass every transcript path and transcript item the chat-correction sweep found (`extract-session-feedback.py`).
   - Add `learning_window.codex_transcript_items(sessions_root, since_epoch=...)` results for `~/.codex/sessions` to `transcript_items`. This lets the sweep count a Codex record and its rollout copy once.
     - Set `since_epoch` to the start of the requested period. The script skips rollout files last written before that date without reading them.

     - A missing folder adds no items.

     - A `CodexLayoutError` names the rollout file, so report it and stop the run.

   - Print `completeness_counts(window)`, and report the `awaiting_fix_pr` list as "awaiting own fix PR" and the `leftovers` list of other PRs.
   - The completeness check fails if a transcript is unreadable or the requested period starts before the oldest transcript.
   - When `complete` is False, report the `failure` text and still process every listed lesson.
   - Present every queued lesson in full, even if there are about 130 lessons to review.
   - The developer may defer any lesson. Count it as reported without marking a failure.
   - When a new record replaces one the developer already decided, show the lesson again beside the earlier decision (`earlier_outcome`).
     - If the store already deleted the earlier record, present the lesson as new and mention the deletion.

3. Group lessons about the same kind of problem across PRs and propose one rule per group.
   - Ask the developer to approve one rule for the whole group, such as an AGENTS.md convention or a lint rule.
   - To count how often each problem occurred, include both queued lessons and those earlier runs closed as one-offs for that problem.
     - Exclude one-offs the store deleted because their history is gone.
     - To read the one-offs earlier runs closed, call `learning_sources.list_learnings(folder)` in `scripts/learning_sources.py`.
       - It returns `(learnings, unreadable)` and keeps each lesson's `learning_outcome` field. The `read_window` function omits lessons that already have an outcome.
       - The function lists truncated lines and lines with missing fields in `unreadable` without raising an exception. Report them as `read_window` does.

   - List groups with at least one lesson from a human first, followed by AI-only groups.
   - Count groups with only CI findings as AI-only.
   - Within each category, list the most frequent problems first.

4. Choose where to apply each proposal based on the kind of lesson.
   - If the reliability checklist already covers the problem, propose strengthening that item. Don't add another.
     - Close the missed issue as "covered by the landed Strengthen of <item>" only after the approved revision lands. Until then, leave it queued without an outcome.

   - If AI found the issue and the fix was applied, target a stage before review. Choose implement, a standards skill or a deterministic check.
     - If only one of several review runs found that issue, also propose a change to the primary reviewer.

   - For a single lesson whose problem the reliability checklist does not cover, propose "no change, because one-off: <evidence>".

5. Decide each group with the developer. Record the decision for each lesson in its `learning_outcome` field.
   - Before presenting the groups, call `learning_window.claim_clusters(folder, clusters, session_id=<this session's id>, now=...)`. Write that `session_id` on every outcome record so the outcome closes the claim.

   - The skill that addresses findings owns the record's `outcome` field. Never use it to decide a lesson.
   - If the developer agrees it was a one-off, record "no change, because one-off: <evidence>". This closes the lesson and takes it out of the queue.

   - If the developer rejects the proposal outright, close every lesson in the group as "no change, because the developer rejected <proposal>".
   - If the developer proposes a different change, use it as the group's proposal in this run.
   - When that change lands, record "change landed". Never record the rejected text.
   - For partial approval, split the group. Record the approved lessons when the proposal lands. Present the rest separately with their own proposal and decision.

6. Land each accepted proposal in a separate commit.
   - Give each work repo change its own `[Side]` PR in that repo.
   - Make changes to the global agent tools as `[Harness]` fixes during this run.
   - Record when each change landed beside the review stage dates for your own changes. Use the commit's UTC date for global changes and the merge date for a `[Side]` PR.
     - A change landed at 22:30 on 2026-12-03 in a UTC-3 zone is dated 2026-12-04.
     - Write it as `landed_at` through `append-learning-record.py`.
     - Report a completeness failure if a landed change lacks a recorded landing date.

7. Resolve failures to save findings. Look for markers under `<learning folder>/write-failures/`.
   - Once you report the finding a marker refers to, call `learning_store.resolve_write_failures(folder, "reported", pr_url=...)`.
   - When the developer acknowledges a failure, call `learning_store.resolve_write_failures(folder, "acknowledged")`.
   - Report a completeness failure on every run until the marker clears.
