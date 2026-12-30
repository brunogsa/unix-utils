# Settings for large batches and requested stacks

## Limit each chain to four open layers

Warn when a chain would exceed four layers, even under `--auto`. Count open PRs and layers awaiting publication on that chain. Keep the fifth queued until a layer lands and you verify the new base. Each extra layer would add another branch to sync when a parent changes.

Keep the full selection. Apply the limit separately to independent chains. For one PR per task, [declare the admitted batch](stacked-by-task.md#stacked-mode-is-strictly-sequential) before seeding state. Never merge a PR to make room without permission.

## Stack state

- When `stack.wanted` is true, set `stack.order` to the admitted task IDs in confirmed order (§1.2). Follow that order at §3.4, even when another ID sorts first. Otherwise keep the default.

- `stack.refused` names the check that forced `wanted: false` despite a request for stacked delivery (`""` if no check did), so the batch-end report can explain why.
