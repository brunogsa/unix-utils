# Batch-end - branch record & PR-level status marker

Read this only for PR-label runs where `pr_label` differs from `""`. Skip plain `<task-ids>` runs.

For a stack, [record each pushed layer](stacked-by-task-batch-end.md#where-the-branch-gets-recorded). Defer both unit edits below until the final layer's verified push.

**Record the branch immediately after the §8.1 push** at step 2 of [the batch-end procedure](../SKILL.md). Open the optional PR later, after both gates, per [`batch-end-pr.md`](batch-end-pr.md) at §8.4.

## Branch record & PR-level status marker

Make both edits in one pass in this PR's entry in the plan's PR Breakdown.

- **`Branch:` field**. Run `git branch --show-current` in the assigned PR checkout or its final layer. Verify the branch matches the assignment and the remote tip matches the pushed commit.

  On mismatch, hold the unit at §5.5.

  Record the verified name once inside the PR's collapsed body as `` **Branch**: `<branch-name>` ``.

- **PR-level status marker**. Mark this PR's heading **`[Done]`** as in §6.
  All tasks must already be `[Done]`. Unfinished units halt at §5.5.
  The marker records completed code. Track [pending publication](failure-and-halt.md#pending-publication) separately.

Edit both fields inline as for task markers. Never script the edits.

Keep the [plan format](../../../formats/plan/FORMAT.md) anchors, linked bullets and closed disclosure intact. Preserve older plans' inline fields or numbered lists.
Keep the backticks. `/read-plan-tasks pr-breakdown` reads the branch name between them, including periods.

## Why every PR records here, and only here

Even if `need-git-checkout.py` returns `no` for two roots, each has its own [assigned destination](pr-awareness.md#branch-selection). Never copy the coordinator’s preflight branch into the plan.

Only this step writes the clause. The guard in [`pr-branch-creation.md`](pr-branch-creation.md) never writes it.
This prevents conflicting writes when another PR records this PR as its parent.

If a second run reaches the same PR's batch end, replace its existing clause. Never append a duplicate.
This can happen when one run halts during §8 and a fresh `/implement` reaches §8 again.

No other step writes this field, so there is no need to handle repeated writes from other steps.
