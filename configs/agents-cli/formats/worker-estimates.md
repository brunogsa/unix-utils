# Worker estimate snapshots

A snapshot is a trusted JSON object. It records the resources available to a task or a pull request (PR). Each estimate covers one command and its child processes.

## Task snapshot

The minimum snapshot for a task check contains `authorized: true`, a `tasks` object and an `estimates` object. Both objects use decimal task numbers as string keys. An absent `paused` means false. A paused snapshot blocks launches.

Each selected task has a scope object in `tasks` and a separate resource estimate in `estimates`. A revised estimate preserves the assigned scope.

| Estimate field | Value |
| --- | --- |
| `cpu` | Positive integer worker ceiling. |
| `memory_mib` | Positive integer memory estimate in mebibytes. |
| `slot` | Optional exclusive environment name, 1 to 128 characters. Start with an ASCII letter or digit. The rest may also contain periods, underscores and hyphens. |

## PR snapshot

A PR check also requires `plan`, the path to a plan with exactly one entry for the selected PR label. The scope and estimate maps cover every task in that entry, including completed tasks. The largest individual `cpu` value sets the PR ceiling.

## Scheduler snapshot

A scheduler snapshot contains the plan path, task scopes and dispatch state. Scheduled pytest requires the selected task's estimate, including serial runs. Other tasks in that PR can have separate commands and estimates.

Task scopes contain repository-relative paths in `writes`, `callers` and `outputs`, with at least one write. The integer `helpers` counts peak extra checkouts. Optional `requires` lists external approvals.

| Field | Contents |
| --- | --- |
| `run`, `mode` | Unique run ID and delivery mode, `merge`, `native` or `auto`. |
| `base`, `tip` | Root branch and full revision. |
| `prs` | PR labels mapped to records with owner, branch and status. |
| `eligible` | PR labels mapped to lists of eligible integer task IDs. |
| `gates` | Approval names mapped to approval, verification and revision records. |
| `clients`, `active` | Total client budget and list of active assignments. |
| `event` | Action and its arguments. |
