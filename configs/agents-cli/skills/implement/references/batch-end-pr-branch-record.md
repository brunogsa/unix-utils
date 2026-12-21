# Batch-end - branch record & PR-level status marker

Read this only for PR-label runs where `pr_label` differs from `""`. Skip plain `<task-ids>` runs.

Both edits apply to the entire unit, including stacked runs. For a stack, record the topmost branch here.
In the same pass, record each task's layer per [`stacked-by-task-batch-end.md`](stacked-by-task-batch-end.md).

**Record the branch immediately after the §8.1 push** at step 2 of [the batch-end procedure](../SKILL.md). Open the optional PR later, after both gates, per [`batch-end-pr.md`](batch-end-pr.md) at §8.4.

## Branch record & PR-level status marker

Make both edits in one pass in this PR's entry in the plan's PR Breakdown.

```
### PR-N. [Done] <theme>

**Tasks**: <N, N>

**Depends on**: <none | PR-N>

**Branch**: `<branch-name>`
```

- **`Branch:` field**. Run `git branch --show-current` now and record the result once, regardless of whether step 2 succeeds.

- **PR-level status marker**. Mark this PR's heading **`[Done]`** as in §6.
  All tasks must already be `[Done]`. Unfinished units halt at §5.5.
  The marker records completed code. Failure to open the PR still halts the run (§5.5).

Edit both fields inline as for task markers. Never script the edits.

Each PR is its own `###` heading and each field its own line, per the plan authoring contract of `plan-standards`.
Older plans use a single numbered-list line for the same fields. `/read-plan-tasks pr-breakdown` accepts both formats. Preserve the existing one.
Keep the backticks. `/read-plan-tasks pr-breakdown` reads the branch name between them, including periods.

## Why every PR records here, and only here

Record each PR's branch only at its batch-end push, even if checkout was unnecessary. Never record it at creation.
For `no`, use the preflight result of `git branch --show-current`. Otherwise use the branch selected by `checkout -b` or plain `checkout` for an existing branch.

Only this step writes the clause. The guard in [`pr-branch-creation.md`](pr-branch-creation.md) never writes it.
This prevents conflicting writes when another PR records this PR as its parent.

If a second run reaches the same PR's batch end, replace its existing clause. Never append a duplicate.
This can happen when one run halts during §8 and a fresh `/implement` reaches §8 again.

No other step writes this field, so there is no need to handle repeated writes from other steps.
