# Settings for large batches and requested stacks

## Above 4 PRs

- **PR count over 4**. Warn in the block without asking or stopping, even under `--auto`.
  - Count the `PR-N` entries in scope, or the tasks in scope for stacked delivery.

  - Recommend running the first 4 PRs with `/implement PR-1, PR-2, PR-3, PR-4`, merging them, then planning the rest.

  - The run proceeds with every PR unless the developer narrows it.

  - Each PR past 4 adds a branch to sync whenever a lower PR changes. A 12-PR stack cost hours per sync round.

## Stack state

- `stack.order` is this unit's confirmed PR order (§1.2). When `stack.wanted` is true, §3.4 follows this order, overriding the script's ordering based solely on dependencies.
  - Keeps its default unless the developer explicitly asked for stacked delivery (§1.2).

- `stack.refused` names the check that forced `wanted: false` despite a request for stacked delivery (`""` if no check did), so the batch-end report can explain why.
