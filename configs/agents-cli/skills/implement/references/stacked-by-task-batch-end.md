# Stacked-by-task - batch end

Read this at §8.1, on a run where `stack.wanted` is true, and again at §8.4's PR step.

Step 1 replaces §8.1's single-branch push. Steps 2 and 3 replace the single-PR procedure in [`batch-end-pr.md`](batch-end-pr.md) at §8.4 after both gates.
Keep the same halt rule, `pr-creator` dispatch contract and PR body requirements.

See [`stacked-by-task.md`](stacked-by-task.md) for §1.2's delivery choice and the task branches to push.

## Push, open the PRs, register the stack

1. **Push every task branch at §8.1** with one guarded push per branch, in stack order. At §8.4 [reconcile all surviving targets](forced-refactor-split.md#reconcile-final-targets). Hold the chain if supervision cannot represent both split layers.

2. **Open one PR per [gated target](batch-end-review.md#gate-each-pr), bottom-up.** Use the saved order on resume. Follow [pending publication](failure-and-halt.md#pending-publication) for each target. Verify the parent before publishing its child.
   - Use the [checked draft procedure](batch-end-pr.md#publish-the-checked-draft) with each target's explicit base and head branches. Verify both remote SHAs against its gate evidence.
     - A split replaces B in A → B with A → Ba → Bb. Open Ba against A and Bb against Ba. Exclude B from publication and registration.

   - Write each body to `./pr_<slug>_t<task-id>.final.md`. Split layers share the source task ID and use distinct branch slugs.
   - Cover each layer's gated diff and applicable plan criteria.
   - Cross-link the chain in every body (`Stack: #10 ← #11 ← #12 (this PR)`), per [`stacked-prs.md`](stacked-prs.md).
     - The first PR for a dependent unit also names the unit it depends on, and that this is a separate stack.

3. **Register this unit's chain** with `gh stack link` from the final gated target's branch after verifying every target's PR against its saved base and head. Follow [native linking](batch-end-pr-native-link.md).
   - Each unit has its own stack. Link once per unit at its batch end. On link failure, switch to merge mode and continue.

   - Check `gh stack link --help` first.
     - A dependent unit's chain reaches down through its parent's PRs, so if the extension registers everything reachable, note it in the package as a platform limit and continue.

## Where the branch gets recorded

Write both records at §8.1. At the split push, replace the original task's branch with the behavior branch and list the refactor branch beside it. Record both gated base/head pairs and PR numbers separately in `notes.md` under Artifacts as each PR opens.

- **Per task** - each task's own branch, on that task's heading in the Task Breakdown, beside the `[Done]` marker §6 already writes there:

  ```
  ### 3. [Done] Map PREPARA INTENSIVO in the SGE serie table

  **Branch**: `feat/x/pr1-t3`
  ```

- **Per unit** record the top branch in its PR Breakdown entry per [branch recording](batch-end-pr-branch-record.md).
  - After a split verify that the feature entry names the behavior branch and the refactor entry names the refactor branch.

  A plain `<task-ids>` run has no PR Breakdown entry to write, so record only the branch for each task.

Recording the final branch lets a dependent unit branch from its parent's tip.
