# Handle failures and release checkouts

Send `fail` with `pr`, `task`, `attempt` and `scope`. Confirm the failed worker has stopped before reporting a local failure. Use `pause` immediately when you cannot confirm a stop.

A `local` failure holds that PR and descendants. Use `shared` or `unknown` to stop all launches. Send `pause` for an explicit pause. Follow [failure and halt](failure-and-halt.md).

Send [`account`](../scripts/worker_recovery.py) with `pr`, `task`, `attempt` and `stopped` for outstanding workers. Require swarm confirmation, including subprocesses, for `true`. Preserve uncertain work.

## Recover committed work during a hold

If a stopped worker committed before reporting its result, compare its changes with the last recorded tip. Verify the recorded attempt, checkout, assignment and integration base. Preserve uncommitted work. Hold unexplained differences.

Send `reconcile_stopped` with `pr`, `task`, `attempt`, saved `previous_tip`, observed `tip`, integration `base_tip`, `stopped: true`, `approved: true` and `verified: true` only after independent verification.

- Unfinished work must advance the stopped worker’s branch. After the hold clears, dispatch a fresh attempt in that checkout.
- For a pending task, verify that a rebase onto a newer integration tip finished before its checkpoint was saved. Apply the [same comparison](scheduling.md#approval-fields) as for `reconcile_task`.

  Hold other changes. Repeat preparation, checks and fresh review after resuming.

Neither case releases the hold or accepts the task.

## Recover an interrupted fast-forward

If Git advanced before the checkpoint was saved, pause the run. Confirm every writer stopped, including workers on other PRs. Compare the clean integration and worker checkouts with the approved candidate, branch, base and recorded attempt. Hold any unexplained difference.

While paused, send `reconcile_integration` with the original `integrate` fields, including [approval](scheduling.md#approval-fields), plus the worker’s `attempt` and `verified: true`.

This records the move without accepting the task or releasing the pause. If another worker committed before stopping, [reconcile its work](#recover-committed-work-during-a-hold) next. Use its PR’s current integration tip. Verify each stopped worker before resuming.

After resuming, repeat `prepare`, checks and independent review on the new base before `integrate`.

## Resume and clean up

If the first worker checkout failed, preserve the conflicting branch. Verify the untouched integration checkout, owner, base, parent tips and original task scope against the saved assignment. Keep that task eligible for resume. Resolve the collision before retrying dispatch.

After accounting and reconciliation, send `retry` with `pr` and the failed `task` for a local failure.

After a global stop, reverify all PRs and workers. Refresh every confirmed draft as `open`, even if its checkout still exists. Send an authorized [`resume`](draft-reconciliation.md#publish-and-reconcile) naming one `pr`. Run a fresh readiness check before relaunching.

Use [git-worktrees](../../git-worktrees/SKILL.md) to reconcile helper slots and clean up each inactive checkout after acceptance. Verify task containment or exact local and published PR tips first. Retain PR branches. Report retained paths, branches and reasons.
