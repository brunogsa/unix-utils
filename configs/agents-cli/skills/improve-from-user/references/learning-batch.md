## Batch run

Use the [learning record format](../../../formats/learning-record.md) to distinguish the original finding outcome from the developer’s later decision about the lesson.

Map `/improve-from-user <PR>` to `read_window(..., pr=...)`. For `last <n> weeks`, use `weeks=n`.

### Before every batch

- Find landed changes missing outcomes. Ask the developer to approve "change landed". Never repeat or propose a Strengthen of those edits.
  - If saving fails, keep other outcomes. Leave the affected lesson queued and name it in the completeness failure.

- Call `learning_recovery.settle_pending_prs(folder)` for all pending PRs, even outside the window.
  - For merged PRs, record "change landed" on their lessons with the merge date.
  - Requeue lessons for PRs closed without merging. Reconstruct deleted records from the PR for this list. Count none as expired unprocessed.
  - For unreadable states (timeout, 5xx, 429, 403, network drop), report the error and keep lessons pending.
  - Open PRs remain "pending: <PR url>" even with failing CI.
  - Include `still_pending` lessons captured before the requested period in leftovers.

### Process the lessons in order

1. Run [record-learning](../../../internal-skills/record-learning/SKILL.md)'s `sync-reviews`. Report incomplete sources.
   - Then call `learning_recovery.attach_branch_prs(folder)` from `scripts/learning_recovery.py` to link lessons to later PRs.

2. List with `learning_window.read_window(folder, pr=..., weeks=..., transcripts=[...], transcript_items=[...])` from `scripts/learning_window.py`.
   - Pass all transcript paths and items from the chat-correction sweep (`extract-session-feedback.py`).
   - Add `learning_window.codex_transcript_items(sessions_root, since_epoch=...)` results for `~/.codex/sessions` to `transcript_items` to count Codex records and rollout copies once.
     - Set `since_epoch` to the window start to skip older rollout files by modification time.
     - Missing folders add nothing. Report any `CodexLayoutError` naming the rollout file and stop.

   - Print `completeness_counts(window)`. Report `awaiting_fix_pr` as "awaiting own fix PR". List other PRs' `leftovers` and leave them queued.
   - Unreadable transcripts or windows predating the oldest transcript fail completeness. When `complete` is False, report `failure` and process all listed lessons.

   - Present every queued lesson's full finding, outcome, note and reviewed commit regardless of age or volume.
     - Use the record because transcripts, markers and verdict headings may disappear.
     - For code markers, show the code at outcome time from the `frozen_code` commit. If the commit or file is missing, present the record and report the gap.

   - Count developer deferrals as reported without failure.
   - Show replacements beside the prior decision (`earlier_outcome`). If the earlier record was deleted, mention that and present the lesson as new.

3. Group by problem across PRs. Ask the developer to approve one rule per group, such as an AGENTS.md convention or lint rule.
   - Count queued lessons and previously closed one-offs for each problem. Exclude deleted one-offs.
   - Use `learning_sources.list_learnings(folder)` in `scripts/learning_sources.py` because `read_window` omits decided lessons.
     - It returns `(learnings, unreadable)`, preserving `learning_outcome`. Report truncated lines and missing fields from `unreadable` as `read_window` does.

   - List groups containing human lessons first, then AI-only groups including CI-only findings. Sort each category by decreasing frequency.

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
   - Exclude work code, work repo names, teammate logins, employer names and ticket IDs from all `unix-utils` files, commit messages and branch names.
   - Verify the commit is on the target branch before recording "change landed". For work repos, also verify the PR merged.
   - For a `[Side]` PR, follow the [landing rules](batch-run-recovery.md#landings) before opening it. Record "pending: <PR url>" on its lessons until it merges or closes.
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
