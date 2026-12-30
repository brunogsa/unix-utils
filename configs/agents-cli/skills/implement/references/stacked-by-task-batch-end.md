# Stacked-by-task - batch end

Read this at §8.1, on a run where `stack.wanted` is true, and again at §8.4's PR step.

Step 1 replaces §8.1's single-branch push. Steps 2 and 3 replace the single-PR procedure in [`batch-end-pr.md`](batch-end-pr.md) at §8.4 after both gates.
Keep the same [failure procedure](failure-and-halt.md), `pr-creator` dispatch contract and PR body requirements.

See [`stacked-by-task.md`](stacked-by-task.md) for §1.2's delivery choice and the task branches to push.

## Push, open the PRs, register the stack

1. **Push only admitted layers** at §8.1 from their verified PR checkouts in confirmed order. Apply §8's authorization, review, intent and read-back checks separately to each push and draft.

   Reconcile interruptions against the recorded checkout, live head and draft base before retrying.

   At §8.4 [reconcile all surviving targets](forced-refactor-split.md#reconcile-final-targets). Hold the chain before sending if a split exceeds the [four-layer limit](stacked-by-task.md#stacked-mode-is-strictly-sequential) or supervision cannot authorize both replacement branches.

2. **Open one PR per [gated target](batch-end-review.md#gate-each-pr), bottom-up.** Use the saved order on resume. Follow [pending publication](failure-and-halt.md#pending-publication) for each target. Verify the parent before publishing its child.
   - Use the [checked draft procedure](batch-end-pr.md#publish-the-checked-draft) with each target's explicit base and head branches. Verify both remote SHAs against its gate evidence.
     - The first layer targets the unit's verified base, including any required parent. Each later layer targets the previous gated branch.
     - A split replaces B in A → B with A → Ba → Bb. Open Ba against A and Bb against Ba. Exclude B from publication and registration.

   - Write each body to `./pr_<slug>_t<task-id>.final.md`. Split layers share the source task ID and use distinct branch slugs.
   - Cover each layer's gated diff and applicable plan criteria.
   - Cross-link the chain in every body (`Stack: #10 ← #11 ← #12 (this PR)`), per [`stacked-prs.md`](stacked-prs.md).
     - The first PR for a dependent unit also names the unit it depends on, and that this is a separate stack.

3. **Register this unit's chain** only after its final layer. Verify every PR against its saved base and head. Run `gh stack link` from the final gated branch per [native linking](batch-end-pr-native-link.md).
   - Each unit has its own stack. Link once per unit at its batch end. On link failure, switch to merge mode and continue.

   - Check `gh stack link --help` first.
     - A dependent unit's chain reaches down through its parent's PRs, so if the extension registers everything reachable, note it in the package as a platform limit and continue.

## Where the branch gets recorded

While layers remain queued, record only the pushed layers. Hold dependent units. At §8.4 step 7, set `phase: "halted"` and preserve the state, queue, evidence and pending reminders.

Write the applicable records at §8.1. After verifying a split push, replace the original task's branch with the behavior branch and list the refactor branch beside it. Record both gated base/head pairs and PR numbers separately in `notes.md` under Artifacts as each PR opens.

On authorized resume after a verified landing, archive the completed batch's state in the scratchpad. [Declare the next batch](stacked-by-task.md#stacked-mode-is-strictly-sequential) with fresh state and reminders under the same label. Recheck all external dependencies, including earlier batches.

Continue from the verified preceding layer or its verified landed base. Before enrollment, verify that the planned base of the first draft matches that branch. Hold on a mismatch with the required parent.

- **Per task** - each task's verified PR branch, on that task's heading in the Task Breakdown, beside the `[Done]` marker §6 already writes there:

  ```
  ### 3. [Done] Map PREPARA INTENSIVO in the SGE serie table

  **Branch**: `feat/x/pr1-t3`
  ```

- **Per unit** record the top branch in its PR Breakdown entry per [branch recording](batch-end-pr-branch-record.md) only after the last layer.
  - Read the branch from the final layer's assigned checkout after verifying its push.
  - After a split verify that the feature entry names the behavior branch and the refactor entry names the refactor branch.

  A plain `<task-ids>` run has no PR Breakdown entry to write, so record only the branch for each task.

Recording the final branch lets a dependent unit branch from its parent's tip.
