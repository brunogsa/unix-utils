# Stacked-by-task - batch end

Read this at §8.1, on a run where `stack.wanted` is true, and again at §8.4's PR step.

Step 1 replaces §8.1's single-branch push. Steps 2 and 3 replace the single-PR procedure in [`batch-end-pr.md`](batch-end-pr.md) at §8.4 after both gates.
Keep the same halt rule, `pr-creator` dispatch contract and PR body requirements.

See [`stacked-by-task.md`](stacked-by-task.md) for §1.2's delivery choice and the layer branches to push.

## Push, open the PRs, register the stack

1. **Push only admitted layers** from their verified PR checkouts in confirmed order. Apply §8's authorization, review, intent and read-back checks separately to each push and draft.

   Reconcile interruptions against the recorded checkout, live head and draft base before retrying.

2. **Open one PR per layer, bottom-up**, one `pr-creator` dispatch each, so every parent PR exists before its child targets it.
   - Use the **previous layer's branch** as `--base`. For layer 1, set `--base` to the unit base from `batch-end-pr.md`.
   - Write each body to `./pr_<slug>_t<task-id>.final.md` to prevent layers from overwriting one another.
   - Limit each body to that task's plan section and acceptance criteria.
   - Cross-link the chain in every body (`Stack: #10 ← #11 ← #12 (this PR)`), per [`stacked-prs.md`](stacked-prs.md).
     - A dependent unit's first-layer body also names the unit it depends on, and that this is a separate stack.

3. **Register this unit's chain** after its final layer with `gh stack link` from the topmost layer per [`batch-end-pr-native-link.md`](batch-end-pr-native-link.md).
   - Each unit has its own stack. Link once per unit at its batch end. On link failure, switch to merge mode and continue.

   - Check `gh stack link --help` first.
     - A dependent unit's chain reaches down through its parent's layers, so if the extension registers everything reachable, note it in the package as a platform limit and continue.

## Where the branch gets recorded

While layers remain queued, record only the pushed layers. Hold dependent units. At §8.4 step 7, set `phase: "halted"` and preserve the state, queue, evidence and pending reminders.

On authorized resume after a verified landing, archive the completed batch's state in the scratchpad. [Declare the next batch](stacked-by-task.md#stacked-mode-is-strictly-sequential) with fresh state and reminders under the same label. Recheck all external dependencies, including earlier batches. Continue from the verified preceding layer or its verified landed base.

- **Per layer** - each task's own branch, on that task's heading in the Task Breakdown, beside the `[Done]` marker §6 already writes there:

  ```
  ### 3. [Done] Map PREPARA INTENSIVO in the SGE serie table

  **Branch**: `feat/x/pr1-t3`
  ```

- **Per unit** - the unit's **last** layer's branch, in its PR Breakdown entry, exactly as [`batch-end-pr-branch-record.md`](batch-end-pr-branch-record.md) already specifies.
  - `git branch --show-current` at batch end returns it, since HEAD sits on the topmost layer.

  A plain `<task-ids>` run has no PR Breakdown entry to write, so record only the branch for each task.

Recording the final layer lets a dependent unit branch from its parent's tip.

This works without changes to the parent check in `check-pr-dependencies-ready.py`, parent resolution in `pr-branch-creation.md` or `--base` in `batch-end-pr.md`.
